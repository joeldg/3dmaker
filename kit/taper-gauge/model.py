"""Flat taper that reads the diameter of a round hole, 4 to 14 mm."""
from math import sqrt

from build123d import *
from maker.params import Dim

PARAMS = {
    "trim": Dim(0, "Width correction", min=-0.5, max=0.5, step=0.01, source="calipers",
                note="Measure the gauge across the 10 mm line. It should be 9.80 mm; enter 9.80 minus your reading."),
}
D0, D1, PER_MM, T, HANDLE = 4.0, 14.0, 10.0, 2.0, 16.0


def width(d):
    """A flat blade of thickness T jams in a round hole when its corners touch the wall."""
    return sqrt(d * d - T * T)


def build(p):
    ds = [D0 + i * 0.5 for i in range(int((D1 - D0) * 2) + 1)]
    x = lambda d: (d - D0) * PER_MM
    half = lambda d: (width(d) + p.trim) / 2
    top = [(x(d), half(d)) for d in ds]
    end = x(D1)
    outline = [(-3, half(D0) * 0.6), *top, (end + HANDLE, half(D1)), (end + HANDLE, -half(D1)),
               *[(a, -b) for a, b in reversed(top)], (-3, -half(D0) * 0.6)]
    with BuildPart() as g:
        with BuildSketch():
            with BuildLine():
                Polyline(*outline, close=True)
            make_face()
        extrude(amount=T)
        with BuildSketch(Plane.XY.offset(T)):
            for d in ds:
                whole = d == int(d)
                if whole:
                    with Locations((x(d), 0)):
                        Rectangle(0.5, 2 * half(d))
                else:  # short marks at the edge, clear of the numbers
                    with Locations((x(d), half(d)), (x(d), -half(d))):
                        Rectangle(0.5, 2)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
        with BuildSketch(Plane.XY.offset(T)):
            for d in ds:
                if d == int(d) and d >= 5:
                    with Locations((x(d) - 5, 0)):
                        Text(f"{d:g}", font_size=min(4.6, half(d) * 1.15), font_style=FontStyle.BOLD)
            with Locations((end + HANDLE / 2, 0)):
                Text("HOLE", font_size=4, font_style=FontStyle.BOLD, rotation=90)
        extrude(amount=-0.6, mode=Mode.SUBTRACT)
    return g.part
