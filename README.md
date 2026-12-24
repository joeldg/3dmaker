# 3dmaker

**Broke a plastic clip, knob or bracket? Take a photo, and print a new one.**

3dmaker is a simple tool for homeowners and makers of all kinds. It helps you recreate broken, worn-out or missing plastic pieces yourself, when you need them. No waiting on the manufacturer, and no sending things back.

You don't need to know how to design in 3D. You show [Claude](https://claude.ai) the part and answer a few questions. Claude works out the shape and makes a file your 3D printer can print.

## How it works

1. **Take a photo.** Put the part on the printable [photo sheet](kit/sheets/). Its grid lets the photo be measured.
2. **Say what happened.** "This clip snapped at the bend." "I need two more of these." "Something is missing here."
3. **Get a 3D model.** Claude makes the new part, thicker where the old one broke, and asks you to measure anything that has to fit exactly.
4. **Print a small test piece.** It takes a little plastic and shows whether the size is right.
5. **Print the real thing.** If it's slightly off, change one number and print again.

## Real examples

These are real parts that needed replacing, shown from photo to model to print.

### A blackout blind clip that snapped

| The original | The new model |
|:---:|:---:|
| <img src="docs/examples/blind-clip-original.jpg" width="400" alt="Three clear plastic pieces on a measuring grid: two halves of a snapped clip, and a pull tab with a round hole"> | <img src="docs/examples/blind-clip-model.png" width="400" alt="3D model of a folded clip with a pull tab hanging from its bend"> |
| **Fresh off the printer** | **Clip and tab together, on the measuring sheet** |
| <img src="docs/examples/blind-clip-printed.jpg" width="400" alt="The printed clip and pull tab in white plastic, side by side on the print bed"> | <img src="docs/examples/blind-clip-assembled.jpg" width="400" alt="The printed clip with the pull tab hanging from its bend, on a measuring grid"> |

**The problem:** this clear clip grips the bottom of a pull-down blind, and you pull on the tab to lower it. It snapped in two at the bend.

**The fix:** the two halves were measured from the photo and joined back into one clip. The bend is about a third thicker, and the clip prints on its side so the layers wrap around the bend instead of splitting there. The pull tab was remade to match.

### A sunshade clip, when you need two and have one

| The original | The new model |
|:---:|:---:|
| <img src="docs/examples/sunshade-clip-original.jpg" width="400" alt="A black C-shaped plastic clip with a small loop, on a measuring grid"> | <img src="docs/examples/sunshade-clip-model.png" width="400" alt="3D model of the sunshade clip"> |
| **Fresh off the printer** | **Original (left) and new clip (right)** |
| <img src="docs/examples/sunshade-clip-printed.jpg" width="400" alt="The printed sunshade clip in black plastic, standing on the print bed"> | <img src="docs/examples/sunshade-clip-compared.jpg" width="400" alt="Two black C-shaped clips on a measuring grid: the printed one, with a thicker loop, beside the original"> |

**The problem:** the sunshade needs two of these clips, and one broke.

**The fix:** the good clip is the pattern for new ones. It was measured from photos, then made stronger: the loop is thicker, and the corner where it meets the clip is rounded so it's less likely to crack there. It's designed for nylon, a tough plastic.

### A grow tent corner that kept cracking

| The original | The new model |
|:---:|:---:|
| <img src="docs/examples/tent-corner-original.jpg" width="400" alt="A metal corner piece joining three tubes, with cracks where the tubes meet"> | <img src="docs/examples/tent-corner-model.png" width="400" alt="3D model of a three-way corner with a thick, solid middle"> |
| **Fresh off the printer** | **New corner (top) and original (bottom)** |
| <img src="docs/examples/tent-corner-printed.jpg" width="400" alt="The printed tent corner in black plastic, standing on the print bed"> | <img src="docs/examples/tent-corner-compared.jpg" width="400" alt="The black printed corner, with thicker arms and a solid middle, above the metal original on a measuring grid"> |

**The problem:** this corner joins three tent poles. The original is thin welded metal, and it cracks where the tubes meet when the tent is put up and taken down.

**The fix:** not a copy, but a redesign in tough nylon. The middle is solid, the inside corner is filled in, and the walls are thicker. The holes for the poles' push buttons are still there.

> **Where these stand:** all three have been printed, and the blind clip and its tab go together. They were sized from photos, and haven't yet been proven to fit the blind, the sunshade or the tent.

## What you need

- **A 3D printer,** and its usual slicer app. Bambu and Snapmaker U1 printers have the most built-in help, and the 3MF files open in other slicers too.
- **Claude,** able to open this folder on your computer.
- **A Mac** for the viewer, where you turn the model around, change sizes and send it to print.
- **A paper printer** for the photo sheet, and ideally **calipers**, a cheap tool for measuring exactly.

## When not to print a part

Buy a proper replacement if a failure could hurt someone: mains electrics, gas, brakes, climbing or lifting gear, child seats, medical devices or power tool guards. Test anything that carries weight before you rely on it.

## Set it up

1. Double-click **Start Viewer.command**, or run `./run view` in Terminal. The first start downloads its tools, so give it a few minutes. It needs [uv](https://docs.astral.sh/uv/) (`brew install uv`).
2. In the viewer, pick any part, then **Print > Add a printer**. Do this once per printer.
3. Print the **Photo sheet** and **Reference card** on paper at 100%, and check the ruler with calipers.
4. Print the **Clearance test** once for each printer and material. Tell Claude which holes were press, snug and sliding.

**Fresh copy from GitHub?** Run `./run build all` once to create the gauge and example files. Your own part folders and `printers.json` are never checked in.

Then show Claude your part. Claude follows the instructions in `CLAUDE.md`: measure, model, fit test, adjust, print.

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
| `docs/examples/` | Pictures for the examples above |
| `docs/lessons.md` | What real use has taught us, and what changed because of it |
| `docs/design.md` | Why it works the way it does |

The viewer can only be opened from this computer. The 3D display uses [three.js](https://threejs.org) (MIT licence).
