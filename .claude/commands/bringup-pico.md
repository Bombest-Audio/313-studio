---
description: Bring up the 313 engine on a Raspberry Pi Pico 2 W (stand-in for the P5 board), checking only what that board can show
---
Help me bring up the engine on a Raspberry Pi Pico 2 W. It has the same RP2350 chip as the Waveshare RP2350-Plus,
and `pins.py` uses names that exist on both, so the same firmware runs. I'll paste REPL output back to you.
Go one step at a time, wait for my result, fix the engine before moving on, and keep a checklist of what passed.

What this can prove: CircuitPython runs the engine, it fits in RAM, boots with parts missing, saves files over the
raw REPL, and talks live-link to 313 Studio in Chrome. What it cannot prove: pad matrix, knobs and keys wiring,
the OLED chip, tilt and gesture sensors, real audio quality. Those still need the P5 board. Say so in the summary.

1. **Flash**: install CircuitPython for `raspberry_pi_pico2_w`. At the REPL run
   `import board, synthio, audiodelays, audiofilters, ulab, audiobusio; print(board.board_id)`.
   Expect `raspberry_pi_pico2_w`. If a module is missing, say which and plan the fallback.
2. **Files**: copy `firmware/CIRCUITPY/` and install `firmware/requirements.txt` with circup.
   Before the first boot, wire GP7 to a ground pin with a jumper if you want the USB drive back later:
   `boot.py` hides the drive unless GP7 is low at power-on. Without a jumper, recovery is BOOTSEL.
3. **Boot with parts missing**: unplug nothing, wire nothing. Watch the serial console. The engine should start, log
   which parts are unavailable (screen, motion, gesture, echo, mic) and keep running. Any crash here is a bug to fix.
4. **Memory**: after boot, `import gc; gc.collect(); print(gc.mem_free())`. Note it. Then play 16 pad sounds
   through the live link and check it again.
5. **Live link from Chrome**: on a Chromebook (or desktop Chrome), open 313 Studio and Connect my box.
   Check: hello shows engine version, `set` and `play` commands answer, Save to box works, Run on box works,
   a deliberate typo in `my_box.py` shows the friendly error with a line number, power cycle keeps the files.
6. **Timing without audio**: start the beat at 180 BPM from the app with two `@box.every(0.05)` hooks and watch the
   `step` events. They should arrive evenly and the console should not fall behind.
7. **Optional, only if wired**: for sound without a DAC, set `AUDIO_OUT = "pwm"` in `pins.py` and put earbuds on
   GP22 and GND through a 1k resistor (rough bench sound, not the real voice). An I2S DAC (PCM5102 or MAX98357) on GP20 (BCK), GP21 (LRCK), GP22 (DIN) gives real
   audio: play `kick`, then turn on drive and lo-fi in the Effects panel and listen. A PDM mic (Adafruit 3492) on
   GP5 (CLK) and GP6 (DATA) lets you try Record on the box. An I2C OLED on GP2 (SDA) and GP3 (SCL) lets you try the
   screen text and the pixel logo; try `SH1106` and `SSD1306` in `OLED_DRIVER` to see which the module is.

Record what passed, what failed and what still needs the P5 board in `docs/spec.md` (Status) when done.
