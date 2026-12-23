"""Turns a photo taken on the photo sheet into a flat, true-scale picture."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .sheets import DICT, PAPERS, TAG

PPMM = 10  # output pixels per millimetre


class PhotoError(ValueError):
    pass


def read_photo(path: Path) -> np.ndarray:
    if path.suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        from PIL import Image, ImageOps
        pillow_heif.register_heif_opener()
        with Image.open(path) as im:
            return cv2.cvtColor(np.asarray(ImageOps.exif_transpose(im).convert("RGB")), cv2.COLOR_RGB2BGR)
    img = cv2.imread(str(path))  # applies the phone's rotation flag
    if img is None:
        raise PhotoError(f"Can't open {path.name} as a photo.")
    return img


def rectify(photo: Path, out: Path, bar_x: float = 100, bar_y: float = 100,
            part_height: float = 0, camera_distance: float = 0) -> dict:
    """bar_x/bar_y: what the 0-100 stretch of the top and left rulers really measures.
    part_height/camera_distance (mm): corrects for the part's top being nearer the lens."""
    for bar in (bar_x, bar_y):
        if not 80 <= bar <= 120:
            raise PhotoError("The 100 mm check should measure between 80 and 120 mm. Reprint the sheet at 100%.")
    img = read_photo(photo)
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICT), cv2.aruco.DetectorParameters())
    detector_params = detector.getDetectorParameters()
    detector_params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector.setDetectorParameters(detector_params)
    corners, ids, _ = detector.detectMarkers(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    found = {} if ids is None else {int(i): c.reshape(4, 2) for i, c in zip(ids.flatten(), corners)}
    paper = max(PAPERS.values(), key=lambda p: len(p.tags.keys() & found.keys()))
    seen = sorted(paper.tags.keys() & found.keys())
    if len(seen) < 4:
        raise PhotoError(f"Only {len(seen)} of the 6 black squares can be read; at least 4 are needed. "
                         "Retake it with the whole sheet in view, no glare, and the squares uncovered.")
    sx, sy = bar_x / 100, bar_y / 100
    src, dst = [], []
    for i in seen:
        x, y = paper.tags[i]
        src += list(found[i])
        dst += [(x * sx, y * sy), ((x + TAG) * sx, y * sy), ((x + TAG) * sx, (y + TAG) * sy), (x * sx, (y + TAG) * sy)]
    src, dst = np.array(src, np.float64), np.array(dst, np.float64)
    H, _ = cv2.findHomography(src, dst, 0)
    error = float(np.linalg.norm(cv2.perspectiveTransform(src[None], H)[0] - dst, axis=1).max())
    x0, y0, x1, y1 = paper.grid
    pad = 6
    left, top = x0 * sx - pad, y0 * sy - pad
    size = (int(((x1 - x0) * sx + 2 * pad) * PPMM), int(((y1 - y0) * sy + 2 * pad) * PPMM))
    view = np.array([[PPMM, 0, -left * PPMM], [0, PPMM, -top * PPMM], [0, 0, 1]], float)
    flat = cv2.warpPerspective(img, view @ H, size, flags=cv2.INTER_AREA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), flat)
    warnings = []
    if error > 0.6:
        warnings.append(f"The sheet doesn't look flat or the lens is bending the picture ({error:.1f} mm off in places). "
                        "Flatten the paper and shoot from farther away with 2x zoom.")
    correction = 1.0
    if part_height and camera_distance:
        if not 0 < part_height < camera_distance:
            raise PhotoError("The camera must be farther away than the part is tall.")
        correction = (camera_distance - part_height) / camera_distance
    elif part_height:
        warnings.append("Give the camera distance too, or sizes at the part's top edge will read large.")
    return {"output": str(out), "paper": paper.name, "markers": len(seen), "pixels_per_mm": PPMM,
            "grid_zero_pixel": [round(pad * PPMM), round(pad * PPMM)], "worst_fit_error_mm": round(error, 2),
            "multiply_top_edge_sizes_by": round(correction, 4), "warnings": warnings}
