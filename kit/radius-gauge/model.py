"""Leaves for matching corner radii, 1 to 10 mm. Each has one rounded and one scooped corner."""
from build123d import *
from maker.params import Dim

PARAMS = {"thickness": Dim(2.4, "Leaf thickness", min=1.2, max=5, step=0.2)}
RADII, S = (1, 2, 3, 4, 5, 6, 8, 10), 26.0


def leaf(r, t):
    h = S / 2
    with BuildPart() as b:
        with BuildSketch() as s:
            Rectangle(S, S)
            fillet(s.vertices().sort_by(lambda v: v.X + v.Y)[-1], r)
            with Locations((-h, -h)):
                Circle(r, mode=Mode.SUBTRACT)
        extrude(amount=t)
        with BuildSketch(Plane.XY.offset(t)):
            Text(f"R{r}", font_size=6.5, font_style=FontStyle.BOLD)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
    return b.part


def build(p):
    gap = S + 4
    return [Pos((i % 4) * gap, (i // 4) * gap) * leaf(r, p.thickness) for i, r in enumerate(RADII)]
