# Flashing the event boxes

The event firmware is CircuitPython 10.3.2 with two research patches and the box code (`lib/box`) built into it.
It plays sound in 23 ms blocks instead of 46 ms, so the beat is tighter. Do this for 15 boxes plus 1 spare.

One release is three things, all named after the repo commit it came from:

| File | What it is |
| --- | --- |
| `313box-<commit>-cp10.3.2.uf2` | The firmware. Copy it onto the board's boot drive. |
| `313box-<commit>-cp10.3.2.txt` | The manifest: the UF2's checksum, the commit, the patches, the drive files |
| `313box-<commit>-CIRCUITPY/` | The files that go on the CIRCUITPY drive |

Use the same release for every box. Write the commit on the box list below.

## Before you start (once)

1. Make the release on a computer with the build tools, from the commit you want on the boxes:

   ```sh
   firmware/cpfork/release.sh -n main      # shows the steps, changes nothing
   firmware/cpfork/release.sh main
   ```

   It prints where the files went (`firmware/cpfork/releases/` by default).
2. Check the UF2 matches its manifest: `shasum -a 256 313box-*.uf2` gives the same number as the `sha256:` line.
3. Get the libraries the screen and sensors need, once, while you have internet. Flash the first box (steps 1 to 4
   below), and with its CIRCUITPY drive still open run:

   ```sh
   pip install circup
   circup install -r firmware/requirements.txt
   ```

   Copy that box's `lib` folder to your computer and delete `box` from the copy if it is there. That saved `lib`
   folder is what step 5 copies onto every box. No internet is needed after this.

## For each box

1. **Open the boot drive.** Pick one way:
   - **The box already runs CircuitPython and you have a terminal.** Connect to the box's serial port (for
     example `screen /dev/cu.usbmodem1201 115200`), press Ctrl-C, then type:
     `import microcontroller; microcontroller.on_next_reset(microcontroller.RunMode.UF2); microcontroller.reset()`
   - **Any box.** Hold the BOOT button on the RP2350-Plus board while you plug in the USB-C cable. Let go once
     the drive shows.
   - **A brand new board** with nothing on it opens the boot drive by itself.

   A drive called `RP2350` appears.
2. **Copy the firmware.** Drag `313box-<commit>-cp10.3.2.uf2` onto `RP2350`. The board restarts by itself when the
   copy ends. If the computer says the drive was not ejected properly, that is normal.
3. **Open the CIRCUITPY drive.** A new board shows it by itself. A box that already has our `boot.py` hides it:
   unplug, then hold **MUTE** while you plug it back in.
4. **Copy the drive files.** Copy everything inside `313box-<commit>-CIRCUITPY/` to the top of CIRCUITPY:
   `boot.py`, `code.py`, `my_box.py`, `project.json`, `repl.py`, `splash.bin`, and anything else in that folder
   (a `sounds` folder, if the release has one). Say yes to replacing files.
5. **Copy the libraries.** Copy your saved `lib` folder onto CIRCUITPY, so the drive has `lib/adafruit_...` files.
6. **Remove `lib/box` from the drive** if it is there. The firmware has its own copy and never reads this one, so
   leaving it only confuses the next person. Never put a folder called `box` at the top of the drive: that one would
   be used instead of the firmware's.
7. **Restart.** Eject CIRCUITPY, unplug, and plug in again without touching MUTE.

## Check it worked

Do 1 and 2 on every box. Do 3 to 5 on the first box of each release and on any box that seems wrong.

1. The screen plays the boot animation and then shows the pad grid, in about 3 to 4 seconds.
2. Press a few pads and hear the sound. Start the beat with PLAY. It should play clean, with no clicks.
3. In a terminal on the box's serial port, press Ctrl-C and type these lines one at a time:

   ```python
   import sys, os, box
   print(os.uname().version)     # starts with 10.3.2
   print(sys.path)               # includes '.frozen'
   print(box.__file__)           # box/__init__.py   (not /lib/box/__init__.py)
   from box.engine import Engine
   e = Engine()
   print(e.hw.mixer_bytes)       # 2048 means 23 ms blocks. 4096 means it is not using the event firmware.
   print(e.hw.out.dma_refill_recoveries)   # a number, usually 0
   ```

   Press Ctrl-D to restart the box.
4. On a Mac with the box plugged in, run `python3 firmware/tools/box_check.py` (needs `pip install pyserial`). Every
   check must pass. It restarts the box at the end.
5. Connect the box from 313 Studio on a Chromebook, change a sound, Save to box, unplug, plug in again, and check the
   change is still there.

## What this firmware changes for you

- **Edits to `lib/box` on the drive do nothing.** The box runs the copy inside the firmware. That includes
  `lib/box/pins.py` (`OLED_DRIVER`, `AUDIO_OUT`). To fix anything in `lib/box`, make a new release from a commit with
  the fix and flash every box again.
- `my_box.py`, `project.json`, `code.py`, `boot.py`, `splash.bin` and `sounds/` still live on the drive. 313 Studio
  saves them as usual.
- The app's Full control mode replaces `code.py` only. It does not change the firmware.

## If something goes wrong

- **Need the drive back** (to fix a file, or a team broke `code.py`): hold **MUTE** while you switch the box on. The
  CIRCUITPY drive shows up. Code on the box cannot write to it in this mode. Fix the file, eject, and restart without
  MUTE.
- **The screen stays dark or the box does not start:** open the CIRCUITPY drive with MUTE and check the files from step 4
  and the `lib` folder are there. Copy them again.
- **The box has no sound but the screen works:** watch the serial console while it starts. A line that says "audio
  out" or "runs silent" tells you why. Check the sound board's wires and headphone plug first.
- **Go back to stock CircuitPython:** open the boot drive (step 1), copy the stock `10.3.2` UF2 from
  `https://downloads.circuitpython.org/bin/waveshare_rp2350_plus/en_US/`, then copy `firmware/CIRCUITPY/lib/box` from
  the repo into `lib/box` on the drive. Stock firmware needs that folder. The box then plays in 46 ms blocks by itself.
- **Flash the spare** with the same release, check it, and keep it with the mentors.

## Box list

| Box | Commit | Flashed | Checks 1 and 2 | Checks 3 to 5 | Who |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |
| 6 | | | | | |
| 7 | | | | | |
| 8 | | | | | |
| 9 | | | | | |
| 10 | | | | | |
| 11 | | | | | |
| 12 | | | | | |
| 13 | | | | | |
| 14 | | | | | |
| 15 | | | | | |
| Spare | | | | | |
