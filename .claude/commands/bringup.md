---
description: Bring up the 313 engine on a real P5 board, one subsystem at a time
---
Help me bring up the engine on a P5 board. I have the box plugged in; I'll paste REPL output back to you.
Go one step at a time, wait for my result, and fix the engine code before moving on. Keep a checklist in your
replies showing what passed.

1. **CircuitPython**: `import board, synthio, audiodelays, audiofilters, ulab; print(board.board_id)`.
   Expect `waveshare_rp2350_plus`. If a module is missing, plan the fallback (echo off, plain arrays).
2. **Files**: hold MUTE at power-on, copy `firmware/CIRCUITPY/`, install `firmware/requirements.txt` with circup.
3. **Audio**: at the REPL, a minimal `synthio` beep through `hw.Hardware`; then `Engine.play_sound("kick")`.
   Check the volume cap on batteries (VBUS_SENSE).
4. **Pads**: all 16 report the right index (row-major from top-left); chords work (diodes); roll-off rule only
   within one thumb half.
5. **Keys**: SOUND PATTERN TEMPO STEP MUTE PLAY SHIFT LIVE map to the right names; MUTE at power-on shows the drive.
6. **Knobs**: 0-1 range and direction (flip in `hw._read_knobs` if reversed); pickup behaviour.
7. **Screen**: SH1106 or SSD1306? Set `OLED_DRIVER` in `pins.py`. Status line, big text, step row.
8. **Motion** (LSM6DSOX 0x6A): tilt signs (right and forward positive), shake threshold.
9. **Gesture** (APDS-9960 0x39): swipes under room light, proximity scale, how long `gesture()` blocks.
10. **Live link**: from 313 Studio in Chrome: hello, pad events, `set`, `play`, sensor stream at 20 Hz without
    audio glitches; then Save to box and Run (raw REPL) and a power cycle.
11. **Timing**: beat at 180 BPM with swing and two `@box.every(0.05)` hooks; no late steps or clicks.

Record what changed and anything still open in `docs/spec.md` (Status) when done.
