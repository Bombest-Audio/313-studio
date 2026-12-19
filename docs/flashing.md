# Flashing the event boards

This is the runbook for putting the event firmware on the boards for the 313 Boxes. Read it once, top to bottom,
before you flash the first board.

The event has **20 boxes** on the green PCB. Box `313-001` is already assembled. The other **19** still need a
Raspberry Pi Pico 2 or Pico 2 W. It plugs into two long sockets on the back of the PCB. Fit those sockets
separately from the JLC assembly. You can flash the Pico boards before installing them. Thomas will update
the assembled `313-001` using the [finished-box steps](#for-thomas-release-and-serial-numbers).

## 1. What you need

- **A computer with Chrome** for the flash page (section 4). Use the Mac tool in section 5 or the by-hand steps
  in section 6 if Chrome cannot connect.
- **A USB-A to micro-USB cable that carries data**, for the Pico 2 and Pico 2 W. Many micro-USB cables only charge.
  Those never show a drive. Test your cable on the first board and keep the one that works.
- **Male pin headers, a soldering iron and solder**, only for a board that came without headers. Solder two
  1x20 rows, short pins on the board side, long pins pointing down (the side with no chips). The board goes into
  sockets on the PCB, so the headers must be straight. Push them into a spare socket or a breadboard while you solder.
  You can flash a board before or after you solder it.
- **The flash page address**, `https://bom.best/313-studio/flash.html`, for section 4. If the site has no images, bring the combined `-full.uf2` files from Thomas.
- For sections 5 and 6 only: **the release folder** from Thomas, with the firmware files (section 2) and a folder of
  drive files, and **the saved `lib` folder**: the libraries the screen needs.
- **Stickers and a pen**, to label each board (section 7).
- **The fleet tracker link** (section 8).

## 2. Which board takes which file

The boards bought so far are 7 Pico 2 and 7 Pico 2 W, all with headers. The store sells unheadered Pico 2 W
at 1 per household, so expect at most a few of those.

Look at the big chip in the middle of the board. It must say **RP2350**.

| Board | What it says on the board | Firmware file |
| --- | --- | --- |
| Raspberry Pi Pico 2 | `Pico 2`, chip `RP2350` | `313box-<sha12>-cp10.3.2-waveshare_rp2350_plus.uf2` |
| Raspberry Pi Pico 2 W | `Pico 2 W`, chip `RP2350`, plus a silver metal can (the radio) | `313box-<sha12>-cp10.3.2-raspberry_pi_pico2_w.uf2` |

`<sha12>` is the 12-character code of the release. Every file in one release has the same code. Use one release
for every board.

**Never use a Pico, Pico H, Pico W or Pico WH.** Their chip says `RP2040`. They cannot run this firmware. If one got
mixed in, set it aside and tell Thomas.

The Pico 2 takes the RP2350-Plus file on purpose. The two boards have the same chip and the same pins for the box.

## 3. Before using the Mac tool or flashing by hand

1. Copy the release folder and the saved `lib` folder onto your computer. Put them somewhere easy, like your Desktop.
2. Make sure the release folder has both firmware files from section 2 and one drive files folder.
3. Mac only, for the tool: open Terminal and run `python3 -m pip install pyserial`. You also need a copy of the 313 Studio repo.
   Only the Mac that burns serial numbers needs `brew install picotool`.

## 4. Flash page in Chrome

The flash page puts the firmware, the drive files and the libraries on a board in one go, then checks what it wrote.
Open `https://bom.best/313-studio/flash.html` in Chrome. One board at a time.

1. **Pick the board:** `Pico 2` or `Pico 2 W`. A Pico 2 W has a small silver metal can on it (the radio). The board
   in flash mode looks the same either way, so the page cannot tell them apart: you have to.
2. **Put the board in flash mode.** Hold the white **BOOTSEL** button, plug the cable in, let go. A box that already
   runs the event firmware needs no button: press **Restart a running box into flash mode**, pick `313 Box` in
   Chrome's list, wait 3 seconds.
3. **Press Flash this board.** Chrome shows a list: pick **RP2350 Boot**, then **Connect**. The page checks the file,
   then shows progress as it erases, writes and reads back the firmware and drive image sectors. Wait for **Flash verified**.
4. Optional: press **Check the box** and pick `313 Box`. The page shows the board, the engine version and the
   CircuitPython version the board now runs. A bare board needs about 10 seconds to start first.
5. Label the board (section 7) and log it (section 8). Write `web` in the Flashed column.

Flashing replaces the firmware and files on CIRCUITPY, including the project and code. Back up those files first
if the box has been used. The image preserves the NVM sector and the serial in the chip’s one-time memory.

**How each computer behaves**

- **Mac and Chromebook:** The `RP2350` drive may disappear while Chrome uses the USB flash interface.
- **Windows:** If Chrome cannot claim the USB interface, try **Other ways** → **Copy to the RP2350 drive**.
  If Chrome blocks access to the drive, download the combined file and copy it with File Explorer. Both copy
  methods require a separate **Check the box** step.
- **Linux:** Chrome needs permission for the board first. Once per computer:

  ```sh
  echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="2e8a", ATTRS{idProduct}=="000f", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/60-rp2350.rules
  sudo udevadm control --reload-rules
  ```

  Then unplug and plug the board in again. Or use **Copy to the RP2350 drive**.
- **No Wi-Fi at the table:** keep the flash page open, or open it through an already installed Studio cache.
  Choose the release’s `-full.uf2` under **Other ways**. The page knows the release's checksums, so it refuses any
  other file, even offline. You can also copy the combined file with your file manager.

## 5. Mac: one command per board

The tool checks the files, copies the firmware and the drive files, and checks the copies. Plug in **one board at a
time**. Run it from the top folder of the repo:

```sh
python3 firmware/tools/flash_box.py <release-dir> <saved-lib> --board pico2 --bare --no-serial
```

- `<release-dir>` is the release folder. `<saved-lib>` is the saved `lib` folder.
- Choose `--board pico2` for a Pico 2 or `--board pico2w` for a Pico 2 W. The tool picks the corresponding
  release file from section 2. BOOTSEL identifies the chip family only. Read the model printed on the board before choosing.
- `--bare` is for a board that is not in a PCB yet. It skips the button, knob, screen and sound checks, and it does
  **not** burn a serial number when you include `--no-serial`. Keep that flag on every bare-board run.
- Add `--dry-run` the first time. It shows every step and writes nothing.

Steps:

1. Run the command with the right `--board`.
2. When the tool asks for the boot drive: unplug the board. Hold the white **BOOTSEL** button. Plug the cable in. Let
   go when the tool says it sees `RP2350`.
3. Wait for **FLASHED-UNCHECKED**. That means the file and version checks passed. For a failure, follow the next step the tool gives you.
4. Label the board (section 7) and log it (section 8). Keep the tool’s CSV beside the release for the fitted-box check.

Later, once a board sits in its PCB, check the whole box with:

```sh
python3 firmware/tools/flash_box.py <release-dir> <saved-lib> --board pico2 --check-only
```

`--check-only` copies nothing. Use the same release, box number, and CSV from the bare flash. It runs the button, knob, screen and sound checks. If a check fails, fix the problem and run the check again.

## 6. Any computer: by hand

Use this when the flash page cannot be used. One board at a time.

With a release that has `-full.uf2` files (Thomas makes them with `firmware/cpfork/full_uf2.py`), steps 1 to 3 are all there is: that one file
holds the drive files and the libraries too. Drag the `-full.uf2` file for the board onto `RP2350`, wait for the board
to restart, then go to step 8.

1. **Hold BOOTSEL and plug in.** Hold the white BOOTSEL button on the board. Plug the cable into the computer. Let go
   when a drive called `RP2350` shows up.
2. **Copy the firmware.** Drag the right `.uf2` file from section 2 onto `RP2350`. The drive closes by itself when
   the copy ends. If the computer says the drive was not ejected properly, that is normal.
3. **Wait for CIRCUITPY.** After about 10 seconds a new drive called `CIRCUITPY` shows up.
4. **Copy the drive files.** Open the drive files folder in the release. Copy **everything inside it** to the top of
   `CIRCUITPY` (not the folder itself). That is `boot.py`, `code.py`, `my_box.py`, `project.json`, `repl.py`,
   `splash.bin` and anything else in there. Say yes to replacing files.
5. **Copy the libraries.** Copy the saved `lib` folder onto `CIRCUITPY`. The drive now has a `lib` folder with
   `adafruit_...` files inside.
6. **Check for `lib/box`.** If `CIRCUITPY` has a folder `lib/box`, delete it. The firmware has its own copy.
7. **Eject and unplug.** Eject `CIRCUITPY` first (Mac: drag to the bin. Windows: Safely Remove). Then unplug.
8. **Replug once.** Plug the board in again and touch nothing. The `CIRCUITPY` drive should **not** show up this
   time. That is right: `boot.py` hides it.
9. Label the board (section 7) and log it (section 8).

For a board flashed by hand, use `firmware/tools/box_check.py` and the Studio checks in the final section once the PCB is fitted. Record the result in the tracker. Thomas burns serial numbers later on his Mac.

## 7. Label each board

Put a small sticker on the back of each board (the side with no chips), clear of the pins. Write two things:

- the board type: `P2` for Pico 2, `P2W` for Pico 2 W;
- the box serial it will become: `313-002` up to `313-020`. `313-001` is already taken by the first assembled box.

Example: `P2W 313-007`. Give each board the next free number, and never use a number twice. The number on the
sticker must match the row in the tracker. It is also the number Thomas burns into the chip later, and that
burn cannot be undone.

Once burned, the serial lives in the Pico's chip, not in the PCB. So the Pico burned as `313-007` goes into the PCB
that carries the `313-007` sticker. Before you plug a Pico into a PCB, check the two numbers match.

## 8. Log each board

Fill in one row per board in the fleet tracker.

**Fleet tracker:** the "313 Box Fleet" sheet, https://claude.ai/artifact/E2rGXgF1HeKT61qniccbC4

It has one row per box, `313-001` to `313-020`. Find the row that matches the sticker and fill in:

- **MCU:** `Pico 2` or `Pico 2 W`.
- **Flashed:** the date and `web`, `tool` or `by hand`. Add `FAIL` and what went wrong if it failed.
- **Release:** the release code (`<sha12>`).
- **Box check:** `Flashed, unchecked` for a bare board. The full box check happens later, in the PCB.
- **Where:** where the board is now.
- **Notes:** anything odd.

Leave the other columns (Stage, PCB soldered, Serial burned, Packed) to Thomas.

## 9. Troubleshooting

- **No drive shows up when you plug in with BOOTSEL held.** The cable is almost always the cause: it charges but has
  no data wires. Try another cable. Then try another USB port, without a hub.
- **The `CIRCUITPY` drive vanished after flashing.** That is normal after a replug. `boot.py` hides the drive unless
  pin GP7 is connected to ground at power-on. On a finished box GP7 is the MUTE key: hold MUTE while you plug in.
  On a bare Pico 2 or Pico 2 W, touch a jumper wire from pin 10 (GP7) to pin 8 (GND) while you plug in. To start
  over instead, hold BOOTSEL, plug in, and copy the firmware again (section 6, step 1).
- **`CIRCUITPY` never showed up after the firmware copy.** Wait 30 seconds. Then unplug and plug in without BOOTSEL.
  If it still does not show, flash the firmware again. If that fails twice, check the chip says `RP2350` and that you
  used the right file from section 2.
- **The drive shows but is called `RPI-RP2`, not `RP2350`.** That is an RP2040 board (Pico, Pico H, Pico W or Pico
  WH). It will not run this firmware. Set it aside.
- **The copy to `CIRCUITPY` says the disk is full.** Delete what is on `CIRCUITPY` except the `lib` folder and copy
  the drive files again. If it is still full, tell Thomas.
- **The Mac tool says more than one board is plugged in, and only one is.** Unplug it, wait 5 seconds, plug it in
  again. If the problem stays, restart the Mac.
- **A previously flashed bare board starts with its drive hidden.** Set it aside for the fix-it desk. CircuitPython
  safe mode lets a helper open and back up the drive before changing files. Copying the same UF2 again leaves
  `boot.py` on the board. [CircuitPython safe mode](https://learn.adafruit.com/welcome-to-circuitpython/troubleshooting)
- **Anything else:** stop, write it in the tracker note, set the board aside and tell Thomas. Do not guess with a
  board that might get a serial burn later.

## For Thomas: release and serial numbers

These steps stay on Thomas's Mac. The runbook above does not need them.

- **Make the release** from the freeze commit, on a computer with the build tools:
  `firmware/cpfork/release.sh -n main` (shows the steps), then `firmware/cpfork/release.sh main`. Check each UF2
  with `shasum -a 256` against the `sha256:` line in its manifest.
- **Make the one-file images for the flash page:**
  `python3 firmware/cpfork/full_uf2.py <release-dir> <saved-lib> firmware/flash-images`. It writes a
  `-full.uf2` and a `.json` for each board and `index.json`. Delete the old release's files from that folder and
  commit the new ones: a push to `main` then deploys the page with them. The page carries `index.json` as its
  trusted release. The app build (`app/scripts/flashImages.ts`) stops if the index or either board image is missing,
  or if an image does not match its checksum. To prove a new image mounts, see `firmware/cpfork/README.md`.
- **Save the libraries** once, with internet: flash one board by hand (section 6, steps 1 to 4), then run
  `pip install circup` and `circup install -r firmware/requirements.txt` with its `CIRCUITPY` drive open. Copy that
  `lib` folder off and delete `box` from the copy. Keep every library, the sensor ones too.
- **Update `313-001` and burn serial numbers** on the finished boxes before assigning them to students. Use the
  full Mac tool with the matching `--board` option and enter `1` when it asks for the number of the assembled box.
  The full run replaces project and code files. Back those up first on `313-001` and any other box that has been used. The tool writes the serial
  (`313-007` for box 7) into the chip's one-time memory. **It can never be changed or erased.** It checks the number
  against `box-log.csv` and refuses a number already used by another board. Keep that log. A box that already has
  the right number is not burned again.
- **Edits to `lib/box` on the drive do nothing.** The box runs the copy inside the firmware. To fix `lib/box`, make
  a new release and flash every box again.
- **Back to stock CircuitPython:** flash the stock 10.3.2 UF2 for the board from `downloads.circuitpython.org`, then
  copy `firmware/CIRCUITPY/lib/box` from the repo to `lib/box` on the drive. Stock firmware plays in 46 ms blocks.
- **Check a finished box** on a Mac with `python3 firmware/tools/box_check.py` (needs `pyserial`), then connect it
  from 313 Studio on a Chromebook, change a sound, Save to box, replug, and check the change stayed.
