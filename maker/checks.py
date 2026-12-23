"""Printability checks on a finished mesh."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh

THIN_MM = 0.8  # two lines from a 0.4 mm nozzle


def wall_thickness(mesh: trimesh.Trimesh, samples: int = 1500) -> np.ndarray:
    """Distance straight through the material from random surface points."""
    pts, faces = trimesh.sample.sample_surface(mesh, samples, seed=1)
    inward = -mesh.face_normals[faces]
    start = pts + inward * 1e-3
    hits, rays, _ = mesh.ray.intersects_location(start, inward, multiple_hits=True)
    depth = np.full(len(pts), np.inf)
    np.minimum.at(depth, rays, np.linalg.norm(hits - start[rays], axis=1))
    return depth[np.isfinite(depth)]


def check_mesh(stl: Path) -> dict:
    mesh = trimesh.load_mesh(stl)
    size = mesh.extents
    warnings = []
    if not mesh.is_watertight:
        warnings.append("The surface has gaps, so a slicer may fill it wrongly. The model needs fixing before printing.")
    depth = wall_thickness(mesh)
    thin = float((depth < THIN_MM).mean()) if len(depth) else 0.0
    thinnest = float(np.percentile(depth, 1)) if len(depth) else None
    if thin > 0.03:
        warnings.append(f"Some walls are thinner than {THIN_MM} mm (about {thin:.0%} of the surface) and may not print with a 0.4 mm nozzle. Sharp edges and engraved text also count here.")
    contact = float(mesh.area_faces[(mesh.triangles[:, :, 2].max(axis=1) < 0.05)].sum())
    if contact < 25:
        warnings.append(f"Only {contact:.0f} mm² touches the bed. Use a brim, or print it in another orientation.")
    return {
        "size_mm": [round(float(v), 2) for v in size],
        "watertight": bool(mesh.is_watertight),
        "bodies": int(mesh.body_count),
        "thinnest_wall_mm": None if thinnest is None else round(thinnest, 2),
        "bed_contact_mm2": round(contact, 1),
        "warnings": warnings,
    }
