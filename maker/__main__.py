"""Command line. See ./run --help"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import library
from .build import BuildError, build
from .library import KINDS, PartError


def show(slug: str, report: dict) -> None:
    for variant, r in report["variants"].items():
        print(f"{slug} [{variant}]  {' x '.join(f'{v:g}' for v in r['size_mm'])} mm, {r['volume_cm3']:g} cm3, "
              f"{r['bodies']} piece(s), thinnest wall about {r['thinnest_wall_mm']} mm")
        for w in r["warnings"]:
            print(f"  ! {w}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="./run", description="Measure, model, view and print replacement parts.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("view", help="open the web viewer")
    s.add_argument("--port", type=int, default=8733)
    s.add_argument("--no-browser", action="store_true")
    s = sub.add_parser("new", help="start a new part folder")
    s.add_argument("name")
    s.add_argument("--kind", choices=KINDS, required=True)
    s = sub.add_parser("build", help="build a part (or 'all') and check it")
    s.add_argument("part")
    s.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE", help="change dimensions and save them")
    s.add_argument("--reset", action="store_true", help="go back to the numbers in model.py")
    sub.add_parser("list", help="list parts")
    sub.add_parser("sheets", help="recreate the printable paper sheets in kit/sheets")
    s = sub.add_parser("flatten", help="turn a photo taken on the photo sheet into a true-scale picture")
    s.add_argument("photo", type=Path)
    s.add_argument("--out", type=Path)
    s.add_argument("--bar-x", type=float, default=100, help="what 0-100 on the top ruler really measures")
    s.add_argument("--bar-y", type=float, default=100, help="what 0-100 on the left ruler really measures")
    s.add_argument("--part-height", type=float, default=0, help="mm from the paper to the edge being measured")
    s.add_argument("--camera-distance", type=float, default=0, help="mm from the paper to the camera")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "view":
            from .server import serve
            serve(a.port, not a.no_browser)
        elif a.cmd == "new":
            p = library.create_part(a.name, a.kind)
            print(f"Created parts/{p.slug}")
        elif a.cmd == "list":
            for p in library.all_parts():
                m = p.meta()
                print(f"{p.group}/{p.slug:<28} {m.get('kind', ''):<10} {m.get('status', '')}")
        elif a.cmd == "build":
            parts = library.all_parts() if a.part == "all" else [library.get_part(a.part)]
            for p in parts:
                overrides = {} if a.reset else None
                if a.set:
                    pairs = [x.partition("=") for x in a.set]
                    overrides = {**({} if a.reset else p.saved_params()), **{k: v for k, _, v in pairs}}
                show(p.slug, build(p, overrides))
        elif a.cmd == "sheets":
            from .sheets import write_all
            for f in write_all(library.ROOT / "kit" / "sheets"):
                print(f.relative_to(library.ROOT))
        elif a.cmd == "flatten":
            from .photo import rectify
            out = a.out or a.photo.with_name(a.photo.stem + "-flat.png")
            print(json.dumps(rectify(a.photo, out, a.bar_x, a.bar_y, a.part_height, a.camera_distance), indent=1))
    except (PartError, BuildError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        if getattr(e, "trace", ""):
            print(e.trace, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
