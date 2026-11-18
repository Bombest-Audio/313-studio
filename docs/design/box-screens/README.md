# Box screens mock

The mock for every on-box screen state of the minimal design (`docs/box-ux.md` section B10, `docs/superpowers/specs/2026-11-17-minimal-ui-design.md`). It draws every state at 128x64, 1-bit, with the same layout, fonts and tile art the firmware will use. The first design's mock (68 tiles with the chip, status and info lines) is in the history of this folder and in PR #3.

Claude Design project: `950a6900-2c74-4fb7-9db3-7edb0e4916a3`, file `Box Screens.dc.html`.

## Files

- `Box Screens.dc.html`: the page. It loads `support.js`, which lives in the Claude Design project and is not copied here.
- `box-render.js`: the renderer. F57 and F57B fonts, 12x12 pad tiles, the step row, the takeover, the boot animation port.
- `box-states.js`: the tiles, grouped by state (`BOX.groups`). Each tile's view is the View contract in `docs/box-ux.md` B3.
- `smoke.js`: prints tiles as ASCII in node, no browser needed.
- `dump-mock.js` and `compare.py`: check the firmware against the mock (see below).
- `shots.js`: makes the PNG sheets in `shots/`.

## Check a tile

```sh
node docs/design/box-screens/smoke.js 7a 8a
```

Pass tile ids (`1a` to `21d`). With no ids it only checks that every tile draws.

## Use

This is the reference for Step 5 (`view.py`, `display.py`, `Oled.tsx`). If a screen changes, change `docs/box-ux.md` first, then this mock, then the code. The F57 glyph table in `box-render.js` and `pixfont.py` must match.

## Check the firmware against the mock

From the repo root:

```sh
node docs/design/box-screens/dump-mock.js /tmp/mock.json
python3 docs/design/box-screens/compare.py /tmp/mock.json
```

This draws every play-screen tile through the mock and through `softscreen.render(view, fade)` in the firmware, and requires the same pixels. It also checks boot tiles 1a, 1b, 1c, 1d and 1f against the matching `splash.bin` frames. It exits 1 on any difference. The play-screen half fails until `softscreen.render` is rewritten for the minimal design (plan Task 5).

It does not cover the team card, the hand-off, the band wipe, or the box's own displayio drawing. Both renderers come from one design, so a pass means they agree, not that the design is right.

## Screenshots

`shots/` holds one PNG sheet per tile group, made by `node shots.js <outdir>`. Animated tiles are drawn at 30% of their loop, so they show one frame only. Run the page itself to see them move.
