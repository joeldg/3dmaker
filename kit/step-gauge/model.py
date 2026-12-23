"""Staircase for slots and gaps, 1 to 10 mm in half-millimetre steps."""
from build123d import *
from maker.params import Dim

PARAMS = {
    "step_length": Dim(7, "Step length", min=6, max=12, step=0.5),
    "gauge_width": Dim(12, "Gauge width", min=8, max=30, step=1),
}


def build(p):
    heights = [1 + i * 0.5 for i in range(19)]
    L = p.step_length
    with BuildPart() as g:
        for i, h in enumerate(heights):
            with Locations((i * L, 0, 0)):
                Box(L, p.gauge_width, h, align=(Align.MIN, Align.CENTER, Align.MIN))
    part = g.part
    for i, h in enumerate(heights):
        depth = 0.4 if h < 2 else 0.6
        label = Pos(i * L + L / 2, 0, h - depth) * Rot(0, 0, 90) * Text(f"{h:g}", font_size=4.4, font_style=FontStyle.BOLD)
        part -= extrude(label, amount=depth)
    return part
