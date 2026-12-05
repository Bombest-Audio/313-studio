# Bottom shell with a lip (standard units)

The deep shell with the back logo (`p5-shell/313box_p5_shell_deep35_logo`) plus a lip the top shell slots into, so the
top stays put without screws. Screws still go in the same holes. Use the [under-board switch version](../shoulders-under/README.md)
for the unit with SHIFT and LIVE soldered to the underside.

| File | What it is |
|---|---|
| `313box_p5_shell_deep35_logo_lip_A1_project.3mf` | **Print this.** Bambu PETG Basic, black in AMS slot 2 and gray (logo) in slot 3. About 2 h 11 min, 67 g black and 1.3 g gray, 5 swaps, with the speaker bar beside it. |
| `313box_p5_shell_deep35_logo_lip.stl`, `..._inlay.stl` | The shell and the logo inlay as STLs. |

The lip:

- **A collar 2.5 mm tall and 1.2 mm thick round the rim, outside the outline.** The top shell's skirt drops into it with
  0.15 mm all round. A 0.5 mm lead-in on its inner top edge guides the top in.
- **Four bumps hold the top.** Two on the left wall and two on the right stand 0.3 mm in from the collar, so they press
  0.15 mm into the skirt. They're ramped at the top, so the top pushes in and pulls off by hand.
- **Gaps over SHIFT and LIVE.** The collar stops short of the shoulder-button tabs so it never touches them.
- **The collar's foot** wraps 1.5 mm down the outside of the wall with a 45° underside, so it prints without supports.

The box is 2.7 mm wider and longer (136.3 x 112.3 mm) and 2.5 mm taller at the rim than the plain shell. The lip is
checked against the top shell model, not printed yet. Print one and test the lid, buttons and speaker before printing the batch.

## Speaker holder

For the DWEII 3 W 8 ohm cavity speaker (JST-PH2.0 lead): a 28 mm square body, 44 mm across its two ears, 15 mm deep,
from its listing. It sits face down on the floor over the grille with its ears running left and right. Four corner
guides on the floor centre it, leaving room for the ears between them. A printed bar across its back holds it down
with **2 x M3 x 8** screws (the same thread-forming kind as the lid) into two posts just past the ear tips. The bar's
centre pad lands on the speaker first and its ends stop 0.8 mm short of the posts, so tightening the screws bends
the bar and clamps the speaker without crushing it. The bar prints on the same plate, in black, beside the shell.

The four motion-sensor locators on the floor are gone: the right ear needs that spot and the event boxes have no
motion sensor. The size is from the listing, not measured: a speaker up to 0.8 mm taller or about 1.5 mm shorter
than 15 mm still clamps. Otherwise change `SPEAKER_BODY` / `SPEAKER_H` in `tools/p5_board.py` and rebuild.

Rebuild from `hardware/enclosure` (this also rebuilds `shoulders-under/`):

```sh
python3 tools/make_shoulders_under_shell.py --slice   # reads p5-shell/ and replica/; or pass --src, --template, --stock
```
