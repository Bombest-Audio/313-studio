# Flashing the event boxes

The event firmware is CircuitPython 10.3.2 with two research patches and the box code (`lib/box`) built into it.
It plays sound in 23 ms blocks instead of 46 ms, so the beat is tighter. Do this for all 19 boxes.

One release is three things, all named after the repo commit it came from:

| File | What it is |
| --- | --- |
| `313box-<commit>-cp10.3.2.uf2` | The firmware. Copy it onto the board's boot drive. |
| `313box-<commit>-cp10.3.2.txt` | The manifest: the UF2's checksum, the commit, the patches, the drive files |
| `313box-<commit>-CIRCUITPY/` | The files that go on the CIRCUITPY drive |

Use the same release for every box. The flash tool writes the commit in its log.

## Before you start (once)

1. Make the release on a computer with the build tools, from the commit you want on the boxes:

   ```sh
   firmware/cpfork/release.sh -n main      # shows the steps, changes nothing
   firmware/cpfork/release.sh main
   ```

   It prints where the files went (`firmware/cpfork/releases/` by default).
2. Check the UF2 matches its manifest: `shasum -a 256 313box-*.uf2` gives the same number as the `sha256:` line.
3. Get the libraries the screen needs, once, while you have internet. Flash the first box by hand ("By hand" below,
   steps 1 to 4), and with its CIRCUITPY drive still open run:

   ```sh
   pip install circup
   circup install -r firmware/requirements.txt
   ```

   Copy that box's `lib` folder to your computer and delete `box` from the copy if it is there. That saved `lib`
   folder is what goes onto every box. No internet is needed after this. Keep every library, the sensor ones too:
   the flash tool asks for all of `firmware/requirements.txt`. The sensors are not fitted, and the box runs without.
4. Install what the tool needs: `pip install pyserial` and `brew install picotool`.

## Flash the boxes with the tool (Mac)

**The tool has not run on a real box yet** (written Nov 24). Try it on one box first. If it gets stuck, do that box by
hand with the steps further down: they end in the same place.

```sh
python3 firmware/tools/flash_box.py firmware/cpfork/releases path/to/saved/lib --dry-run   # writes nothing
python3 firmware/tools/flash_box.py firmware/cpfork/releases path/to/saved/lib
```

The first path is the release folder, or the `.uf2` if the folder holds more than one release. Run `--dry-run` first: it
checks the release, shows what is plugged in, and lists every step and file.

**Plug in one box at a time.** With two boxes plugged in the tool stops. Close 313 Studio in Chrome first, since only
one program can use the box's serial port. If the Mac asks whether Terminal may use files on a removable drive, say
yes.

Type the box number from its label. Then do what each line says:

| It asks for | You do |
| --- | --- |
| A box is running. May I restart it? | `y` if this is the box to flash. Everything the release has on that box is replaced, `my_box.py` and `project.json` too. |
| The boot drive | Unplug, hold BOOT on the board, plug in, let go when you see RP2350. |
| The box number again | Type the number on the label again. This burns the serial number into the chip **for good**. See below. |
| The hidden drive | Unplug, hold MUTE, plug in, let go when you see CIRCUITPY. Only boxes that already ran our files need this. |
| A replug | Unplug, count to three, plug in. Touch no key. (The boxes have no power switch.) |
| Your hands | Press each pad and key, hold the three-pad groups, turn each knob. About two minutes. |
| SHIFT and LIVE | Boxes with no such keys: press nothing and wait 15 seconds for each. |
| The screen, the headphones | Look and listen, then `y` or `n`. |

Every box ends in a large **PASS** or **FAIL** with what to do next. After a FAIL, fix what it names and type the same
number again. Starting over is always safe: files that are already right are left alone, and the firmware is copied
again. Press Enter at the box number to finish.

Each run adds a row to `box-log.csv` beside the release: box, commit, time, result, the step and reason of a FAIL, and
the board's own number. The newest row for a box is the one that counts. `--log` picks another file. Only PASS boxes
ship.

### The serial number

