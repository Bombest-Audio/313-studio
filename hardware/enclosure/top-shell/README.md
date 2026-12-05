# 313 Box top shell, key caps and knob caps (P5 board)

The top half of the case for the P5 board. It sits on the rim of the printed bottom shell (any `p5-shell` depth), and four
M3 screws go in from the top, through the board, into the bottom shell's bosses. The 16 pads and 6 face keys are caps
printed in place inside the lid, the screen sits in a cradle under a framed window with a printed rest under its free edge,
and the three knobs are separate caps that press onto the pot shafts.

**Status: nothing here has been printed yet.** The geometry is checked against the board files (no part on the board
touches the shell, every cap clears its sleeve by 0.4 mm, all STLs are watertight, the A1 projects slice with no supports),
but no fit has been tried on a real box. Print the fit coupon first.

![assembled](renders/assembled.jpg)

| File | What it is |
|---|---|
| `313box_p5_top_fit_coupon_A1_project.3mf` | Optional. One color. The middle of the lid (screen window and cradle, knob 2's hole, the top two left keys, the first row of pads) and the SHIFT corner with its flexure tab. About 1 h. |
| `313box_p5_top_shell_color_A1_project.3mf` | **The full top in one print:** shell with all 22 caps in place, black with gray outlines and lettering, plus the screen rest in black beside it (needs the AMS lite). About 2 h 28 min, 53.5 g black and 2.0 g gray, 5 filament swaps. |
| `313box_p5_top_shell_x2_color_A1_project.3mf` | **Batch plate: two full tops** side by side, same settings and spools. About 4 h 37 min (2 h 18 min a top), 105.8 g black and 2.4 g gray, 5 swaps. |
| `313box_p5_top_shell_x2_gray_color_A1_project.3mf` | **The same batch plate with the colors swapped, for when black runs low:** gray tops with black outlines and lettering. Same spools in the same slots (black in 2, gray in 3), so nothing is reloaded. About 4 h 37 min, 106.4 g gray and 2.0 g black. |
| `313box_p5_top_shell_gray_028_color_A1_project.3mf` | **Trial:** one gray top at 0.28 mm layers. About 2 h 3 min, 53.8 g gray and 0.8 g black. The 0.4 mm print-in-place gaps may fuse at this layer height, so the trial risks one top: check every cap moves before using 0.28 mm on a two-top plate. Not printed yet. |
| `313box_p5_knobs12_color_A1_project.3mf` | **Batch plate: 12 knobs** (four boxes), gray with black pointers. About 1 h 22 min, 20.2 g. |
| `313box_p5_knobs3_color_A1_project.3mf` | Just the 3 knobs: gray with black pointers, same 2 spools. About 42 min, 9 g. |
| `313box_p5_small_parts_color_A1_project.3mf` | 4 gray knob caps (3 and a spare) with black pointers, a shaft gauge and the screen rest. Same 2 spools. About 55 min. |
| `313box_p5_raised_caps_A1_project.3mf` | Raised key caps: 18 pad and 7 round (spares included) that stand 1.2 mm up from the face, black PETG, printed top down. They replace the print-in-place caps, but only in a top printed before the keeper (see below). About 1 h 18 min, 10.7 g. |
| `313box_p5_top_shell_A1_project.3mf` | The top shell in one color, for a printer without an AMS. The highlight is engraved 0.4 mm instead. About 3 h 55 min. |
| `313box_p5_knob_caps_A1_project.3mf` | The small parts in one color. About 50 min. |
| `313box_p5_knobs_x30_flashforge.stl` | 30 knobs in one color (the pointer is a groove), 115 x 95 mm, centred on a 150 x 150 mm bed for a FlashForge in FlashPrint. Upright, no supports, print at 100%. Not printed on a FlashForge yet. |
| `color/*.stl` | The color parts as separate STLs, in place relative to each other, for any multi-color slicer. |
| `*.stl` | The one-color parts for any slicer, already turned the way they print. |
| `renders/` | Pictures and cut-through drawings (`sections.png`) for review. |

## Colors: black and gray PETG

| AMS lite slot | Filament | Where |
|---|---|---|
| 2 | Bambu PETG Basic Black | Case, pads and side keys (matches the PETG bottom shell); the knob pointers |
| 3 | Bambu PETG Basic Gray | A ring in the groove round every pad and side key, the knob numbers, a bar over each shoulder button, the 313 mark; the knobs, gauge and screen rest |

Same slots as the PETG bottom shell's back-logo project, so the AMS lite needs no reloading. Every key is black with a gray
ring round it; the pad rings join into one grid.

The lid prints face down, so a color that only has to show on top needs only the first layers. The gray highlights are
the top 0.6 mm (3 layers) of their parts, and everything under them is black. That keeps the color
swaps to those 3 layers (5 swaps) instead of every layer. The knobs are gray with the pointer filled in black in their
last few layers. Both color projects use the same two spools, so print them back to back.

Each ring is the lid's side of the V groove round a cap (its 45° bevel) plus 0.7 mm of the lid top round it. The caps
stay their own color and keep their 0.4 mm gap. Between pads the lid is only 0.2 mm wide at the surface, so the rings
of neighbouring pads join into one line. The one-color shell has no rings, only the plain grooves.
The colors in the projects and renders are approximate. Change a slot's filament in Bambu Studio to use another spool.

## Print settings

Everything is **Bambu PETG Basic** on the **Textured PEI** plate, so it matches the PETG bottom shell. PLA and PETG
barely stick to each other, so don't mix them inside one print: the 0.6 mm colored tops and the thin rings would peel.
The one-color projects use the stock shell project's A1 setup (0.20 mm Standard, 2 walls, 20% infill) with the PETG
preset; the color projects use the 4-color replica project's A1 + AMS lite setup (prime tower) with the same infill
and shells and flush x1.3. All of them: **brim off** (a brim would weld the key caps to the lid) and a 30 mm/s first
layer.

- **Top shell and coupon: lid face down on the plate**, as the files are. Every overhang is 45° or a short bridge (the
  screw head seats, the label floors), so **no supports**. The top face takes the Textured PEI plate's grain.
- **Knobs: upright**, as the files are. No supports. The bore has a pointed roof, so nothing bridges. The screen rest
  prints lying on its side, so its slots are notches, not bridges.
- For PLA instead, rebuild with `--clear 0.3` and change the filaments in the projects.

After printing, push each cap down from the top and let it go. It should drop back freely. If one sticks, push it out
from underneath with a blunt pencil once; that breaks any whisker between cap and sleeve.

## The keys: why caps printed in place

Each cap slides in a 6 mm deep guide (the 2 mm lid plus a 4 mm sleeve under it), 0.4 mm clear on every side. Below the
sleeve, 45° tabs reach 0.5 mm past the hole, so a cap cannot fall out of the top, and a 6 x 6 mm square post, the size
of the switch, rests on the switch plunger. Each cap is outlined by a small V groove. A press moves the cap straight
down onto the switch.

**The keys stand 1.2 mm up from the face.** The caps print flush with the lid (the lid prints face down, so nothing can
stick out below it), but each post is 1.2 mm longer than the gap to the switch. When the top goes on the box, the
plungers lift every cap 1.2 mm, and it rests there. The tabs still have 0.4 mm to the sleeve at rest, as before. With
the top off the box, the caps drop back flush.

**The keeper** stops the caps falling out the bottom when the top is off the box. It is a 1 mm grid printed in place
0.8 mm under the caps' tabs as printed (2.0 mm on the box), held up by thin legs from the sleeves, with a 7 mm hole
round each cap's post. Each cap still moves on its own: the keeper touches none of them (0.4 mm clear) and only catches
a cap that drops 0.8 mm. Its underside is 5.4 mm above the board: 0.4 mm over the switch plungers, outside their 6 mm
bodies.
The pads share one grid; each face key has its own ring on four legs. With the top on the box the switches hold the
caps up and the keeper does nothing.

| Option | For | Against |
|---|---|---|
| **Caps printed in place (chosen)** | One print, nothing to lose or assemble, straight press anywhere on the cap, can't fall out, and the switches lift the caps 1.2 mm proud | 0.4 mm side play and 0.8 mm lift, so a cap can tick if the box is shaken upside down |
| Flexure flaps cut in the lid | No play at all | The 8 mm pad pitch leaves hinges only 6-7 mm long: a 0.5 mm press strains the plastic close to its limit, and the feel changes across the pad (stiff at the hinge) |
| Separate caps, dropped in from below | Caps can stand proud | 22 small parts per box, 440 for the event; an assembly step and parts to lose |
| Silicone-style mat | Best drum-pad feel | Needs TPU or a mould; neither is set up here |

## Raised caps: keys that stand up from the face

**Only for old tops.** Tops printed now raise their own caps (see above), so they don't need these. Raised caps go in
from underneath, and the keeper closes that way. They fit only a top printed before the keeper was added (commit
dfff542 or earlier), whose caps sit flush.

On those old tops, for keys that stand up 1.2 mm, print the raised caps and swap them in. They are the same caps (same 0.4 mm clearance, same
tabs, same 6 x 6 mm post on the switch), 1.2 mm taller, printed on their own top down so their tops get the plate's
grain like the lid.

To swap them, with the top shell off the box:
1. Push each printed-in cap down through its hole from the top. The tabs only stop a cap going up, so it drops out
   underneath.
2. Turn the shell over and drop a raised cap into each hole from underneath, top first, until its tabs stop against
   the guide.
3. Keep the shell upside down, lower the board onto it face down so every switch lands on its cap, and screw it
   together. Then turn the box over.

## Fit and tolerances

| Where | Value |
|---|---|
| Cap to sleeve, each side | 0.40 mm (`CLEAR`, for PETG; 0.3 for PLA) |
| Cap lift before the tabs catch | 0.8 mm (so a switch 0.8 mm taller than its 5.0 mm datasheet height still isn't held down) |
| Cap post to switch | 0 at rest: the 6 x 6 mm post sits on the 5.0 mm plunger top, 1.5 mm clear of the switch body |
| Screen rest | Top 0.2 mm above the screen PCB's nominal bottom (11.24 mm above the board), so it carries the bottom edge with a hair of preload. 3 x 2.5 mm slots clear the Pico socket's solder tails by 0.3 mm |
| Lid underside to OLED glass | 0.76 mm with the screen on its rest: a 0.6 mm relief over the whole module, so glass up to 15.0 mm above the board fits |
| OLED PCB to cradle wall, each side | 1.5 mm: the socket locates the module and the walls only guard it, so a module up to 38.4 x 36.5 mm fits |
| Window | 32.2 x 17.6 mm, 1.4 mm round the 29.42 x 14.70 mm pixels each way (still inside the glass), 1.0 mm bevel: pixels up to 1.4 mm off still show whole |
| Knob hole / knob hub | 10.5 mm / 8.6 mm |
| Knob bore | D shape, 6.1 mm round, 4.6 mm across the flat: PETG holes print about 0.1-0.15 mm small, so a light press |
| Screw | **4 x M3 x 20** thread-forming (or plain M3 into the 2.49 mm pilot), pan or socket head up to 6 mm: 3.4 mm clearance hole, 6.4 mm head seat 10.4 mm above the board, 8 mm into the bottom boss |
| Shell height | 16.4 mm above the board top, 2 mm lid. Whole box: 54.5 mm with the deep shell, 38.4 mm with the stock one |

## Assembly

1. Stand the screen rest on the board under the screen's bottom edge, slots down over the two rows of Pico solder tails.
   Plug the screen into its socket so its bottom edge sits on the rest. Pull any knobs off the pots: the caps go on the
   bare shafts.
2. Lay the top shell on. The screen goes into its cradle and the pot shafts come up through their holes.
3. Drive the 4 screws until they're snug. They cut their own thread in the bottom bosses, so stop there.
4. Turn each pot fully left. Push a knob on with its pointer toward the shaft's flat, until it clears the lid by about
   1 mm.

## What the design tolerates, and what's still a guess

These come from datasheets and the board files, not from a real box. The full top is meant to fit first time: the
screen window, cradle, glass relief and knob bore are sized to take the spread between screen modules and shafts (see
the tolerances above). The coupon is still there if you want an hour-long check first.

1. **Screen window.** The module size (35.4 x 33.5 mm), its pin row 1.8 mm under its top edge and the pixels' centre
   15.0 mm under the top edge are the common module's numbers. The 1.4 mm window margin and 1.5 mm cradle clearance
   cover clones that differ by up to that much. If the pixels are clipped, set `OLED_ACTIVE_FROM_TOP`,
   `OLED_PIN_TO_TOP` or `OLED_PCB` in `tools/p5_board.py`.
2. **Screen height.** Nominal glass top is 14.24 mm above the board on its rest (8.5 mm socket + 2.54 mm header + PCB +
   glass + 0.2 mm lift). The lid takes up to 15.0 mm. The rest's top is 11.24 mm: a screen sitting lower than about
   11.0 mm would be lifted off its socket by it, so leave the rest out (or sand it) if the screen PCB sits low.
3. **Caps.** 0.4 mm clear for PETG. If one sticks after printing, push it out from underneath once.
4. **Knobs.** The small-parts print has a gauge (1 to 4 notches: 5.9, 6.0, 6.1, 6.2 mm bores). The knob bore fits a
   shaft tip anywhere from 18 to 23.5 mm above the board; push the knob on until it clears the lid by about 1 mm.
5. **SHIFT and LIVE.** Each is an 8 mm wide flexure tab cut into the back wall over the right-angle switch: two slots
   free its sides and a 0.4 mm gap frees its bottom, and it bends from the top (10.5 mm long, 1.5 mm thick, about 1.2%
   strain per press, easy for PETG). A gray bar on the lid's back edge marks each one. The switch is the uxcell right-angle 6 x 6 x 5 mm
   tact switch (3 mm button); its size and place come from the P5 assembly model (`313box_p5_assembly.blend`): bracket
   7.4 mm wide and 7 mm tall, button centred 3.5 mm above the board with its tip 0.45 mm past the board's back edge.
   That is 0.15 mm into the wall, so each tab has a 5 x 4 mm pocket, 0.45 mm deep, over the button: 0.3 mm from the tip
   at rest. Check the tip on the soldered switch; if it differs, set `SHOULDER_TIP_Y` in `tools/make_top_shell.py` and
   the pocket follows (or turns into a rib if the tip stops short). The
   listing gives the back legs 6.5 mm apart and the board's holes are 7.0 mm apart, so check they go in.

## What is left out

- The hand-sensor window (`SENSE` on the board) and the mic are closed over: the event boxes have neither. Set
  `SENSE_WINDOW = True` to cut the window.
- The 313 mark sits between the screen and the pads: an upright 313 (13 mm tall) over a thin box that is too
  short for it, so the numerals break out of its top and bottom. Gray on the color shell, engraved 0.4 mm on the
  one-color shell. Geometry is in `../mark-spec.md`; size and place are `MARK_*` in `tools/make_top_shell.py`.
- No key names on the lid, and the knobs are numbered 1, 2, 3 from the left, the same as `box.knobs.one`, `.two` and
  `.three`. Code can give any knob or key a new job, so the lid doesn't name one.

## Rebuild

From `hardware/enclosure`:

```sh
python3 tools/make_top_shell.py                 # STLs; --clear 0.35 for looser caps
python3 tools/make_top_shell_projects.py --slice  # one-color A1 projects; needs p5-shell/313box_p5_shell_A1_project.3mf (or --template)
python3 tools/make_color_projects.py --slice      # color A1 + AMS projects; needs replica/313box_replica_4c_project.3mf too
python3 tools/render_top_shell.py               # renders/; needs Blender and a p5-shell STL (--bottom)
```

`tools/p5_board.py` has every board position (from the P5 Gerbers, the placement file and the front silkscreen) and every
part height (from datasheets), with where each came from. `tools/make_top_shell.py` has the shell's own sizes at the top.
Install the Python dependencies with `python3 -m pip install manifold3d trimesh numpy matplotlib networkx`.
Bambu Studio is needed for `--slice`. The lid generator uses the DIN font described in the [enclosure notes](../README.md#fonts-macos-only).

![exploded](renders/exploded.jpg)
![top](renders/top_view.jpg)
![underside](renders/underside.jpg)
![sections](renders/sections.png)
