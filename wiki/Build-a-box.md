# Build a box

| Step | Where |
| --- | --- |
| 1. Order the board | [Board files and parts](https://github.com/Bombest-Audio/313-studio/blob/main/hardware/pcb/README.md). Two layers, 130.1 by 106.1 mm. The assembler fits the parts on the back and the pad switches |
| 2. Solder the parts that are left | Pico sockets, screen socket, shoulder switches, battery holders. The [board page](https://github.com/Bombest-Audio/313-studio/blob/main/hardware/pcb/README.md) lists them |
| 3. Add the DAC jumper wire | [Assembly notes](https://github.com/Bombest-Audio/313-studio/blob/main/hardware/assembly.md). Without this wire the box runs but makes no sound |
| 4. Flash the Pico | [Flash a box](Flash-a-box) |
| 5. Print the case | [Case files](https://github.com/Bombest-Audio/313-studio/blob/main/hardware/enclosure/README.md) |
| 6. Check it | `python3 firmware/tools/box_check.py`, then again with `--hands` |

Read the **Status** line on each case page before you print a batch. It says which parts have been test printed.

## The main parts

| Part | What is used |
| --- | --- |
| Brain | Raspberry Pi Pico 2 or Pico 2 W |
| Sound | PCM5102A DAC module, into a speaker amp (the connector matches the PAM8302A; the model is unconfirmed) and a headphone jack |
| Screen | 1.3 inch SH1106 OLED, 4-pin I2C |
| Pads and keys | 22 square 6 mm switches on top, 2 right-angle ones at the back edge |
| Knobs | Three Bourns PTV09A 10k pots |
| Add-ons | Three STEMMA QT sockets |

The KiCad source, the schematic PDF and the netlist are not in the repo yet.