Each box gets a serial number that matches its label: box 7 is `313-007`. The tool writes it into the chip's one-time
memory, in boot mode, before the firmware. **It cannot be changed or erased, ever.** Check the label before you type the
number the second time. Just Enter stops, and burns nothing.

- A box that already has the right number is not asked and not burned again.
- A box that has another number stops, and says which number to use.
- A burn that was cut off is finished when you start the box over, with the same number. Before each burn the log gets a
  BURNING row, so keep that log: it is how the tool knows the number is used.
- A number that is in the log for another board is refused, also after a FAIL.
- If the tool says to put the box aside, do not try again: something else is in that memory.

The box shows its number for a second after the boot animation, and 313 Studio shows it on the Box page.
`--no-serial` leaves the serial number alone. Use it for a release from before serial numbers. A `box-log.csv` from before
serial numbers is refused: move it away, or give another file with `--log`.

**The burn has not run on a real board yet** (written Nov 25). Do one board first and check it before the rest.

What the tool checks:

- The UF2, and every drive file, against the manifest, before it looks for a box.
- That the drive is `RP2350` with `INFO_UF2.TXT`, or `CIRCUITPY` with a `boot_out.txt` from a Waveshare RP2350-Plus, and
  a FAT drive on USB. It writes to nothing else. The only thing it removes is `lib/box` on CIRCUITPY.
- That CIRCUITPY holds no links, and no code the release did not put there that would change what the box runs: a
  `code.txt` or `main.py`, a `box` folder at the top, any extra `.py` or `.mpy`, in `lib` too. The tool stops and names
  it, and offers to move it into `moved-off/` beside the log. Say yes, and it copies each one to this Mac, checks the
  copy, removes it from the drive and goes on. Say no, and the box stops.
- That the box came back on the firmware it just copied, by the version and build date.
- Every copied file by size and sha256, read back from the box after unmounting and mounting the drive.
- That the box starts the normal way with the drive hidden, runs the box code inside the firmware, uses 2048-byte sound
  blocks, and passes `box_check.py` and `box_check.py --hands`. The chip number must also match after remounting and
  after the replug. A mismatch or missing number stops the run.
- That the running box reads the serial number that was burned into it.

If boxes do have SHIFT and LIVE keys, add `--shoulder-keys`, so a missing one fails the box.

## By hand, one box

Use this for the first box (to get the libraries), and when the tool will not do.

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

The tool does 1 to 4. By hand, do 1 and 2 on every box, and 3 and 4 on the first box of each release and on any box that
seems wrong. Do 5 on the first box of each release either way.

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

- **Need the drive back** (to fix a file, or a team broke `code.py`): hold **MUTE** while you plug the box in. The
  CIRCUITPY drive shows up. Code on the box cannot write to it in this mode. Fix the file, eject, and restart without
  MUTE.
- **The screen stays dark or the box does not start:** open the CIRCUITPY drive with MUTE and check the drive files and
  the `lib` folder are there. Copy them again.
- **The box has no sound but the screen works:** watch the serial console while it starts. A line that says "audio
  out" or "runs silent" tells you why. Check the sound board's wires and headphone plug first.
- **Go back to stock CircuitPython:** open the boot drive (step 1), copy the stock `10.3.2` UF2 from
  `https://downloads.circuitpython.org/bin/waveshare_rp2350_plus/en_US/`, then copy `firmware/CIRCUITPY/lib/box` from
  the repo into `lib/box` on the drive. Stock firmware needs that folder. The box then plays in 46 ms blocks by itself.
- **"More than one board is plugged in", and only one is:** unplug it, wait 5 seconds, plug it in. If `/Volumes` in
  Finder (Go, Go to Folder) still shows CIRCUITPY or RP2350 with nothing plugged in, restart the Mac.
- **"This board is already box 4 in the log":** the label or the number typed is wrong. Use the number it names.
- **Flash the spares** with the same release, check them, and keep them with the mentors.

## Box list

The list is `box-log.csv`, written by the tool. A box flashed by hand has no row: add one in the same shape, with
`by hand` as the note.
