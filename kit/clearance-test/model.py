"""A peg and a row of holes, each slightly bigger than the last."""
from build123d import *
from maker.params import Dim

PARAMS = {
    "peg": Dim(10, "Peg diameter", min=4, max=20, step=0.5),
    "first": Dim(0.0, "Smallest clearance", min=0, max=0.5, step=0.05),
    "increment": Dim(0.1, "Clearance step", min=0.05, max=0.2, step=0.05),
}
COUNT, T = 7, 8.0


def build(p):
    pitch = p.peg + 6
    with BuildPart() as block:
        with BuildSketch():
            RectangleRounded(COUNT * pitch + 2, p.peg + 14, 3)
        extrude(amount=T)
        with BuildSketch():
            for i in range(COUNT):
                with Locations(((i - (COUNT - 1) / 2) * pitch, 3)):
                    Circle((p.peg + p.first + i * p.increment) / 2)
        extrude(amount=T, mode=Mode.SUBTRACT)
        with BuildSketch(Plane.XY.offset(T)):
            for i in range(COUNT):
                with Locations(((i - (COUNT - 1) / 2) * pitch, -(p.peg / 2 + 2.6))):
                    Text(f"{p.first + i * p.increment:.2f}".lstrip("0") or "0", font_size=4.4, font_style=FontStyle.BOLD)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
        chamfer(block.edges().filter_by(GeomType.CIRCLE).group_by(Axis.Z)[0], 0.4)
    with BuildPart() as peg:
        with BuildSketch():
            Circle(p.peg / 2 + 4)
        extrude(amount=3)
        Cylinder(p.peg / 2, 15, align=(Align.CENTER, Align.CENTER, Align.MIN))
        chamfer(peg.edges().filter_by(GeomType.CIRCLE).group_by(Axis.Z)[-1], 0.6)
    return [block.part, Pos(0, p.peg + 16) * peg.part]
