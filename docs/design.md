# 3dmaker: design and build plan

Approved 2026-12-22 ("yes, go ahead with your defaults").

**Why:** turn a broken, whole or missing plastic part into a file that prints and fits.

## Goals
- One repeatable routine for three cases: **broken**, **duplicate**, **missing** (only the space exists).
- Measuring aids: a photo sheet, reference card, printable gauges, and a clearance test per printer and material.
- Adjustable models: every critical dimension is one named number.
- Export 3MF, STL and STEP.
- A local web viewer: rotate, measure, adjust, export, open in a slicer, print.

## Not goals
- No automatic photo-to-3D. Photos give shape; calipers give fit.
- No Bambu Developer Mode or cloud reverse-engineering. Bambu jobs are handed to Bambu's own apps.
- No print ever starts without a person confirming it.

## Approaches considered
| Approach | Trade-off | |
|---|---|---|
| **Code CAD (build123d) + local web viewer** | Exact dimensions, repeatable, real STEP output; models are written as code | **chosen** |
| Drive SolidCraft or Blender live | Nice to look at; ties every part to one app being open, and Blender meshes are awkward to re-dimension | |
| Browser-only app (no local server) | Nothing to start; cannot launch slicers or reach printers | |

## Decisions
- The viewer runs on the Mac and listens only on 127.0.0.1.
- Slicing uses the slicer already installed, with its own built-in printer profiles. Their
  command lines do not resolve `inherits`/`include`, so we flatten profiles first.
- Bambu: sliced file opens in Bambu Connect if installed, otherwise Bambu Studio; the person presses Print there.
- Klipper/Moonraker (including Snapmaker U1): uploaded and started over the network after confirmation,
  only if the printer reports it is idle.
- A sliced file is tied to the exact model and printer setup it came from. If either changes, it must be sliced again.
- Models build in a separate process, so a bad model cannot take down the viewer, and a failed
  rebuild never replaces the last good files.

## Build order
1. Part engine: params, build, checks, preview (`maker/library.py`, `params.py`, `build.py`, `worker.py`, `threemf.py`)
2. Measuring kit: sheets, photo correction (`sheets.py`, `photo.py`), gauges (`kit/*/model.py`)
3. Viewer (`server.py`, `web/`)
4. Slicing and sending (`slicers.py`, `printers.py`)
5. Instructions (`CLAUDE.md`, `README.md`)

## Inputs most likely to bite (each has a test)
- Paper sheet printed at the wrong scale
- Photo with too few markers visible
- A dimension that makes the model fail to build
- Sliced file older than the model
- Printer already busy when Print is pressed
