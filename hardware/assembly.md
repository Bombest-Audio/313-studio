# 313 Box assembly notes (D-Hack 2026 batch)

Plan of record for building the boxes in this batch. Change it here first when the build changes.

## PCM5102A DAC module: unmute jumper (pad 3 to pad 5)

The DAC module (purple PCM5102A breakout in J2) keeps its output muted unless its XSMT pin is high. On this batch, every
module gets **a wire from side pad 3 (XSMT) to side pad 5 (A3V3)**. A3V3 is the module's own 3.3 V, so the wire holds
XSMT high and the DAC plays. Do not rely on the H3L solder bridge on the back of the module for this.

Side row of the module, from the jack end down (pads 1 to 5 are numbered on the silkscreen, 1 at the bottom):

| Pad | Name | On the 313 Box |
|---|---|---|
| L | Line out left | J3 L (headphone jack and amp) |
| G | Ground | J3 |
| R | Line out right | J3 R |
| G | Ground | J3 |
| 5 | A3V3 (3.3 V out) | **wire to pad 3** |
| 4 | FMT | leave low (I2S) |
| 3 | XSMT (soft mute) | **wire to pad 5** |
| 2 | DEMP | leave low (de-emphasis off) |
| 1 | FLT | leave low (normal filter) |

Bottom edge: VIN, GND, LCK to GP21, DIN to GP22, BCK to GP20, SCK to GND or open (no master clock).

Check after soldering: with the box on, pad 3 and pad 5 both read about 3.3 V to G. If the box runs but the DAC is
silent on both channels, this wire is the first thing to check (it came off once on box 1, 2026-11-25). One channel
missing points at L or R instead.

## SHIFT and LIVE: switches on top of the board

On standard units, mount the two right-angle shoulder switches (uxcell 6 x 6 x 5 mm, 3 mm button) on top.
The top shell's flexure tabs sit over them. Seat each switch flat with its button just past the board's
back edge (about 0.45 mm), and solder one bracket leg first so it can be squared before the rest. SHIFT is GP1 and
LIVE is GP0. Match the bottom shell to the actual switch placement. Use the
[under-board switch shell](enclosure/shoulders-under/README.md) only for the unit with switches underneath.
