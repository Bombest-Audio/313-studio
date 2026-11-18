# Box screens mock

The signed-off mock for every on-box screen state in `docs/box-ux.md` (section B10). It is a Claude Design page that draws 68 tiles at 128x64, 1-bit, with the same regions, fonts and tile art the firmware will use.

Claude Design project: `950a6900-2c74-4fb7-9db3-7edb0e4916a3`, file `Box Screens.dc.html`.

## Files

- `Box Screens.dc.html`: the page. It loads `support.js`, which lives in the Claude Design project and is not copied here.
- `box-render.js`: the renderer. F57 and F57B fonts, map and strip tiles, chip, boot animation port.
- `box-states.js`: the 68 tiles, grouped by state (`BOX.groups`).
- `smoke.js`: prints tiles as ASCII in node, no browser needed.
- `dump-mock.js` and `compare.py`: check the firmware against the mock (see below).
- `shots.js`: makes the PNG sheets in `shots/`.

## Check a tile

```sh
node docs/design/box-screens/smoke.js 7a 8a
```

Pass tile ids (`1a` to `23d`). With no ids it only checks that every tile draws.

## Use

This is the reference for Step 5 (`view.py`, `display.py`, `Oled.tsx`). If a screen changes, change `docs/box-ux.md` first, then this mock, then the code. The F57 glyph table in `box-render.js` and `pixfont.py` must match.

## Check the firmware against the mock

From the repo root:

```sh
node docs/design/box-screens/dump-mock.js /tmp/mock.json
python3 docs/design/box-screens/compare.py /tmp/mock.json
```

This draws every play-screen tile (150 frames across 54 tiles) through the mock and through `softscreen.render()` in the firmware, and requires the same pixels. It also checks boot tiles 1a, 1b, 1c, 1d and 1f against the matching `splash.bin` frames. It exits 1 on any difference.

It does not cover the team card, the hand-off, or the box's own displayio drawing. Both renderers come from one design, so a pass means they agree, not that the design is right.

## Screenshots

`shots/` holds one PNG sheet per tile group, made by `node shots.js <outdir>`. Animated tiles are drawn at 30% of their loop, so they show one frame only. Run the page itself to see them move.
