"""Runs a build safely: separate process, temporary output, then swap in the result."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .library import PartDir

TIMEOUT = 180
CODE_ROOT = Path(__file__).resolve().parent.parent


class BuildError(RuntimeError):
    def __init__(self, message: str, trace: str = ""):
        super().__init__(message)
        self.trace = trace


def replace_text(path: Path, text: str) -> None:
    """Write via a sibling temp file so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


def build(part: PartDir, overrides: dict | None = None) -> dict:
    """Build and export. `overrides` replaces the saved dimensions; None keeps them.
    Nothing on disk changes unless the build succeeds."""
    chosen = part.saved_params() if overrides is None else overrides
    with tempfile.TemporaryDirectory(prefix="3dmaker-") as tmp:
        cmd = [sys.executable, "-m", "maker.worker", str(part.path / "model.py"), part.slug, tmp, json.dumps(chosen)]
        try:
            run = subprocess.run(cmd, cwd=CODE_ROOT, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise BuildError(f"The model took longer than {TIMEOUT} seconds, so it was stopped.") from None
        report_file = Path(tmp) / "report.json"
        if not report_file.exists():
            raise BuildError("The model crashed while building.", run.stderr[-3000:])
        report = json.loads(report_file.read_text("utf-8"))
        if not report["ok"]:
            raise BuildError(report["error"], report.get("trace", ""))
        part.exports.mkdir(exist_ok=True)
        for f in Path(tmp).iterdir():
            staged = part.exports / f".{f.name}.tmp"
            shutil.copyfile(f, staged)
            os.replace(staged, part.exports / f.name)
    if overrides is not None:
        now = {d["name"]: d["current"] for d in report["params"]}
        replace_text(part.path / "params.json", json.dumps({k: now[k] for k in overrides}, indent=1))
    return report
