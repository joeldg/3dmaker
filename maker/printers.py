"""Saved printer setups, sliced files, and getting a print started."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

import httpx

from . import library
from .build import replace_text
from .library import PartDir, slugify
from .slicers import Slicer, bed, find_app, fits_bed, installed, slice_model

SEND = ("bambu", "moonraker", "slicer")
FIELDS = ("name", "slicer", "vendor", "machine", "process", "filament", "send", "host", "api_key")
HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d{1,5})?$")
BUSY = ("printing", "paused")


class PrinterError(RuntimeError):
    pass


def _file() -> Path:
    return library.ROOT / "printers.json"


def load() -> dict[str, dict]:
    f = _file()
    return json.loads(f.read_text("utf-8")) if f.exists() else {}


def public(setup: dict) -> dict:
    """Without the key, which never needs to reach the browser."""
    return {**{k: v for k, v in setup.items() if k != "api_key"}, "has_key": bool(setup.get("api_key"))}


def save(data: dict, pid: str | None = None) -> str:
    clean = {k: str(data.get(k) or "").strip() for k in FIELDS}
    if not clean["name"]:
        raise PrinterError("Give the printer a name.")
    for k, label in (("slicer", "slicer"), ("machine", "printer model"), ("process", "print quality"), ("filament", "filament")):
        if not clean[k]:
            raise PrinterError(f"Choose a {label}.")
    if clean["send"] not in SEND:
        raise PrinterError("Choose how prints reach this printer.")
    if clean["send"] == "moonraker" and not HOST.match(clean["host"]):
        raise PrinterError("Enter the printer's network address, such as 192.168.1.50.")
    everything = load()
    if pid is not None and pid not in everything:
        raise PrinterError("That printer isn't set up any more.")
    if pid is None:
        pid = slugify(clean["name"])
        if pid in everything:
            raise PrinterError(f"There's already a printer called {clean['name']}.")
    elif not clean["api_key"]:
        clean["api_key"] = everything[pid].get("api_key", "")
    everything[pid] = clean
    replace_text(_file(), json.dumps(everything, indent=1))
    return pid


def remove(pid: str) -> None:
    everything = load()
    everything.pop(pid, None)
    replace_text(_file(), json.dumps(everything, indent=1))


def get(pid: str) -> dict:
    try:
        return load()[pid]
    except KeyError:
        raise PrinterError("That printer isn't set up.") from None


# ---- sliced files ----

def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_digest(setup: dict) -> str:
    keys = ("slicer", "vendor", "machine", "process", "filament", "send")
    return hashlib.sha256(json.dumps([setup.get(k) for k in keys]).encode()).hexdigest()


def sliced_path(part: PartDir, variant: str, pid: str, setup: dict) -> Path:
    ext = "gcode" if setup["send"] == "moonraker" else "gcode.3mf"
    return part.sliced / f"{part.slug}{library.VARIANTS[variant]}--{pid}.{ext}"


def slice_part(part: PartDir, variant: str, pid: str, slicers: dict[str, Slicer] | None = None) -> dict:
    setup = get(pid)
    slicers = installed() if slicers is None else slicers
    slicer = slicers.get(setup["slicer"])
    if slicer is None:
        raise PrinterError("The slicer for this printer isn't installed on this computer.")
    stl = part.export(variant, "stl")
    if not stl.exists():
        raise PrinterError("Build the part first.")
    model = _digest(stl)
    size = part.report()["variants"][variant]["size_mm"]
    volume = bed(slicer.flatten(setup["vendor"], "machine", setup["machine"]))
    if not fits_bed(size, volume):
        raise PrinterError("This part is {:g} x {:g} x {:g} mm, which is bigger than the printer's {:g} x {:g} x {:g} mm.".format(*size, *volume))
    out = sliced_path(part, variant, pid, setup)
    info = slice_model(slicer, setup, stl, out)
    record = {**info, "model": model, "setup": _setup_digest(setup), "file": _digest(out)}
    replace_text(Path(str(out) + ".json"), json.dumps(record))
    return {**info, "filename": out.name}


def sliced_state(part: PartDir, variant: str, pid: str, setup: dict) -> dict:
    """Whether there's a sliced file that still matches the model and the printer setup."""
    out = sliced_path(part, variant, pid, setup)
    side = Path(str(out) + ".json")
    if not (out.exists() and side.exists() and part.export(variant, "stl").exists()):
        return {"ready": False, "reason": "Not sliced yet."}
    rec = json.loads(side.read_text("utf-8"))
    if rec["model"] != _digest(part.export(variant, "stl")):
        return {"ready": False, "reason": "The part has changed since it was sliced."}
    if rec["setup"] != _setup_digest(setup):
        return {"ready": False, "reason": "The printer setup has changed since it was sliced."}
    if rec["file"] != _digest(out):
        return {"ready": False, "reason": "The sliced file was changed outside this app."}
    return {"ready": True, "filename": out.name, "time": rec["time"], "grams": rec["grams"]}


