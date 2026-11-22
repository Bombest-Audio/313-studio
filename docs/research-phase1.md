# Phase 1: building the firmware ourselves

Part of the C engine research plan (`docs/research-c-engine.md`). Goal: build stock CircuitPython for the box from
source, flash it, and show the box behaves exactly as it does on the downloaded build. Nothing was changed in the
firmware. Done on the first box on 2026-11-21.

## Result

The home-built firmware runs the engine, passes all 24 box checks (`firmware/tools/box_check.py`), and measures the
same as the downloaded build. The box had the bigger mixer buffer from #25 for both runs.

| `bench_audio.py` | Stock, run 1 | Stock, run 2 | Home-built, run 1 | Home-built, run 2 |
|---|---|---|---|---|
| Audio chain, extra time on the Python core | 5.3% | 5.3% | 5.0% | 5.6% |
| One garbage collection | 13.6 ms | 13.7 ms | 13.6 ms | 13.6 ms |
| Step late, 95th percentile | 8 ms | 10 ms | 9 ms | 10 ms |
| Step late, worst | 13 ms | 13 ms | 12 ms | 15 ms |
| Loop passes over 30 ms (15 s of beat) | 14 | 9 | 11 | 8 |
| Screen send, worst | 18 ms | 17 ms | 17 ms | 17 ms |
| Engine garbage collection, worst | 14.3 ms | 14.4 ms | 14.5 ms | 14.4 ms |

Every difference is inside the spread between two runs of the same firmware.

## How to build it

On a Mac with the Arm toolchain (`brew install --cask gcc-arm-embedded`; 15.3.Rel1 was used):

```sh
git clone --branch 10.3.2 --depth 1 https://github.com/adafruit/circuitpython.git
cd circuitpython
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
export PATH="$PWD/.venv/bin:$PATH"
make -C ports/raspberrypi fetch-port-submodules
make -C mpy-cross -j8
make -C ports/raspberrypi BOARD=waveshare_rp2350_plus -j8
```

The result is `ports/raspberrypi/build-waveshare_rp2350_plus/firmware.uf2` (about 1.8 MB). A full build took
86 seconds on an M-series Mac.

## How to flash it

1. Stop the engine and open the REPL (Ctrl-C), then run:
   `import microcontroller; microcontroller.on_next_reset(microcontroller.RunMode.UF2); microcontroller.reset()`
2. A drive called `RP2350` appears. Copy `firmware.uf2` onto it. macOS may say "Device not configured": that is the
   board restarting as soon as the last block lands, and the copy is complete.
3. The box starts the new firmware. The files on the box are kept. `boot.py` hides the `CIRCUITPY` drive on a full
   restart (hold MUTE while powering on to see it).

To go back, do the same with the stock file from
`https://downloads.circuitpython.org/bin/waveshare_rp2350_plus/en_US/` (`...-en_US-10.3.2.uf2`).

## Things learned on the way

- **CircuitPython already uses the second core on this chip.** USB host (`common-hal/usb_host/Port.c`) and DVI video
  (`common-hal/picodvi/`) each launch a `core1_main`. The build then runs `tools/check_core1_flash_calls.py`, which
  walks every function reachable from `core1_main` and fails the build if any of it lives in flash, because
  core 1 stops whenever the flash is written. This is the pattern Phase 4 needs for an audio engine on core 1.
- **The board files are tiny.** `boards/waveshare_rp2350_plus/mpconfigboard.mk` is a few lines: USB IDs, chip
  variant and flash part. A board of our own (a "313 Box" build) would start as a copy.
- **The USB name comes from `boot.py`, not the firmware.** The board file says "RP2350-Plus"; `boot.py` renames it
  to "313 Box" at power-on, which is what `box_check.py` and the app look for.

## The bench

`firmware/tools/bench_audio.py` prints the table above for any box and firmware, and can save a run as JSON and
compare against it:

```sh
python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201 --json stock.json
python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201 --compare stock.json
```

It cannot hear. Whether the sound drops out is still a listening test.

## Next: Phase 2

Read the audio path in this source tree (DMA output, background callbacks, mixer, `synthio`), add a late-refill
counter so dropouts can be counted without listening, and explain why a 2048-byte mixer buffer dropped out when
1024 and 4096 bytes behaved as expected (#23).
