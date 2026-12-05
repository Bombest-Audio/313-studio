# Permanent serial numbers on the boxes

Status as of Nov 25, 2026: approved by Thomas. The fleet count and serial range for the event are in
[the flashing runbook](../../flashing.md#6-label-each-board).

## Intent

Each event box carries its own serial number, matching the number on its label.
It is written once, while the box is being flashed, and cannot be erased. The box can show it, on its screen and in
313 Studio.

Goals: permanent; readable on the box with no computer; no extra hand steps while flashing; safe to rerun.

Non-goals: changing the USB serial number or product name (`box_check.py` finds boxes by the name "313 Box"),
security or proof of origin, numbers above 999.

It fails if a board is bricked, if a chip gets a wrong number, or if a box with no serial will not play.

## Approaches

- **A. One-time memory (OTP), read only with `picotool`.** Permanent. The box cannot show it.
- **B. OTP, also read by the box.** Permanent, and the box shows it. Needs an engine change and a new release.
  **Thomas picked this one** on Nov 25.
- **C. CircuitPython `nvm`.** The box can show it, but erasing the flash removes it.

## What is stored

Five OTP rows with error correction, at the start of user page 48 (rows `0xc00` to `0xc04`). Pages 3 to 60 are for
users; the boot, key and lock rows are elsewhere and are never written.

| Rows | Bytes | What |
| --- | --- | --- |
| `0xc00`-`0xc03` | 8 | Format byte `1`, then 7 ASCII characters, for example `313-007` |
| `0xc04` | 2 | CRC-16 of those 8 bytes |

The page is not locked. A lock would need a write to a dangerous row, and error correction plus the CRC already show
tampering. Without a lock, someone with `picotool` could damage a serial, but not erase it.

## Flash tool (`flash_box.py`)

One new step, after the boot drive is found and before the firmware is copied. Only a board already in boot mode is
touched (`picotool` is never given its force-reboot flag).

1. Read the chip ID. It must match the board the log or the running box named, when either is known. Refuse if two
   boards are in boot mode.
2. Read the five rows.
   - The wanted serial: skip.
   - All blank: ask for the number a second time, then burn, then read back.
   - Some rows right and the rest blank (a burn was cut off): burn the blank ones, after the same question.
   - Anything else: FAIL, burn nothing, put the box aside.
3. Refuse to burn a number that a different board already has in the log.

The rows are constants, checked by a test. The log gets a `serial` column and a BURNING row, written before
the first burn, so a killed program or a pulled cable still claims the number. A chip with a claim can only be finished
with that number: serials share rows, so a half-burned one does not say which it is. Unlike a box number, a burned serial claims its number for good, not only after a PASS.
The last check asks the running box for its serial and compares. `--dry-run` shows the step and burns nothing.
`--no-serial` skips it.

## Box and app

- `lib/box/serialno.py` (pure): decode the raw rows to `"313-007"` or `None`. `hw.py` reads them and never raises. It
  reads the raw copy of the rows, which cannot fault on a damaged row, and the CRC decides.
- The live-link hello gets `"serial"`: a string or `null`. The app treats a missing field as `null`.
- At the end of the boot animation the screen shows the serial as its lowest-priority message. Team messages win.
  No serial: no message.
- The Box page in 313 Studio shows "Box 313-007" when connected.
- Docs change first: `box-ux.md`, `live-link.md`, `flashing.md`.

## Reading OTP from Python

CircuitPython 10.3.2's `memorymap.AddressRange` is meant to allow a list of ranges, and OTP is not on it. Its check does
not test the lower bound, so an OTP address is accepted. Measured on box 1 on Nov 25 (a read only): the raw chip ID rows
match `microcontroller.cpu.uid` and the error correction in `box_serial.py`, the five serial rows are blank, and the engine
started again. No firmware patch is needed. A newer CircuitPython may close this: check it again after any upgrade.

Also measured on box 1: in boot mode the USB serial number is the chip ID, so `picotool --ser` picks that chip, and
`picotool otp dump -r` read all 16384 bytes. Page 48 is blank and unlocked. Still not tested on a board: a burn, and a
box showing a burned serial.

## Order and dates

1. Test the read on box 1. Done, Nov 25.
2. Build with tests. A separate draft PR, stacked on PR 58.
3. Burn one board Thomas names, after showing the exact commands. Check it, reflash it, check it again.
4. New release, then the other boxes (Nov 27 to 30; freeze Dec 3).

If the box side is late, the tool can still burn serials. The display then needs a reflash, not another burn.
