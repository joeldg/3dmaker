"""Plate of labelled holes, 2 to 12 mm in half-millimetre steps."""
from build123d import *
from maker.params import Dim

PARAMS = {
    "hole_offset": Dim(0.2, "Added to every hole", min=0, max=0.6, step=0.05, source="design",
                       note="Printed holes come out small. Adjust until a known pin fits its own hole and not the one below."),
}
COLS, PITCH_X, PITCH_Y, T = 7, 17.0, 20.0, 3.0


def build(p):
    sizes = [2 + i * 0.5 for i in range(21)]
    spot = lambda i: ((i % COLS - (COLS - 1) / 2) * PITCH_X, (1 - i // COLS) * PITCH_Y)
    with BuildPart() as g:
        with BuildSketch():
            RectangleRounded(COLS * PITCH_X + 3, 3 * PITCH_Y + 3, 4)
        extrude(amount=T)
        with BuildSketch():
            for i, d in enumerate(sizes):
                x, y = spot(i)
                with Locations((x, y + 2.6)):
                    Circle((d + p.hole_offset) / 2)
        extrude(amount=T, mode=Mode.SUBTRACT)
        with BuildSketch(Plane.XY.offset(T)):
            for i, d in enumerate(sizes):
                x, y = spot(i)
                with Locations((x, y - 7)):
                    Text(f"{d:g}", font_size=4.6, font_style=FontStyle.BOLD)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
    return g.part