# ---- printing ----

class Moonraker:
    def __init__(self, setup: dict, transport: httpx.BaseTransport | None = None):
        host = setup["host"] if ":" in setup["host"] else setup["host"] + ":7125"
        headers = {"X-Api-Key": setup["api_key"]} if setup.get("api_key") else {}
        # trust_env=False: talk straight to the printer, never through a web proxy
        self.http = httpx.Client(base_url=f"http://{host}", headers=headers, timeout=10, transport=transport, trust_env=False)

    def _call(self, method: str, url: str, **kw) -> dict:
        try:
            r = self.http.request(method, url, **kw)
        except httpx.TimeoutException:
            raise PrinterError("The printer didn't answer in time. Check its screen before trying again.") from None
        except httpx.HTTPError:
            raise PrinterError("Can't reach the printer. Check that it's on, on the same network, and that the address is right.") from None
        if r.status_code in (401, 403):
            raise PrinterError("The printer refused the connection. It may need an API key, or network access turned on in its settings.")
        if r.is_error:
            try:
                detail = r.json()["error"]["message"]
            except Exception:
                detail = f"error {r.status_code}"
            raise PrinterError(f"The printer said: {detail}")
        try:
            return r.json()
        except ValueError:
            raise PrinterError("Something answered at that address, but it isn't a Klipper printer.") from None

    def state(self) -> dict:
        info = self._call("GET", "/printer/info").get("result", {})
        if info.get("state") != "ready":
            return {"state": info.get("state", "unknown"), "ready": False, "message": info.get("state_message", "").strip()}
        stats = self._call("GET", "/printer/objects/query", params={"print_stats": ""})
        s = stats.get("result", {}).get("status", {}).get("print_stats", {})
        state = s.get("state", "unknown")
        return {"state": state, "ready": state in ("standby", "complete", "cancelled"), "message": s.get("message", "")}

    def start(self, path: Path) -> None:
        now = self.state()
        if not now["ready"]:
            why = "is busy with another print" if now["state"] in BUSY else f"isn't ready ({now['state']}). {now['message']}".strip()
            raise PrinterError(f"The printer {why}. Nothing was sent.")
        with path.open("rb") as f:
            up = self._call("POST", "/server/files/upload", files={"file": (path.name, f, "application/octet-stream")},
                            data={"root": "gcodes", "print": "false"}, timeout=180)
        name = up.get("result", up).get("item", {}).get("path", path.name)
        self._call("POST", "/printer/print/start", params={"filename": name}, timeout=60)


def _open(args: list[str]) -> None:
    r = subprocess.run(["open", *args], capture_output=True, text=True)
    if r.returncode:
        raise PrinterError(f"macOS couldn't open it: {r.stderr.strip()}")


def send(part: PartDir, variant: str, pid: str, opener=_open, transport=None, app_dirs=None, slicers=None) -> dict:
    """Start the print, or hand it to the app where the person presses Print."""
    setup = get(pid)
    state = sliced_state(part, variant, pid, setup)
    if not state["ready"]:
        raise PrinterError(state["reason"] + " Slice it first.")
    path = sliced_path(part, variant, pid, setup).resolve()
    if setup["send"] == "moonraker":
        Moonraker(setup, transport).start(path)
        return {"started": True, "message": f"Printing on {setup['name']}. Watch the first layer."}
    if setup["send"] == "bambu" and find_app(("bambu connect", "com.bambulab.bambu-connect"), app_dirs):
        opener([f"bambu-connect://import-file?path={quote(str(path), safe='')}&name={quote(path.name, safe='')}&version=1.0.0"])
        return {"started": False, "message": "Opened in Bambu Connect. Choose the printer and press Print there."}
    slicer = (installed(app_dirs) if slicers is None else slicers).get(setup["slicer"])
    if slicer is None:
        raise PrinterError("The slicer for this printer isn't installed on this computer.")
    opener(["-a", str(slicer.app), str(path)])
    return {"started": False, "message": f"Opened in {slicer.name}. Check the preview and press Print there."}


def open_model(part: PartDir, variant: str, slicer: Slicer, opener=_open) -> None:
    f = part.export(variant, "3mf")
    if not f.exists():
        raise PrinterError("Build the part first.")
    opener(["-a", str(slicer.app), str(f.resolve())])
