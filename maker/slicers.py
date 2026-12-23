"""Finds installed slicers, reads their built-in profiles, and slices with them."""
from __future__ import annotations

import json
import plistlib
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

KNOWN = {  # id: (display name, bundle-id or app-name patterns, Application Support folder)
    "bambu": ("Bambu Studio", ("com.bambulab.bambu-studio", "bambustudio", "bambu studio"), "BambuStudio"),
    "snapmaker": ("Snapmaker Orca", ("com.snapmaker.snapmaker-orca", "snapmaker orca", "snapmaker_orca"), "Snapmaker_Orca"),
    "orca": ("OrcaSlicer", ("com.orcaslicer.orcaslicer", "orcaslicer"), "OrcaSlicer"),
}
APP_DIRS = (Path("/Applications"), Path.home() / "Applications")
SUPPORT = Path.home() / "Library/Application Support"
LIBRARY_VENDOR = "OrcaFilamentLibrary"
KIND_DIRS = ("machine", "process", "filament")
SLICE_TIMEOUT = 600


class SliceError(RuntimeError):
    pass


def _json(path: Path) -> dict:
    data = json.loads(path.read_text("utf-8-sig"))
    return data if isinstance(data, dict) else {}


@dataclass
class Slicer:
    id: str
    name: str
    app: Path
    binary: Path
    profile_dirs: list[Path]
    _cache: dict = field(default_factory=dict, repr=False)

    def _profiles(self, vendor: str, kind: str) -> dict[str, dict]:
        """{profile name: raw json} for one manufacturer."""
        key = (vendor, kind)
        if key not in self._cache:
            out = {}
            folder = next((d / vendor / kind for d in self.profile_dirs if (d / vendor / kind).is_dir()), None)
            for f in folder.rglob("*.json") if folder else ():
                try:
                    data = _json(f)
                except (ValueError, OSError):
                    continue
                if data.get("type", kind) == kind and "name" in data:
                    out[data["name"]] = data
            self._cache[key] = out
        return self._cache[key]

    def vendors(self) -> list[str]:
        return sorted({v.name for d in self.profile_dirs if d.is_dir() for v in d.iterdir() if (v / "machine").is_dir()})

    def machines(self) -> list[dict]:
        return [{"vendor": v, "name": n} for v in self.vendors()
                for n, p in sorted(self._profiles(v, "machine").items()) if p.get("instantiation") == "true"]

    def flatten(self, vendor: str, kind: str, name: str, _seen: tuple = ()) -> dict:
        """Apply `inherits`, then `include`, then the profile's own values.
        The slicers' command lines read profiles exactly as written, so this has to happen first."""
        raw = self._profiles(vendor, kind).get(name) or self._profiles(LIBRARY_VENDOR, kind).get(name)
        if raw is None or name in _seen:
            raise SliceError(f"{self.name}'s profile '{name}' is missing or broken.")
        out: dict = {}
        parents = [raw["inherits"]] if raw.get("inherits") else []
        include = raw.get("include") or []
        for parent in parents + ([include] if isinstance(include, str) else list(include)):
            base = self.flatten(vendor, kind, parent, (*_seen, name))
            out.update({k: v for k, v in base.items() if k not in ("name", "type", "from", "instantiation", "setting_id", "inherits")})
        out.update({k: v for k, v in raw.items() if k not in ("inherits", "include")})
        return out

    def ready(self, vendor: str, kind: str, name: str) -> dict:
        return {**self.flatten(vendor, kind, name), "type": kind, "name": name, "from": "system"}

    def options(self, vendor: str, machine: str) -> dict:
        """Print settings and filaments that this printer accepts."""
        def fits(kind, v):
            names = []
            for n, p in self._profiles(v, kind).items():
                if p.get("instantiation") != "true":
                    continue
                ok = p.get("compatible_printers")
                if ok is None:
                    ok = self.flatten(v, kind, n).get("compatible_printers")
                if machine in (ok or []):
                    names.append(n)
            return sorted(names)
        m = self.flatten(vendor, "machine", machine)
        first = lambda v: (v[0] if isinstance(v, list) and v else v) or ""
        processes, filaments = fits("process", vendor), fits("filament", vendor)
        # Some makers' defaults name profiles that don't exist; then the person has to choose.
        known = lambda v, names: first(v) if first(v) in names else ""
        return {"processes": processes, "filaments": filaments,
                "default_process": known(m.get("default_print_profile"), processes),
                "default_filament": known(m.get("default_filament_profile"), filaments), "bed": bed(m)}


def bed(machine: dict) -> list[float] | None:
    """Usable [x, y, z] in mm."""
    try:
        pts = [tuple(float(n) for n in p.split("x")) for p in machine["printable_area"]]
        xs, ys = zip(*pts)
        h = machine["printable_height"]
        return [max(xs) - min(xs), max(ys) - min(ys), float(h[0] if isinstance(h, list) else h)]
    except (KeyError, ValueError, TypeError, IndexError):
        return None


