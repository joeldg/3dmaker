"""A quick four-view picture of a mesh, so a model can be checked by eye without opening the viewer."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import trimesh

VIEWS = {  # name: (right, up) on the page
    "Top": ((1, 0, 0), (0, 1, 0)),
    "Front": ((1, 0, 0), (0, 0, 1)),
    "Right": ((0, 1, 0), (0, 0, 1)),
    "Angle": ((0.75, 0.66, 0), (-0.38, 0.43, 0.82)),
}


def _draw(mesh, right, up, px):
    r = np.array(right, float); r /= np.linalg.norm(r)
    u = np.array(up, float); u -= r * (u @ r); u /= np.linalg.norm(u)
    toward = np.cross(r, u)
    img = np.full((px, px, 3), 250, np.uint8)
    v = mesh.vertices - mesh.bounds.mean(axis=0)
    xy = np.c_[v @ r, v @ u]
    span = max(np.ptp(xy[:, 0]), np.ptp(xy[:, 1]), 1e-6)
    scale = px * 0.78 / span
    pts = np.c_[px / 2 + xy[:, 0] * scale, px / 2 - xy[:, 1] * scale]
    light = r * -0.35 + u * 0.5 + toward * 0.8
    light /= np.linalg.norm(light)
    shade = 0.45 + 0.55 * np.clip(mesh.face_normals @ light, 0, 1)
    height = v @ toward * scale
    depth = np.full((px, px), -np.inf)
    for f in np.where(mesh.face_normals @ toward > 1e-6)[0]:
        idx = mesh.faces[f]
        (x0, y0), (x1, y1), (x2, y2) = pts[idx]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        lo_x, hi_x = max(int(min(x0, x1, x2)), 0), min(int(max(x0, x1, x2)) + 2, px)
        lo_y, hi_y = max(int(min(y0, y1, y2)), 0), min(int(max(y0, y1, y2)) + 2, px)
        if abs(area) < 1e-9 or lo_x >= hi_x or lo_y >= hi_y:
            continue
        gx, gy = np.arange(lo_x, hi_x) + 0.5, (np.arange(lo_y, hi_y) + 0.5)[:, None]
        b = ((gx - x0) * (y2 - y0) - (x2 - x0) * (gy - y0)) / area
        c = ((x1 - x0) * (gy - y0) - (gx - x0) * (y1 - y0)) / area
        z = height[idx[0]] * (1 - b - c) + height[idx[1]] * b + height[idx[2]] * c
        box = depth[lo_y:hi_y, lo_x:hi_x]
        hit = (b >= -1e-6) & (c >= -1e-6) & (b + c <= 1 + 1e-6) & (z > box)
        box[hit] = z[hit]
        img[lo_y:hi_y, lo_x:hi_x][hit] = shade[f] * np.array([205, 196, 176])
    # Darken sudden changes in depth, so engraving and holes show even face-on.
    filled = np.where(np.isfinite(depth), depth, np.nanmin(np.where(np.isfinite(depth), depth, np.nan)) - 50)
    step = np.zeros((px, px), bool)
    for axis in (0, 1):
        bend = np.abs(np.roll(filled, 1, axis) + np.roll(filled, -1, axis) - 2 * filled)
        step |= bend > 0.25 * scale
    img[step] = (img[step] * 0.45).astype(np.uint8)
    return img, np.ptp(xy[:, 0]), np.ptp(xy[:, 1])


def render(stl: Path, out: Path, px: int = 520) -> Path:
    mesh = trimesh.load_mesh(stl)
    tiles = []
    for name, (r, u) in VIEWS.items():
        img, w, h = _draw(mesh, r, u, px)
        label = name if name == "Angle" else f"{name}   {w:.1f} x {h:.1f} mm"
        cv2.putText(img, label, (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (60, 60, 60), 1, cv2.LINE_AA)
        cv2.rectangle(img, (0, 0), (px - 1, px - 1), (215, 215, 215), 1)
        tiles.append(img)
    sheet = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
    cv2.imwrite(str(out), sheet)
    return out
