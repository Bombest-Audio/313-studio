# Build the box, one lesson at a time

Each folder here is one small `code.py` that runs on the real 313 Box. Each one adds one piece of the box,
and you can read it top to bottom in a few minutes. The full engine in `../CIRCUITPY/` is the answer key.

| Lesson | Adds |
|--------|------|
| `00_hello` | how the box starts, `print()` over USB, the main loop |
| `01_screen` | the I2C bus, text on the OLED, and a border test to tell SH1106 from SSD1306 |
| `02_splash` | the boot animation: frames made ahead of time, played by the clock, and a word dithered in |

[modules.md](modules.md) lists every module built into the box: what each one does and whether the 313 Box uses it.

Some lessons also have tools you run instead of `code.py` (copy one over `code.py`, or `import` it from the `>>>` prompt):

| Tool | Measures |
|------|----------|
| `00_hello/bench_clocks.py` | what each way of reading the clock costs, in time and memory |
| `00_hello/calibrate_temp.py` | the chip temperature offset for `settings.toml` |
| `01_screen/probe_screen.py` | where a screen update spends its time: Python, drawing, or the wire |
| `01_screen/probe_text.py` | a Label against the fixed-width text grid the engine uses |
| `01_screen/probe_display.py` | the engine's screen code, old against new |
| `../tools/make_splash.py` | not a box program: run it on your computer to redraw the boot animation into `splash.bin` |

## Run a lesson

1. Unplug the box. Hold **MUTE** and plug it back in. Keep holding until the **CIRCUITPY** drive shows up.
   (Normally `boot.py` hides that drive. Holding MUTE at power-on keeps it visible.)
2. Copy the lesson's `code.py` onto the drive, replacing the one there:

   ```sh
   cp -X firmware/lessons/00_hello/code.py /Volumes/CIRCUITPY/code.py
   ```

3. Open the serial terminal to see what it prints:

   ```sh
   screen /dev/cu.usbmodem* 115200
   ```

   To quit `screen`: press Ctrl-A, then K, then Y.

The box restarts the lesson by itself every time you save `code.py` on the drive.

## Go back to the full box

```sh
cp -X firmware/CIRCUITPY/code.py /Volumes/CIRCUITPY/code.py
```

Then unplug and plug back in without holding anything.

## How the box starts

1. **`boot.py`** runs once, before USB turns on. It names the box ("313 Box") and hides or shows the drive.
2. **`code.py`** runs next, top to bottom. If it ends, the box prints "Code done running" and waits.
3. The **REPL** is the `>>>` prompt you get when no code is running. Press Ctrl-C in the terminal to stop
   `code.py` and get there. Press Ctrl-D to start `code.py` again.
