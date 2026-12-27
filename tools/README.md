# Clawd's animations

The overlay plays no GIFs. It draws `assets/clips.bin.gz`, which stores every animation as a list of coloured rectangles.
That is why Clawd is sharp at any size and truly transparent.

## Build the file

From this folder, with Node 24 or newer (no packages needed):

```bash
node --import ./loader.mjs export.ts ../assets/clips.bin.gz
```

Then run `../install.sh` and restart Clawd.

## What is where

| File | Content |
| --- | --- |
| `extras.ts` | Animations made for this overlay: hearts, dizzy, party, trophy, rocket, hourglass, fishing and more |
| `export.ts` | Records every scene, smooths the movements and writes the file |
| `loader.mjs` | Lets Node run the TypeScript sources directly |
| `busy-clawd/` | Drawing code from [busy-clawd 1.5.0](https://github.com/samyin999/busy-clawd/tree/bb701493bff6d98fbffce70341e242c0230228aa) by samyin999 (MIT, see its `LICENSE`) |

`busy-clawd/` holds only the files needed here. They differ from the original in one point, rounding: what moves does so
smoothly instead of in whole pixels (`snap`), only the contents of the screens still keep to them (`coarse`). There is also
more room above the scene (`ABOVE`), and `scenes.ts` exports three more names.

## Add your own animation

1. Add an entry to `EXTRAS` in `extras.ts` with `name`, `lasts` (in tenths of a second) and `draw(t)`.
   `him({ look, left, right, squash, ex, ey })` draws Clawd, `r(x, y, width, height, colour)` draws a rectangle.
   With `loop: 12` it repeats from the twelfth tenth of a second on.
2. Build the file (see above).
3. Add the name to `MENU` in `overlay.py`, with an English and a German label. If Clawd should play it on his own, return
   the name from `pick` in `hook.py`.
