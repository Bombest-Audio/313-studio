# The 313 mark

An upright "313" inside a thin rectangle that is too short for it. The numerals break out of the top and
bottom of the box. Detroit, thinking outside the box. No other words, no slant, no rules.

Chosen on 2026-11-27: variant C ("35%") from the first rectangle set.

![The 313 mark, gray on black PETG and black on white](mark-preview.png)

`mark-preview.png` is drawn from `mark_cs()`; redraw it if the geometry changes.

## Geometry (cap height = 1.0)

All sizes are fractions of the numerals' cap height. On the case the cap height is 13 mm.

| Part | Value | On the case (cap 13 mm) |
|------|-------|-------------------------|
| Numerals | "313", DIN Condensed Bold, upright | 13 mm tall |
| Digit widths | 3 = 0.419, 1 = 0.282 | 5.45 mm, 3.66 mm |
| Space between digits (ink to ink) | 0.40 | 5.2 mm |
| Width of "313" (ink) | 1.920 | 25.0 mm |
| Box height (outside of the line) | 0.65 | 8.45 mm |
| Box overflow | 0.175 above and 0.175 below | 2.3 mm each |
| Box side clearance (ink to outside of the line) | 0.22 | 2.86 mm |
| Box width (outside of the line) | 1.920 + 2 x 0.22 = 2.360 | 30.7 mm |
| Box line width | 0.054 | 0.7 mm |
| Box corners | square | |
| Gap between line and numeral | 0.046 | 0.6 mm |

Box and numerals share one centre. The box centre is the centre of the ink box of "313".

### Gap rule

The line stops short of each numeral by the gap. Measure the gap from the numeral's convex hull, not its
outline. So the line never shows inside the open side of a 3, and it does not run up into the flag of the 1.
After the cut, drop any piece of line shorter than about 1.5 x the line width (on the case: pieces under
about 1.5 mm). What is left: the two side edges of the box with short returns, and four short pieces of
the top and bottom edges in the spaces between the digits.

### Colour

Light mark on a dark ground. On the case: gray PETG (AMS slot 3) in black PETG, 0.6 mm deep and flush with
the lid top. One-colour print: engraved 0.4 mm. In the app and on paper: one flat colour, no outline.

## Case placement

Centre at board (115.0, -89.5) mm, between the screen window and the pad grid, on the box's centre line.
The free lid there is about 20 mm tall and 50 mm wide; the mark uses 13 x 30.7 mm.
Source: `hardware/enclosure/tools/make_top_shell.py`, `mark_cs()`.

## OLED, 128 x 64 (for the boot splash, lane B2)

`firmware/tools/make_splash.py` draws the existing 5x7 `LOGO_313` glyphs at scale 6: each digit is 30 x 42 px,
advance 36 px, so 6 px between digits, 102 x 42 px in all at x 13, y 5. Keep that. The 5x7 digits are wider
than DIN Condensed, so take the box from the ratios above, but round to whole pixels and use the glyph's
bounding box as its hull:

- Cap height 42 px (y 5 to 46).
- Box height 0.65 x 42 = 27 px: rows y 12 to 38. The digits break out 7 px above and 8 px below.
- Line 2 px (0.054 x 42 = 2.3).
- Side clearance 0.22 x 42 = 9 px: box outside from x 4 to x 123 (120 px wide). The left and right edges are
  x 4-5 and x 122-123.
- Gap 1 px from each digit's bounding box. On a screen there is no printing limit, and 1 px leaves the
  pieces between digits 4 px long (x 44-47 and x 80-83). A 2 px gap would leave 2 px pieces: too short.
- Top edge pieces: x 4-11 (with the left edge), 44-47, 80-83, 116-123 (with the right edge). Same for the
  bottom edge. Rows y 12-13 (top) and y 37-38 (bottom).
- Draw the box first, then the digits, so the digits sit on top where they meet.

The app picture of the box (`app/src/ui/BoxModel.tsx` and the OLED view) uses the same pixel version on the
screen and the case geometry above for the printed lid.
