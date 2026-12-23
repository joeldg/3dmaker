"""Finding and creating part folders."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(os.environ.get("MAKER_ROOT", Path(__file__).resolve().parent.parent))
KINDS = ("broken", "duplicate", "missing")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VARIANTS = {"part": "", "fit-test": "-fit-test"}


def fingerprint(model: Path) -> str:
    return hashlib.sha256(model.read_bytes()).hexdigest()


class PartError(ValueError):
    pass


@dataclass(frozen=True)
class PartDir:
    slug: str
    path: Path
    group: str  # "parts" or "kit"

    @property
    def exports(self) -> Path:
        return self.path / "exports"

    @property
    def sliced(self) -> Path:
        return self.path / "sliced"

    def export(self, variant: str, ext: str) -> Path:
        return self.exports / f"{self.slug}{VARIANTS[variant]}.{ext}"

    def meta(self) -> dict:
        f = self.path / "part.toml"
        try:
            data = tomllib.loads(f.read_text("utf-8")) if f.exists() else {}
        except tomllib.TOMLDecodeError as e:
            data = {"error": f"part.toml can't be read: {e}"}
        return {"name": self.slug.replace("-", " ").capitalize(), **data}

    def saved_params(self) -> dict:
        f = self.path / "params.json"
        return json.loads(f.read_text("utf-8")) if f.exists() else {}

    def report(self) -> dict | None:
        f = self.exports / "report.json"
        return json.loads(f.read_text("utf-8")) if f.exists() else None


def all_parts(root: Path | None = None) -> list[PartDir]:
    root = root or ROOT
    return [
        PartDir(d.name, d, group)
        for group in ("parts", "kit")
        for d in sorted((root / group).glob("*"))
        if SLUG.match(d.name) and (d / "model.py").is_file()
    ]


def get_part(slug: str, root: Path | None = None) -> PartDir:
    for p in all_parts(root):
        if p.slug == slug:
            return p
    raise PartError(f"There's no part called '{slug}'.")


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise PartError("The name needs at least one letter or number.")
    return s


MODEL = '''"""{name}"""
from build123d import *
from maker.params import Dim

# One entry per dimension that matters. Say where each number came from.
PARAMS = {{
    "length": Dim(40, "Length", min=5, max=250, source="guess"),
    "width": Dim(20, "Width", min=5, max=250, source="guess"),
    "height": Dim(6, "Height", min=1, max=250, source="guess"),
}}


def build(p):
    """The finished part, in the orientation it should print."""
    with BuildPart() as part:
        Box(p.length, p.width, p.height)
    return part.part


# Optional: a small, quick print holding only the surfaces that must fit.
# def fit_test(p):
#     ...
'''

NOTES = """# {name}

## What it is and what it does

## Photos
| File | Shows |
|---|---|

## Why it broke / why it's needed

## Connections
One row for everything this part touches. Write "none" or "unknown, ask" rather than leaving a gap.
| Connects to | Size and shape | Depth, and what stops it | What locks it (buttons, keys, clips, screws) | Direction | Assembly order and room |
|---|---|---|---|---|---|

## Measurements
| Dimension | Value (mm) | Tool | Repeat readings | Confidence |
|---|---|---|---|---|

## Design decisions

## Fit log
| Date | Printed (part or fit test) | Printer, material | What happened | Change made |
|---|---|---|---|---|
"""


def create_part(name: str, kind: str, root: Path | None = None) -> PartDir:
    if kind not in KINDS:
        raise PartError(f"Kind must be one of: {', '.join(KINDS)}.")
    root = root or ROOT
    slug = slugify(name)
    d = root / "parts" / slug
    if d.exists() or (root / "kit" / slug).exists():
        raise PartError(f"'{slug}' already exists.")
    (d / "photos").mkdir(parents=True)
    (d / "part.toml").write_text(
        f"name = {json.dumps(name, ensure_ascii=False)}\n"
        f'kind = "{kind}"            # broken, duplicate or missing\n'
        'status = "measuring"       # measuring, modelling, fit-test, printed, done\n'
        'device = ""                # make and model it belongs to\n'
        'material = ""              # e.g. PETG, ASA, TPU\n'
        'caution = ""               # heat, load, food, water, electrical; shown in the viewer\n', "utf-8")
    (d / "model.py").write_text(MODEL.format(name=name.replace('"', "'").replace("\\", "/")), "utf-8")
    (d / "notes.md").write_text(NOTES.format(name=name), "utf-8")
    return PartDir(slug, d, "parts")
