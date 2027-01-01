# Flash a box

Full steps, with every fallback: [the flashing runbook](https://github.com/Bombest-Audio/313-studio/blob/main/docs/flashing.md). This is the short version.

## Which board

Look at the chip in the middle of the Pico. It must say **RP2350**. That is a Raspberry Pi Pico 2 or a Pico 2 W. A board
that says RP2040 (Pico, Pico H, Pico W, Pico WH) fits the socket but can't run this firmware.

## From Chrome

Flashing wipes the project and code on the board. Export anything you want to keep first.

1. Open the [flash page](https://bom.best/313-studio/flash.html) in Chrome.
2. Pick **Pico 2** or **Pico 2 W**. A Pico 2 W has a small silver can on it.
3. Hold the white **BOOTSEL** button, plug the cable in, and let go.
4. Press **Flash this board**, pick **RP2350 Boot**, then **Connect**.
5. Wait for **Flash verified**.
6. Press **Check the box** to see the engine version.

If Chrome can't connect, use **Other ways** on the same page, or the Mac and by-hand steps in the runbook.

## Working on the engine

To run the engine from this repo on a bench box, with stock CircuitPython, follow
[the firmware README](https://github.com/Bombest-Audio/313-studio/blob/main/firmware/README.md). Hold **MUTE** while you plug the box in to see its drive.
