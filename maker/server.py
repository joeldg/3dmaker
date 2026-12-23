"""The local viewer. Listens on this computer only."""
from __future__ import annotations

import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import library, printers, slicers
from .build import BuildError, build
from .library import VARIANTS, PartDir, PartError

WEB = Path(__file__).parent / "web"
TYPES = {"3mf": "model/3mf", "stl": "model/stl", "step": "model/step"}


class BuildIn(BaseModel):
    params: dict[str, float] | None = None


class Target(BaseModel):
    slug: str
    variant: str = "part"
    printer: str


class PrintIn(Target):
    confirmed: bool = False


class OpenIn(BaseModel):
    slug: str
    variant: str = "part"
    slicer: str


def create_app(port: int, find_slicers=slicers.installed) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    work = threading.Lock()  # one build, slice or print start at a time
    cache: dict = {}
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    def found():
        if "slicers" not in cache:
            cache["slicers"] = find_slicers()
        return cache["slicers"]

    def slicer(sid: str) -> slicers.Slicer:
        if sid not in found():
            raise HTTPException(404, "That slicer isn't installed.")
        return found()[sid]

    @app.middleware("http")
    async def this_computer_only(request: Request, call_next):
        # Stops other websites open in the browser from reaching in and starting prints.
        origin = request.headers.get("origin")
        bad_origin = origin is not None and origin not in {f"http://{h}" for h in hosts}
        bad_type = request.method in ("POST", "PUT") and not request.headers.get("content-type", "").startswith("application/json")
        if request.headers.get("host") not in hosts or (request.method != "GET" and (bad_origin or bad_type)):
            return JSONResponse({"detail": "Refused."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    def friendly(_, exc):
        return JSONResponse({"detail": str(exc), "trace": getattr(exc, "trace", "")}, 400)
    for kind in (PartError, BuildError, printers.PrinterError, slicers.SliceError):
        app.add_exception_handler(kind, friendly)

    def check_variant(part: PartDir, variant: str):
        if variant not in VARIANTS or not part.export(variant, "stl").exists():
            raise HTTPException(404, "That version hasn't been built.")

    def summary(p: PartDir) -> dict:
        r = p.report()
        return {"slug": p.slug, "group": p.group, "meta": p.meta(), "built": bool(r and r["ok"])}

    @app.get("/api/parts")
    def parts():
        return [summary(p) for p in library.all_parts()]

    @app.get("/api/parts/{slug}")
    def part(slug: str):
        p = library.get_part(slug)
        notes = p.path / "notes.md"
        files = [{"variant": v, "ext": e, "name": p.export(v, e).name}
                 for v in VARIANTS for e in TYPES if p.export(v, e).exists()]
        report = p.report()
        stale = bool(report) and report.get("model") != library.fingerprint(p.path / "model.py")
        return {**summary(p), "report": report, "files": files, "stale": stale,
                "saved": p.saved_params(), "notes": notes.read_text("utf-8") if notes.exists() else ""}

    @app.post("/api/parts/{slug}/build")
    def rebuild(slug: str, body: BuildIn):
        with work:
            return build(library.get_part(slug), body.params)

    @app.get("/api/parts/{slug}/files/{variant}.{ext}")
    def file(slug: str, variant: str, ext: str):
        p = library.get_part(slug)
        check_variant(p, variant)
        if ext not in TYPES:
            raise HTTPException(404, "No such file.")
        f = p.export(variant, ext)
        return FileResponse(f, media_type=TYPES[ext], filename=f.name)

    @app.get("/api/slicers")
    def slicer_list():
        return [{"id": s.id, "name": s.name} for s in found().values()]

    @app.get("/api/slicers/{sid}/machines")
    def machines(sid: str):
        return slicer(sid).machines()

    @app.get("/api/slicers/{sid}/options")
    def options(sid: str, vendor: str, machine: str):
        return slicer(sid).options(vendor, machine)

    @app.get("/api/printers")
    def printer_list():
        return [{"id": k, **printers.public(v)} for k, v in printers.load().items()]

    @app.post("/api/printers")
    def add_printer(body: dict):
        return {"id": printers.save(body)}

    @app.put("/api/printers/{pid}")
    def edit_printer(pid: str, body: dict):
        return {"id": printers.save(body, pid)}

    @app.delete("/api/printers/{pid}")
    def delete_printer(pid: str):
        printers.remove(pid)
        return {}

    @app.get("/api/printers/{pid}/status")
    def status(pid: str):
        setup = printers.get(pid)
        if setup["send"] != "moonraker":
            return {"state": "unknown", "ready": True, "message": ""}
        return printers.Moonraker(setup).state()

    @app.get("/api/sliced")
    def sliced(slug: str, variant: str, printer: str):
        p = library.get_part(slug)
        check_variant(p, variant)
        return printers.sliced_state(p, variant, printer, printers.get(printer))

    @app.post("/api/slice")
    def do_slice(body: Target):
        p = library.get_part(body.slug)
        check_variant(p, body.variant)
        with work:
            return printers.slice_part(p, body.variant, body.printer, found())

    @app.post("/api/print")
    def do_print(body: PrintIn):
        if not body.confirmed:
            raise HTTPException(400, "Confirm the print first.")
        p = library.get_part(body.slug)
        check_variant(p, body.variant)
        with work:
            return printers.send(p, body.variant, body.printer, slicers=found())

    @app.post("/api/open")
    def do_open(body: OpenIn):
        p = library.get_part(body.slug)
        check_variant(p, body.variant)
        printers.open_model(p, body.variant, slicer(body.slicer))
        return {"message": f"Opened in {slicer(body.slicer).name}."}

    app.mount("/sheets", StaticFiles(directory=library.ROOT / "kit" / "sheets", check_dir=False))
    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app


def serve(port: int = 8733, open_browser: bool = True) -> None:
    import socket
    import webbrowser

    import uvicorn
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            print(f"Something is already using port {port}. If it's the viewer, it's at http://127.0.0.1:{port}")
            print(f"Otherwise try: ./run view --port {port + 1}")
            raise SystemExit(1)
    url = f"http://127.0.0.1:{port}"
    print(f"Viewer running at {url}\nPress Control-C or close this window to stop it.")
    if open_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(create_app(port), host="127.0.0.1", port=port, log_level="warning")