def find_app(patterns, app_dirs=None) -> tuple[Path, dict] | None:
    for d in app_dirs or APP_DIRS:
        for app in sorted(d.glob("*.app")) if d.is_dir() else ():
            try:
                info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
            except Exception:  # unreadable app: not one we can use
                info = {}
            if str(info.get("CFBundleIdentifier", "")).lower() in patterns or app.stem.lower() in patterns:
                return app, info
    return None


def installed(app_dirs=None, support=None) -> dict[str, Slicer]:
    out = {}
    for sid, (name, patterns, folder) in KNOWN.items():
        hit = find_app(patterns, app_dirs)
        if not hit:
            continue
        app, info = hit
        macos = app / "Contents/MacOS"
        binary = macos / str(info.get("CFBundleExecutable", ""))
        if not binary.is_file():
            binary = next((f for f in macos.glob("*") if f.is_file()), binary)
        out[sid] = Slicer(sid, name, app, binary,
                          [app / "Contents/Resources/profiles", (support or SUPPORT) / folder / "system"])
    return out


def fits_bed(size: list[float], volume: list[float] | None) -> bool:
    if not volume:
        return True
    (a, b), (x, y) = sorted(size[:2]), sorted(volume[:2])
    return a <= x and b <= y and size[2] <= volume[2]


def estimates(gcode: str) -> dict:
    """Print time and filament, from the comments slicers leave in the file."""
    find = lambda pat: (m := re.search(pat, gcode, re.I)) and m.group(1).strip()
    grams = None
    for pat in (r";\s*total filament (?:used|weight)[^\n]*?\[g\]\s*[=:]\s*([\d.]+)", r";\s*filament used \[g\]\s*[=:]\s*([\d.]+)"):
        grams = grams or find(pat)
    time = find(r";\s*estimated printing time[^=\n]*=\s*([^\n]+)") or find(r"total estimated time:\s*([^\n;]+)")
    return {"time": time, "grams": float(grams) if grams else None}


def slice_model(slicer: Slicer, setup: dict, stl: Path, out: Path) -> dict:
    """Slice `stl` with a saved printer setup. `out` ends in .gcode or .gcode.3mf."""
    vendor = setup["vendor"]
    with tempfile.TemporaryDirectory(prefix="3dmaker-slice-") as tmp:
        t = Path(tmp)
        for kind in KIND_DIRS:
            (t / f"{kind}.json").write_text(json.dumps(slicer.ready(vendor, kind, setup[kind])), "utf-8")
        model = t / stl.name
        model.write_bytes(stl.read_bytes())
        cmd = [str(slicer.binary), "--debug", "2", "--arrange", "1", "--orient", "0",
               "--load-settings", f"{t / 'machine.json'};{t / 'process.json'}", "--load-filaments", str(t / "filament.json"),
               "--slice", "0", "--outputdir", str(t)]
        if out.name.endswith(".3mf"):
            cmd += ["--export-3mf", "sliced.gcode.3mf"]
        try:
            run = subprocess.run([*cmd, str(model)], capture_output=True, text=True, errors="replace", timeout=SLICE_TIMEOUT, cwd=t)
        except subprocess.TimeoutExpired:
            raise SliceError(f"{slicer.name} took longer than {SLICE_TIMEOUT // 60} minutes, so it was stopped.") from None
        except OSError as e:
            raise SliceError(f"{slicer.name} wouldn't start: {e}") from None
        gcode = next(iter(sorted(t.glob("plate_*.gcode"))), None)
        made = t / "sliced.gcode.3mf" if out.name.endswith(".3mf") else gcode
        if run.returncode != 0 or made is None or not made.exists():
            why = ""
            if (t / "result.json").exists():
                try:
                    why = _json(t / "result.json").get("error_string", "")
                except ValueError:
                    pass
            why = why or "\n".join((run.stderr or run.stdout).strip().splitlines()[-4:]) or f"exit code {run.returncode}"
            raise SliceError(f"{slicer.name} couldn't slice this: {why}")
        text = ""
        if gcode:
            text = gcode.read_text("utf-8", "replace")
        else:
            import zipfile
            with zipfile.ZipFile(made) as z:
                plates = [n for n in z.namelist() if n.endswith(".gcode")]
                if not plates:
                    raise SliceError(f"{slicer.name} saved a file with no print instructions in it.")
                text = z.read(plates[0]).decode("utf-8", "replace")
        out.parent.mkdir(exist_ok=True)
        tmp_out = out.with_name("." + out.name + ".tmp")
        tmp_out.write_bytes(made.read_bytes())
        tmp_out.replace(out)
        return estimates(text)
