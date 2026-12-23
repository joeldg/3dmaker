"""Printable paper: the photo sheet and the reference card."""
from __future__ import annotations

from dataclasses import dataclass
from math import radians, tan
from pathlib import Path

import cv2

MARGIN, TAG = 10.0, 18.0
DICT = cv2.aruco.DICT_4X4_50


@dataclass(frozen=True)
class Paper:
    name: str
    w: float
    h: float
    first_id: int

    @property
    def tags(self) -> dict[int, tuple[float, float]]:
        """Marker id -> top-left corner, mm from the top left of the page."""
        r, b, m = self.w - MARGIN - TAG, self.h - MARGIN - TAG, (self.h - TAG) / 2
        spots = [(MARGIN, MARGIN), (r, MARGIN), (MARGIN, m), (r, m), (MARGIN, b), (r, b)]
        return {self.first_id + i: s for i, s in enumerate(spots)}

    @property
    def grid(self) -> tuple[float, float, float, float]:
        """x0, y0, x1, y1 of the measuring area: whole centimetres, centred."""
        w = (self.w - 2 * (MARGIN + TAG + 7)) // 10 * 10
        h = (self.h - 2 * (MARGIN + TAG + 7)) // 10 * 10
        return (self.w - w) / 2, (self.h - h) / 2, (self.w + w) / 2, (self.h + h) / 2


PAPERS = {"letter": Paper("letter", 215.9, 279.4, 0), "a4": Paper("a4", 210.0, 297.0, 10)}


def _page(path: Path, paper: Paper):
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas
    c = Canvas(str(path), pagesize=(paper.w * mm, paper.h * mm))
    c.setViewerPreference("PrintScaling", "None")
    c.setTitle(path.stem.replace("-", " "))
    c.translate(0, paper.h * mm)
    c.scale(mm, -mm)  # millimetres from the top left
    return c


def _text(c, x, y, s, size=3.0, bold=False, align="left", rotate=0, grey=0.0):
    c.saveState()
    c.translate(x, y)
    c.rotate(rotate)
    c.scale(1, -1)
    c.setFillGray(grey)
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}[align](0, 0, s)
    c.restoreState()


def _tag(c, tag_id, x, y):
    bits = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(DICT), tag_id, 6)
    cell = TAG / 6
    c.setFillGray(0)
    c.rect(x, y, TAG, TAG, stroke=0, fill=1)
    c.setFillGray(1)
    for row in range(6):
        for col in range(6):
            if bits[row, col]:
                c.rect(x + col * cell, y + row * cell, cell, cell, stroke=0, fill=1)


