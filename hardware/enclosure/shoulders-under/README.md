# Bottom shell for the unit with SHIFT and LIVE under the board

One box has its right-angle SHIFT and LIVE switches soldered to the **bottom** of the board. Their buttons point out
through the bottom shell's back wall instead of the top shell's, so this unit needs its own bottom shell. Every other
box uses the normal shells.

| File | What it is |
|---|---|
| `313box_p5_shell_deep35_logo_shoulders_under_A1_project.3mf` | **Print this.** The deep shell with the back logo, plus two flexure buttons in the back wall and the lip the top slots into (see `../bottom-lip/README.md`). Bambu PETG Basic, black in AMS slot 2 and gray (logo) in slot 3, the same as the shell you already printed. About 2 h 10 min, 5 swaps, with the speaker bar beside it. |
| `313box_p5_shell_deep35_logo_shoulders_under.stl`, `..._inlay.stl` | The shell and the logo inlay as STLs. |
| `shift_section.png` | Cut through the SHIFT button: board, switch, and the tab with its pocket. |

What changed from `p5-shell/313box_p5_shell_deep35_logo.stl`: the lip from `bottom-lip/` (a collar the top slots into, with four bumps that hold it without screws), and:

- **A 7 mm tab in the back wall over each switch** (SHIFT and LIVE). Two 0.6 mm slots free its sides. Its top stops
  0.4 mm under the rim, so the top shell never pins it. It bends from the bottom (15.7 mm long, about 1% strain per
  press), so a press near the top edge pushes the button. SHIFT's tab ends 1.2 mm short of the power switch opening.
- **A 0.45 mm pocket on the inside of each tab.** With the switch under the board, its 3 mm button is centred 3.5 mm
  below the board and its tip reaches 0.15 mm into the wall. The pocket leaves 0.3 mm between tab and tip at rest.

The switch position is the same as on the top side, mirrored: the P5 assembly model's switch, which matches the uxcell
right-angle 6 x 6 x 5 mm part. Use the normal top shell with this one. Its SHIFT and LIVE tabs just have nothing behind
them on this unit.

**Not printed yet.** Check the button tip on the soldered switch: it should sit about 0.45 mm past the board's back edge.

## Speaker holder

The 28 mm speaker sits face down on the floor over the grille. A 1.2 mm ring on the floor centres it, and a printed
bar across its back holds it down with **2 x M3 x 8** screws (the same thread-forming kind as the lid) into two bosses
on the floor, on a diagonal so they clear the front notch and the sensor locators. The bar's centre pad lands on the
magnet first and its ends stop 0.8 mm short of the bosses, so tightening the screws bends the bar and clamps the
speaker without crushing it. The bar prints on the same plate, in black, beside the shell.

The speaker's size (28 mm across, 5.2 mm from face to the back of the magnet) is from the P5 assembly model, not
measured. A speaker up to 0.8 mm taller or about 1.5 mm shorter still clamps; outside that, change `SPEAKER_H` (or
`SPEAKER_D`) in `tools/p5_board.py` and rebuild.

Rebuild from `hardware/enclosure`:

```sh
python3 tools/make_shoulders_under_shell.py --slice   # reads p5-shell/ and replica/; or pass --src, --template, --stock
```
