# 3dmaker

Turns a broken, whole or missing plastic part into a file that prints and fits.

## Start
1. Double-click **Start Viewer.command**, or run `./run view` in Terminal. The first start downloads its tools, so give it a few minutes. It needs [uv](https://docs.astral.sh/uv/) (`brew install uv`).
2. In the viewer, pick any part, then **Print > Add a printer**. Do this once per printer.
3. Print the **Photo sheet** and **Reference card** on paper at 100%, and check the ruler with calipers.
4. Print the **Clearance test** once for each printer and material. Tell Claude which holes were press, snug and sliding.

**Fresh copy from GitHub?** Run `./run build all` once to create the gauge and example files. Your own part folders and `printers.json` are never checked in.

## Make a part
Tell Claude, with photos: "This clip from my dishwasher snapped," "I need three more of these," or "Something is missing here." Claude follows `CLAUDE.md`: measure, model, fit test, adjust, print.

## Use it as a Claude project
Create a project, connect this folder, and paste all of `CLAUDE.md` into the project's instructions.

## How this repo changes
It stays a clean toolkit. When a part goes wrong in a way the next one could too, the fix goes into the instructions or tools, with a row in `docs/lessons.md`. Nothing else gets added.

## What's where
| | |
|---|---|
| `CLAUDE.md` | The instructions Claude works from |
| `parts/` | One folder per part. `example-tube-clip` shows the pattern |
| `kit/` | Printable gauges, and paper sheets in `kit/sheets/` |
| `fits.toml` | Clearances that work on your printers |
| `printers.json` | Your printer setups. Created by the viewer; keep it private |
| `maker/` | The tools and viewer |
| `docs/lessons.md` | What real use has taught us, and what changed because of it |
| `docs/design.md` | Why it works the way it does |

The viewer can only be opened from this computer. The 3D display uses [three.js](https://threejs.org) (MIT licence).
