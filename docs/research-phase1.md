# Phase 1: building the firmware ourselves

Part of the [C engine research plan](https://github.com/Bombest-Audio/313-studio/pull/24). I built stock
CircuitPython from source and compared it with the downloaded build on the first box on 2026-11-21. Both
builds used CircuitPython 10.3.2.

## Result

The home-built firmware ran the engine and passed all 24 box checks (`firmware/tools/box_check.py`). I ran
the original bench twice per build on the same box, using the larger mixer buffer from #25 in all four runs.

| `bench_audio.py` | Stock, run 1 | Stock, run 2 | Home-built, run 1 | Home-built, run 2 |
|---|---|---|---|---|
| Audio overhead for the original test notes | 5.3% | 5.3% | 5.0% | 5.6% |
| One garbage collection | 13.6 ms | 13.7 ms | 13.6 ms | 13.6 ms |
| Step lateness, original 95th percentile | 8 ms | 10 ms | 9 ms | 10 ms |
| Step lateness, original worst | 13 ms | 13 ms | 12 ms | 15 ms |
| Loop passes over 30 ms (15 s of beat) | 14 | 9 | 11 | 8 |
| Screen refresh, worst | 18 ms | 17 ms | 17 ms | 17 ms |
| Engine garbage collection, worst | 14.3 ms | 14.4 ms | 14.5 ms | 14.4 ms |

The results were close across the four runs. The highest step lateness was 13 ms on the downloaded build and
15 ms on the home-built one. Two runs per build give an initial comparison. The table records the original
bench measurements, taken before the measurement changes below.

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
   board may have restarted during the copy. Reconnect and check `import os; print(os.uname().version)` at the REPL for the new
   build, then run `firmware/tools/box_check.py` to check the engine.
3. The UF2 update keeps the files on the box. `boot.py` hides the `CIRCUITPY` drive on a full restart. Hold MUTE
   while powering on to see it.

To go back, do the same with the stock file from
`https://downloads.circuitpython.org/bin/waveshare_rp2350_plus/en_US/` (`...-en_US-10.3.2.uf2`).

## Things learned on the way

- **The Raspberry Pi port has examples of running work on core 1.** USB host starts a RAM-resident
  `core1_main` when enabled at runtime. On RP2040, PicoDVI also runs part of its work there. RP2350 DVI uses
  the HSTX peripheral. The build's `tools/check_core1_flash_calls.py` checks calls it can resolve from the
  configured core 1 entry points and flags reachable flash code outside its allowlist. That gives Phase 4 an
  example to build on. [USB host](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/usb_host/Port.c),
  [RP2350 DVI](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/picodvi/Framebuffer_RP2350.c),
  [core 1 checker](https://github.com/adafruit/circuitpython/blob/10.3.2/tools/check_core1_flash_calls.py).
- **The board files are tiny.** `boards/waveshare_rp2350_plus/mpconfigboard.mk` is a few lines: USB IDs, chip
  variant and flash part. A board of our own (a "313 Box" build) would start as a copy.
- **The USB name comes from `boot.py`, not the firmware.** The board file says "RP2350-Plus"; `boot.py` renames it
  to "313 Box" at power-on, which is what `box_check.py` and the app look for.

## The bench

`firmware/tools/bench_audio.py` uses the starter project from this checkout in memory and skips team hooks.
Use a dedicated bench box with current 313 engine files, working audio output and effects, and a working screen.
The run restarts the box and discards any unsaved edits. It can save a run as JSON and compare it with a
baseline recorded using the same measurement method and starter project.

```sh
python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201 --json stock.json
python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201 --compare stock.json
```

The audio overhead compares a fixed Python workload with the output stopped and with fixed notes playing
through the main synth and effect send. Step lateness is measured at dispatch. Screen timing includes the
whole refresh call, including any transfer it performs. Take a fresh JSON baseline with this version before
using `--compare`. Whether the sound drops out is still a listening test.

## Next: Phase 2

Read the audio path in this source tree (DMA output, background callbacks, mixer, `synthio`), add a late-refill
counter so dropouts can be counted without listening, and explain why a 2048-byte mixer buffer dropped out when
1024 and 4096 bytes behaved as expected (#23).