def photo_sheet(path: Path, paper: Paper) -> Path:
    c = _page(path, paper)
    x0, y0, x1, y1 = paper.grid
    for tag_id, (x, y) in paper.tags.items():
        _tag(c, tag_id, x, y)
    for i in range(int(x1 - x0) // 5 + 1):
        c.setLineWidth(0.22 if i % 2 == 0 else 0.1)
        c.setStrokeColorRGB(0.62, 0.78, 0.76)
        c.line(x0 + i * 5, y0, x0 + i * 5, y1)
    for i in range(int(y1 - y0) // 5 + 1):
        c.setLineWidth(0.22 if i % 2 == 0 else 0.1)
        c.line(x0, y0 + i * 5, x1, y0 + i * 5)
    c.setStrokeGray(0)
    c.setLineWidth(0.3)
    c.rect(x0, y0, x1 - x0, y1 - y0, stroke=1, fill=0)
    c.setLineWidth(0.13)
    for i in range(int(x1 - x0) + 1):
        n = 4.0 if i % 10 == 0 else 2.8 if i % 5 == 0 else 1.7
        c.line(x0 + i, y0, x0 + i, y0 - n)
        c.line(x0 + i, y1, x0 + i, y1 + n)
        if i % 10 == 0:
            _text(c, x0 + i, y0 - 4.8, str(i), 2.6, align="center")
    for i in range(int(y1 - y0) + 1):
        n = 4.0 if i % 10 == 0 else 2.8 if i % 5 == 0 else 1.7
        c.line(x0, y0 + i, x0 - n, y0 + i)
        c.line(x1, y0 + i, x1 + n, y0 + i)
        clear = all(not (ty - 2 < y0 + i < ty + TAG + 2) for _, ty in paper.tags.values())
        if i % 10 == 0 and clear:
            _text(c, x0 - 4.7, y0 + i + 0.9, str(i), 2.6, align="right")
        elif i % 10 == 0:  # keep white space around the black squares
            _text(c, x0 + 0.8, y0 + i - 0.7, str(i), 2.6)
    mid = paper.w / 2
    _text(c, mid, MARGIN + 4, "3dmaker photo sheet", 4.6, True, "center")
    _text(c, mid, MARGIN + 9, "Print at 100% (actual size), then measure 0 to 100 on the top and left rulers.", 2.9, align="center")
    _text(c, mid, MARGIN + 13, "If either isn't exactly 100 mm, tell Claude what you measured.", 2.9, align="center")
    f = paper.h - MARGIN - 11
    _text(c, mid, f, "Lay the part flat inside the grid. Keep at least four black squares fully visible.", 2.9, align="center")
    _text(c, mid, f + 4, "Shoot straight down from 50 cm or more, zoomed in 2x, in even light.", 2.9, align="center")
    _text(c, mid, f + 8, f"{paper.name.upper() if paper.name == 'a4' else 'Letter'}, millimetres", 2.6, align="center", grey=0.4)
    c.save()
    return path


THREADS = [  # label, major diameter, pitch in mm
    ("M3", 3, 0.5), ("M4", 4, 0.7), ("M5", 5, 0.8), ("M6", 6, 1.0), ("M8", 8, 1.25), ("M10", 10, 1.5),
    ("#6-32", 3.51, 25.4 / 32), ("#8-32", 4.17, 25.4 / 32), ("#10-24", 4.83, 25.4 / 24), ("#10-32", 4.83, 25.4 / 32),
    ("1/4-20", 6.35, 25.4 / 20), ("5/16-18", 7.94, 25.4 / 18), ("3/8-16", 9.53, 25.4 / 16),
]


def reference_card(path: Path, paper: Paper) -> Path:
    c = _page(path, paper)
    left = 15.0
    _text(c, left, 18, "3dmaker reference card", 5.2, True)
    _text(c, left, 23.5, "Print at 100% (actual size). The bar must measure exactly 100 mm; if it doesn't, nothing here is true size.", 2.9)
    c.setLineWidth(0.15)
    for i in range(101):
        c.line(left + i, 31, left + i, 31 - (4 if i % 10 == 0 else 2.8 if i % 5 == 0 else 1.7))
    c.line(left, 31, left + 100, 31)
    for i in range(0, 101, 10):
        _text(c, left + i, 34.5, str(i), 2.6, align="center")

    _text(c, left, 45, "Circles: set a round part on top", 3.6, True)
    x, y = left, 60.0
    for d in (3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20):
        c.circle(x + d / 2, y, d / 2)
        _text(c, x + d / 2, 74, str(d), 2.6, align="center")
        x += d + 4
    _text(c, left, 86, "Outside corners: lay a corner over the arc", 3.6, True)
    x = left
    for r in (1, 2, 3, 4, 5, 6, 8, 10, 12, 15):
        c.line(x, 108, x, 91 + r)
        c.line(x + r, 91, x + 15, 91)
        c.arc(x, 91, x + 2 * r, 91 + 2 * r, 180, 90)
        _text(c, x + 8.5, 104.5, f"R{r}", 2.8, align="center")
        x += 18
    _text(c, left, 121, "Screws: match the teeth, then the diameter", 3.6, True)
    _text(c, left, 125.5, "Lay the screw against a comb. The teeth should line up along its whole length.", 2.9)
    y = 134.0
    for label, dia, pitch in THREADS:
        n = int(60 / pitch)
        depth = min(0.5 * pitch / tan(radians(30)) * 0.75, 2)
        p = c.beginPath()
        p.moveTo(left + 24, y)
        for i in range(n):
            p.lineTo(left + 24 + (i + 0.5) * pitch, y - depth)
            p.lineTo(left + 24 + (i + 1) * pitch, y)
        c.setLineWidth(0.12)
        c.drawPath(p)
        _text(c, left, y, label, 3.4, True)
        c.circle(left + 100, y - 1.4, dia / 2)
        _text(c, left + 110, y, f"{dia:g} mm across, {pitch:.2f} mm pitch", 2.9)
        y += 10.2 if dia < 9 else 11
    c.save()
    return path


def write_all(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for p in PAPERS.values():
        out += [photo_sheet(folder / f"photo-sheet-{p.name}.pdf", p), reference_card(folder / f"reference-card-{p.name}.pdf", p)]
    return out
