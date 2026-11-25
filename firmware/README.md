# Box firmware: the 313 engine

Everything in `CIRCUITPY/` is copied onto the box. Teams never touch `boot.py`, `code.py` or `lib/box/`; 313 Studio
writes `project.json` (simple mode) and `my_box.py` (advanced mode).

| File | What it is |
| --- | --- |
| `CIRCUITPY/boot.py` | Hides the USB drive and makes the filesystem writable by code, unless **MUTE** is held at power-on |
| `CIRCUITPY/code.py` | `import box; box.run()` |
| `CIRCUITPY/project.json` | The starter project: 16 drum sounds (from `pocket_audio.py`), one pattern, default mappings |
| `CIRCUITPY/my_box.py` | Starter hooks file |
| `CIRCUITPY/lib/box/` | The engine (see below) |
| `requirements.txt` | Adafruit libraries the engine needs (`circup install -r firmware/requirements.txt`) |
| `tests/` | CPython tests for the hardware-free modules |

## Engine modules

| Module | Hardware? | Job |
| --- | --- | --- |
| `__init__.py` | no | The `box` API: hooks, `box.beat`, `box.sounds`, ... and `run()` |
| `api.py` | no | Objects `my_box.py` talks to; forward to the engine once bound |
| `hooks.py` | no | Hook registry, `safe_call` (crash -> report + pause that hook), timers, traceback line parsing |
| `project.py` | no | Load / default / validate `project.json`; `set_path` for live edits |
| `sequencer.py` | no | 16-step patterns, tempo, swing, chain; `tick(now)` returns steps to play |
| `controls.py` | no | What SOUND / PATTERN / TEMPO / STEP / MUTE / PLAY / SHIFT / LIVE do (state machine) |
| `mapping.py` | no | Knob / tilt / distance -> settings; gesture action names |
| `link.py` | partly | Tagged JSON lines over USB serial (`docs/live-link.md`) |
| `sound.py` | yes | Recipe -> `synthio.Note`s (drop LFO, envelope, filter, layer) |
| `hw.py` | yes | I2S audio + echo, pad matrix, keys, knobs, motion + gesture sensors, add-on scan, MIDI |
| `display.py` | yes | OLED status line, big text, step row |
| `engine.py` | yes | Main loop tying it together |
| `pins.py` | yes | Copy of `313-box-breadboard/firmware/pins_pocket.py` plus `OLED_DRIVER` |

The hardware modules are **untested on the P5 board**. Bring-up order: audio (`play_sound` from the REPL) ->
pads -> keys -> knobs -> screen -> motion -> gesture -> live link with the app.

## Flash a box

Event boxes get the event firmware release instead: follow [docs/flashing.md](../docs/flashing.md). The steps below
put stock CircuitPython on a bench box.

1. Hold BOOTSEL on the Waveshare RP2350-Plus, plug in USB-C, copy the CircuitPython UF2 for
   `waveshare_rp2350_plus` (10.x) onto the RPI-RP2 drive.
2. **Hold MUTE** while the box reboots so the CIRCUITPY drive shows (boot.py isn't there yet the first time anyway).
3. Copy everything in `CIRCUITPY/` to the drive and install the libraries:
   `circup install -r firmware/requirements.txt` (or copy them from the matching Adafruit bundle into `CIRCUITPY/lib/`).
4. Power-cycle without MUTE. The screen shows 313, then the pad grid; the drive is hidden and 313 Studio can connect.

Check on the first flash: `import audiodelays, audiofilters, synthio, ulab` at the REPL, and whether the OLED is an
SH1106 or SSD1306 (set `OLED_DRIVER` in `lib/box/pins.py`).

## Test

```sh
python3 -m unittest discover -s firmware/tests -v
```
