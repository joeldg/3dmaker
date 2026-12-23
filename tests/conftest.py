import json
import plistlib
import sys

import pytest

from maker import library, slicers

FAKE_SLICER = f"""#!{sys.executable}
import json, sys, pathlib, zipfile
a = sys.argv
get = lambda k: a[a.index(k) + 1]
out = pathlib.Path(get("--outputdir"))
files = get("--load-settings").split(";") + [get("--load-filaments")]
cfg = [json.load(open(f)) for f in files]
if [c["type"] for c in cfg] != ["machine", "process", "filament"] or any(c["from"] != "system" or "inherits" in c for c in cfg):
    sys.exit(5)
if cfg[1].get("fail"):
    (out / "result.json").write_text(json.dumps({{"error_string": "Nozzle too close"}})); sys.exit(1)
assert pathlib.Path(a[-1]).stat().st_size > 100
g = "; estimated printing time (normal mode) = 12m 5s\\n; filament used [g] = 3.40\\nG28\\n"
(out / "plate_1.gcode").write_text(g)
if "--export-3mf" in a:
    with zipfile.ZipFile(out / get("--export-3mf"), "w") as z: z.writestr("Metadata/plate_1.gcode", g)
"""


def profile(folder, kind, name, **data):
    d = folder / kind
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps({"type": kind, "name": name, "from": "system", **data}), "utf-8-sig")


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "ROOT", tmp_path)
    (tmp_path / "parts").mkdir()
    (tmp_path / "kit").mkdir()
    return tmp_path


@pytest.fixture
def apps(tmp_path):
    """A pretend Mac Applications folder with one slicer in it."""
    app = tmp_path / "Applications" / "Snapmaker Orca.app" / "Contents"
    (app / "MacOS").mkdir(parents=True)
    binary = app / "MacOS" / "Snapmaker_Orca"
    binary.write_text(FAKE_SLICER)
    binary.chmod(0o755)
    (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.snapmaker.snapmaker-orca", "CFBundleExecutable": "Snapmaker_Orca"}))
    v = app / "Resources" / "profiles" / "Snapmaker"
    profile(v, "machine", "base", instantiation="false", printable_area=["0x0", "270x0", "270x270", "0x270"], printable_height="270", shared="base")
    profile(v, "machine", "U1", instantiation="true", inherits="base", default_print_profile="Fine", default_filament_profile=["PLA"], own="yes")
    profile(v, "process", "Fine", instantiation="true", compatible_printers=["U1"])
    profile(v, "process", "Bad", instantiation="true", compatible_printers=["U1"], fail="1")
    profile(v, "process", "Other", instantiation="true", compatible_printers=["J1"])
    profile(v, "filament", "tpl", instantiation="false", temp="210", fan="50")
    profile(v, "filament", "filbase", instantiation="false", temp="200", speed="9", compatible_printers=["U1"])
    profile(v, "filament", "PLA", instantiation="true", inherits="filbase", include=["tpl"], fan="80")
    return tmp_path / "Applications"


@pytest.fixture
def slicer(apps, tmp_path):
    return slicers.installed([apps], tmp_path / "none")


@pytest.fixture
def cube(root):
    p = library.create_part("Test Cube", "duplicate")
    (p.path / "model.py").write_text(
        "from build123d import *\nfrom maker.params import Dim\n"
        "PARAMS = {'size': Dim(20, 'Size', min=1, max=400), 'hole': Dim(5, 'Hole', min=1, max=400)}\n"
        "def build(p):\n    return Box(p.size, p.size, p.size) - Cylinder(p.hole / 2, p.size)\n"
        "def fit_test(p):\n    return Box(p.size, p.size, 3)\n")
    return p
