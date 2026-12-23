import math

import pytest
import trimesh

from maker import library
from maker.build import BuildError, build
from maker.library import PartError, create_part


def test_exports_are_the_right_size_and_sound(cube):
    r = build(cube)["variants"]
    assert r["part"]["size_mm"] == [20, 20, 20]
    assert r["part"]["watertight"] and r["part"]["bodies"] == 1
    assert r["part"]["volume_cm3"] == pytest.approx((8000 - math.pi * 6.25 * 20) / 1000, abs=0.01)
    assert r["fit-test"]["size_mm"] == [20, 20, 3]
    for variant in ("part", "fit-test"):
        for ext in ("stl", "3mf", "step", "png"):
            assert cube.export(variant, ext).stat().st_size > 200
    from_3mf = trimesh.load(cube.export("part", "3mf"), force="mesh")
    assert from_3mf.extents == pytest.approx([20, 20, 20], abs=0.01)  # millimetres, not metres or inches
    assert from_3mf.is_watertight and from_3mf.volume / 1000 == pytest.approx(r["part"]["volume_cm3"], abs=0.02)
    assert trimesh.load(cube.export("part", "stl")).bounds[0][2] == pytest.approx(0, abs=1e-6)


def test_changed_dimension_is_saved_and_reused(cube):
    assert build(cube, {"size": "30"})["variants"]["part"]["size_mm"] == [30, 30, 30]
    assert cube.saved_params() == {"size": 30.0}
    assert build(cube)["variants"]["part"]["size_mm"] == [30, 30, 30]
    assert build(cube, {})["variants"]["part"]["size_mm"] == [20, 20, 20]


@pytest.mark.parametrize("bad, words", [
    ({"size": 900}, "between 1 and 400"), ({"size": "nan"}, "between"), ({"size": "wide"}, "must be a number"),
    ({"sise": 3}, "no dimension"), ({"hole": 100}, "empty"),
])
def test_bad_dimension_keeps_the_last_good_version(cube, bad, words):
    build(cube)
    before = cube.export("part", "stl").read_bytes()
    with pytest.raises(BuildError, match=words):
        build(cube, bad)
    assert cube.export("part", "stl").read_bytes() == before
    assert cube.saved_params() == {} and cube.report()["ok"]


def test_broken_model_is_reported(cube):
    (cube.path / "model.py").write_text("def build(p):\n    return 1 / 0\n")
    with pytest.raises(BuildError, match="division") as e:
        build(cube)
    assert "model.py" in e.value.trace


def test_thin_wall_is_flagged(cube):
    (cube.path / "model.py").write_text("from build123d import *\ndef build(p):\n    return Box(30, 0.5, 20)\n")
    r = build(cube)["variants"]["part"]
    assert r["thinnest_wall_mm"] == pytest.approx(0.5, abs=0.02)
    assert any("thinner" in w for w in r["warnings"])


def test_new_part_builds_as_created(root):
    p = create_part('Dishwasher "rack" clip — left', "broken")
    assert p.slug == "dishwasher-rack-clip-left"
    assert p.meta()["name"] == 'Dishwasher "rack" clip — left'
    assert "## Connections" in (p.path / "notes.md").read_text("utf-8")
    assert build(p)["ok"]
    with pytest.raises(PartError, match="already exists"):
        create_part("Dishwasher rack clip left", "broken")
    with pytest.raises(PartError):
        library.get_part("../kit")


def test_every_shipped_model_is_sealed_in_every_format(tmp_path):
    import shutil

    from maker.library import PartDir, all_parts
    for p in all_parts(library.Path(library.__file__).parent.parent):
        copy = tmp_path / p.slug
        copy.mkdir()
        shutil.copy(p.path / "model.py", copy)
        part = PartDir(p.slug, copy, p.group)
        for variant, r in build(part)["variants"].items():
            assert r["watertight"], p.slug
            scene = trimesh.load(part.export(variant, "3mf"))
            assert len(scene.geometry) == r["bodies"], p.slug
            assert all(g.is_watertight for g in scene.geometry.values()), p.slug
