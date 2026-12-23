import subprocess

import cv2
import numpy as np
import pytest

from maker.photo import PPMM, PhotoError, rectify
from maker.sheets import PAPERS, TAG, photo_sheet

PX = 6  # test page resolution, px per mm


def page(paper, part_mm=(40, 25), stretch=1.0):
    """Draw the sheet from the same geometry, with a dark rectangle 'part' on the grid."""
    img = np.full((int(paper.h * PX), int(paper.w * PX), 3), 255, np.uint8)
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    s = int(TAG * PX)
    for i, (x, y) in paper.tags.items():
        x, y = int(x * PX), int(y * PX)
        img[y:y + s, x:x + s] = cv2.aruco.generateImageMarker(d, i, s)[..., None]
    x0, y0 = (np.array(paper.grid[:2]) + 30) * PX
    cv2.rectangle(img, (int(x0), int(y0)), (int(x0 + part_mm[0] / stretch * PX) - 1, int(y0 + part_mm[1] / stretch * PX) - 1), (40, 30, 160), -1)
    return img


def tilt(img):
    h, w = img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[180, 120], [w - 40, 60], [w + 90, h + 30], [60, h - 60]])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (w + 200, h + 150), borderValue=(90, 100, 110))


def part_size(path):
    b, g, r = cv2.split(cv2.imread(str(path)).astype(int))
    ys, xs = np.where((r > 100) & (g < 90))
    return (np.ptp(xs) + 1) / PPMM, (np.ptp(ys) + 1) / PPMM


@pytest.mark.parametrize("paper", PAPERS.values(), ids=PAPERS)
def test_tilted_photo_comes_out_true_to_size(tmp_path, paper):
    cv2.imwrite(str(tmp_path / "p.jpg"), tilt(page(paper)))
    r = rectify(tmp_path / "p.jpg", tmp_path / "o.png")
    assert r["paper"] == paper.name and r["markers"] == 6 and not r["warnings"]
    assert part_size(tmp_path / "o.png") == pytest.approx((40, 25), abs=0.35)


def test_paper_printed_at_the_wrong_scale_is_corrected(tmp_path):
    # Everything on the paper came out 96% size, so a real 40 mm part covers more of the grid.
    cv2.imwrite(str(tmp_path / "p.png"), tilt(page(PAPERS["letter"], stretch=0.96)))
    rectify(tmp_path / "p.png", tmp_path / "o.png", bar_x=96, bar_y=96)
    assert part_size(tmp_path / "o.png") == pytest.approx((40, 25), abs=0.35)


def test_two_squares_may_be_covered_but_not_three(tmp_path):
    img = page(PAPERS["letter"])
    boxes = [(int(x * PX), int(y * PX)) for x, y in PAPERS["letter"].tags.values()]
    for n, (x, y) in enumerate(boxes[:3], 1):
        img[y:y + 60, x:x + 60] = 200
        cv2.imwrite(str(tmp_path / "p.png"), tilt(img))
        if n < 3:
            rectify(tmp_path / "p.png", tmp_path / "o.png")
            assert part_size(tmp_path / "o.png") == pytest.approx((40, 25), abs=0.35)
        else:
            with pytest.raises(PhotoError, match="Only 3 of the 6"):
                rectify(tmp_path / "p.png", tmp_path / "o.png")


def test_height_correction(tmp_path):
    cv2.imwrite(str(tmp_path / "p.png"), page(PAPERS["letter"]))
    r = rectify(tmp_path / "p.png", tmp_path / "o.png", part_height=20, camera_distance=500)
    assert r["multiply_top_edge_sizes_by"] == 0.96


def test_printed_pdf_is_recognised(tmp_path):
    """The real PDF, not the test drawing, has to scan and measure correctly."""
    pdf = photo_sheet(tmp_path / "s.pdf", PAPERS["letter"])
    try:
        subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", str(pdf), str(tmp_path / "s")], check=True)
    except FileNotFoundError:
        pytest.skip("pdftoppm isn't installed")
    img = cv2.imread(str(tmp_path / "s.png"))
    x0, y0 = PAPERS["letter"].grid[:2]
    k = 150 / 25.4
    cv2.rectangle(img, (round((x0 + 30) * k), round((y0 + 30) * k)), (round((x0 + 70) * k) - 1, round((y0 + 55) * k) - 1), (40, 30, 160), -1)
    cv2.imwrite(str(tmp_path / "p.png"), tilt(img))
    r = rectify(tmp_path / "p.png", tmp_path / "o.png")
    assert r["markers"] == 6 and r["worst_fit_error_mm"] < 0.3
    assert part_size(tmp_path / "o.png") == pytest.approx((40, 25), abs=0.35)
