"""Snap-on tube clip with a screw tab. A worked example of an adjustable part with a fit test."""
from build123d import *
from maker.params import Dim

PARAMS = {
    "tube": Dim(16.0, "Tube diameter", min=5, max=60, step=0.1, source="calipers"),
    "clearance": Dim(0.2, "Clearance on diameter", min=0, max=1, step=0.05, source="gauge",
                     note="Use the snug number from the clearance test for your printer and material."),
    "wall": Dim(2.8, "Wall thickness", min=1.6, max=6, step=0.2),
    "grip": Dim(0.82, "Mouth width, as a share of the tube", min=0.6, max=0.98, step=0.01, unit="x",
                note="Smaller grips harder and is more likely to crack when snapped on."),
    "clip_width": Dim(14, "Clip width", min=5, max=60, step=0.5),
    "screw": Dim(4.4, "Screw hole", min=2, max=8, step=0.1, note="4.4 clears an M4 or #8 screw."),
}


def ring(p, length):
    """The C-shaped grip. Printed on its side so layers run around the curve and don't split."""
    r = (p.tube + p.clearance) / 2
    mouth = p.tube * p.grip
    with BuildPart() as c:
        with BuildSketch() as s:
            Circle(r + p.wall)
            Circle(r, mode=Mode.SUBTRACT)
            with Locations((0, r)):
                Rectangle(mouth, 2 * (r + p.wall) * 0.75, mode=Mode.SUBTRACT, align=(Align.CENTER, Align.CENTER))
            tips = s.vertices().filter_by(lambda v: abs(abs(v.X) - mouth / 2) < 1e-3)
            fillet(tips, p.wall * 0.25)  # no sharp tips: easier to snap on, less likely to crack
        extrude(amount=length)
    return c.part


def build(p):
    r = (p.tube + p.clearance) / 2
    tab, plate = p.screw * 3.2, p.wall + 1.2
    y = -(r + p.wall)
    with BuildPart() as clip:
        add(ring(p, p.clip_width))
        with BuildSketch():
            with Locations((0, y)):
                Rectangle(2 * r + 2 * tab, plate, align=(Align.CENTER, Align.MIN))
            Circle(r, mode=Mode.SUBTRACT)
        extrude(amount=p.clip_width)
        with BuildSketch(Plane.XZ.offset(-(y + plate))):
            with Locations((r + tab / 2 + 1, p.clip_width / 2), (-(r + tab / 2 + 1), p.clip_width / 2)):
                Circle(p.screw / 2)
        extrude(amount=plate * 2, both=True, mode=Mode.SUBTRACT)
    return clip.part


def fit_test(p):
    """Just a thin slice of the grip: a few minutes of printing to check the snap."""
    return ring(p, 5)
