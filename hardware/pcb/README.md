# 313 Box PCB (`313box_p5`)

The manufacturing files for the 20 event boxes. Each board takes a Raspberry Pi Pico 2 or Pico 2 W in its U1
sockets. Follow the [flashing runbook](../../docs/flashing.md) to load the event release.

## Board

- KiCad 9.0.9, 2 layers, 130.1 x 106.1 mm.
- JLC orders: PCB `W2026103005031963`, assembly `SMT026102860793`.
- The JLC parts list covers SMD parts on the back and the tact switches on the front. `JLC_README.txt` has the
  details and the rotation checks to do in JLC's preview.

## Files

| File | What it is |
| --- | --- |
| `313box_p5_gerbers.zip` | Gerbers and drill files, as sent to JLC |
| `313box_p5_jlc_bom_v5.csv` | Parts list for JLC assembly, with LCSC part numbers |
| `313box_p5_jlc_cpl_v5.csv` | Part positions for JLC assembly (mm, Gerber frame, KiCad rotation) |
| `JLC_README.txt` | Notes sent with the order: what JLC fits, what is hand-fit, rotation checks |
| `313box_p5_front_1to1.pdf` | Front of the board at 1:1. Print at 100% to check parts against it |
| `313box_p5_render_assembled.png` | Render, all parts fitted |
| `313box_p5_render_exploded.png` | Render, exploded |

Every file here is under 20 MB. Nothing was left out for size.

## U1: the Pico socket

- Two 1x20 through-hole female socket rows (U1A and U1B on the board), 2.54 mm pitch, rows 17.78 mm apart.
- U1A and U1B are not in the JLC BOM or placement file. Source and hand-fit both rows before fitting a Pico.
- On the bottom side. The Pico plugs in from the back.
- Pinout is the Raspberry Pi Pico 2 pinout. A Pico 2 or a Pico 2 W fits. A Pico, Pico H, Pico W or Pico WH (RP2040)
  also fits the socket but cannot run the firmware.

## Connectors and hand-fit modules

| Ref | Part | Side | Notes |
| --- | --- | --- | --- |
| J1 | 1x4 female socket | Top | OLED, 1.3 in, SH1106, 4-pin I2C module |
| J2 | 1x6 female socket | Bottom | PCM5102A DAC module. Every module needs the XSMT-to-A3V3 jumper wire (pad 3 to pad 5), see `hardware/assembly.md` |
| J3 | 1x3 pin header | Bottom | Line out |
| J4 | 1x5 female socket | Bottom | Speaker amp module. Pinout VIN, GND, SD, A-, A+, which matches the Adafruit PAM8302A. The model to fit is not confirmed |
| J5 | SJ1-3525N 3.5 mm jack | Bottom | Switched headphone jack |
| J6 | 1x5 female socket | Top | Mic module. Pinout 3V3, GND, not connected, clock (GP5), data (GP6), which matches the Adafruit 3492 with its SEL pin left open. Not fitted for the event |
| J7 | STEMMA QT (JST SH 4-pin) | Bottom | Add-ons |
| J8 | STEMMA QT (JST SH 4-pin) | Bottom | For an APDS-9960 sensor |
| J9 | STEMMA QT (JST SH 4-pin) | Bottom | For an LSM6DSOX sensor |
| SW1-SW16 | 6x6 mm THT tact switch, TS665CJ | Top | The 16 pads |
| SW17-SW22 | 6x6 mm THT tact switch, TS665CJ | Top | The other six keys, round caps |
| SW23, SW24 | PTS645VL31-2 right-angle switch | | Shoulder switches. Hand-fit, not stocked at JLC |
| SW25 | PTS810 | Bottom | Reset |
| SW26 | PCM12SMTR slide switch | Bottom | Power |
| RV1-RV3 | Bourns PTV09A 10k pot | Top | The three knobs |
| BT1, BT2 | Keystone 2460 AA holder | | Hand-fit, not stocked at JLC |

Sides come from the placement file. Parts not in it (SW23, SW24, BT1, BT2) have no side listed.

## Missing

These are not in the repo yet. Thomas will add them:

- the KiCad source (project, schematic and board files);
- the schematic as a PDF;
- the netlist;
- `pins_pocket.py`, the pin map checked against the netlist. `firmware/CIRCUITPY/lib/box/pins.py` is a copy of it.
