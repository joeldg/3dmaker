"""Builds one part in its own process: python -m maker.worker <model.py> <slug> <outdir> <overrides-json>"""
from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from pathlib import Path

from .library import VARIANTS, fingerprint
from .params import ParamError, describe, namespace, resolve

LINEAR, ANGULAR = 0.02, 0.15


def load_model(path: Path):
    spec = importlib.util.spec_from_file_location("part_model", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "build", None)):
        raise ValueError("model.py needs a build(p) function.")
    return mod


def seat(shape):
    """Centre on the bed with the lowest point at Z = 0."""
    from build123d import Compound, Location
    if isinstance(shape, (list, tuple)):
        shape = Compound(children=list(shape))
    if shape is None or not shape.solids():
        raise ValueError("The model came out empty. Check that the shapes overlap and the cuts don't remove everything.")
    bb = shape.bounding_box()
    return shape.moved(Location((-(bb.min.X + bb.max.X) / 2, -(bb.min.Y + bb.max.Y) / 2, -bb.min.Z)))


def export(shape, stem: Path) -> dict:
    from build123d import export_step, export_stl

    from . import threemf
    from .checks import check_mesh
    from .preview import render
    export_stl(shape, str(stem) + ".stl", tolerance=LINEAR, angular_tolerance=ANGULAR)
    export_step(shape, str(stem) + ".step")
    threemf.write(shape.solids(), Path(str(stem) + ".3mf"), LINEAR, ANGULAR)
    report = check_mesh(Path(str(stem) + ".stl"))
    report["volume_cm3"] = round(shape.volume / 1000, 2)
    render(Path(str(stem) + ".stl"), Path(str(stem) + ".png"))
    return report


def main(model: str, slug: str, out: str, overrides: str) -> int:
    outdir = Path(out)
    result: dict
    try:
        mod = load_model(Path(model))
        dims = getattr(mod, "PARAMS", {})
        values = resolve(dims, json.loads(overrides))
        p = namespace(values)
        variants = {"part": export(seat(mod.build(p)), outdir / slug)}
        if callable(getattr(mod, "fit_test", None)):
            variants["fit-test"] = export(seat(mod.fit_test(p)), outdir / (slug + VARIANTS["fit-test"]))
        result = {"ok": True, "model": fingerprint(Path(model)), "params": describe(dims, values), "variants": variants}
    except ParamError as e:
        result = {"ok": False, "error": str(e)}
    except Exception as e:  # reported to the person, not swallowed
        result = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc(limit=-6)}
    (outdir / "report.json").write_text(json.dumps(result, indent=1), "utf-8")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
