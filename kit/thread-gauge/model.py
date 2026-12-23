"""Combs that match common coarse screw pitches."""
from math import radians, tan

from build123d import *
from maker.params import Dim

PARAMS = {"thickness": Dim(2, "Comb thickness", min=1.2, max=4, step=0.2)}
PITCHES = {1.0: "M6", 1.25: "M8", 1.5: "M10", 1.75: "M12", 2.0: "M16"}
LENGTH, BODY = 32.0, 14.0


def comb(pitch, size, t):
    depth = 0.5 * pitch / tan(radians(30)) * 0.72  # tips and roots flattened, like a real thread
    n = int(LENGTH / pitch)
    pts, slope = [], depth * tan(radians(30))
    flat = (pitch - 2 * slope) / 2
    for i in range(n):
        x = i * pitch
        pts += [(x + flat / 2, 0), (x + flat / 2 + slope, depth), (x + flat * 1.5 + slope, depth), (x + flat * 1.5 + 2 * slope, 0)]
    with BuildPart() as b:
        with BuildSketch():
            with BuildLine():
                Polyline((0, -BODY), (0, 0), *pts, (n * pitch, 0), (n * pitch, -BODY), close=True)
            make_face()
        extrude(amount=t)
        with BuildSketch(Plane.XY.offset(t)):
            with Locations((n * pitch / 2, -BODY / 2)):
                Text(f"{pitch:g}  {size}", font_size=6, font_style=FontStyle.BOLD)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
    return b.part


def build(p):
    return [Pos(0, -i * (BODY + 6)) * comb(k, v, p.thickness) for i, (k, v) in enumerate(PITCHES.items())]
