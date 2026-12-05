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
   Check the volume cap on batteries (VBUS_SENSE). Barebones first (only the Pico and the OLED plugged in): the engine
   must boot, log the missing parts and run every pad, key, knob and the screen. For sound without the DAC, set
   `AUDIO_OUT = "pwm"` in `pins.py` and jumper J2 DIN to J3 L for the headphone jack. With the DAC: the module must
   have its pad 3 (XSMT) wired to pad 5 (A3V3) or it stays muted (`hardware/assembly.md`).
4. **Pads**: all 16 report the right index (pad 1 bottom-left, left to right, then up a row: bottom row n=0..3, top row n=12..15); chords work (diodes); roll-off rule only
   within one thumb half.
5. **Keys**: SOUND PATTERN TEMPO STEP MUTE PLAY SHIFT LIVE map to the right names; MUTE at power-on shows the drive.
   Then each job (`lib/box/controls.py` header): SOUND/PATTERN + pad, TEMPO taps, STEP toggles, MUTE (screen row
   shows muted pads), PLAY, SHIFT + PLAY saves, SHIFT + STEP clears, SHIFT + PATTERN copies, SHIFT + MUTE un-mutes,
   LIVE records on the nearest step while playing.
6. **Knobs**: 0-1 range and direction (flip in `hw._read_knobs` if reversed); pickup behaviour. A resting knob must
   not send `knob` events (if it does, raise `KNOB_DEADBAND` in `mapping.py`); both ends reach 0 and 1. Check the
   three layers: normal (project mapping), TEMPO on (TONE = BPM, DECAY = swing), SHIFT held (TONE bends pitch,
   DECAY = level, FX = volume). The screen shows each new value for a second.
7. **Screen**: SH1106 or SSD1306? Set `OLED_DRIVER` in `pins.py`. Status line, big text, step row.
8. **Motion** (LSM6DSOX 0x6A): tilt signs (right and forward positive), shake threshold.
9. **Gesture** (APDS-9960 0x39): swipes under room light, proximity scale, how long `gesture()` blocks.
10. **Live link**: from 313 Studio in Chrome: hello, pad events, `set`, `play`, sensor stream at 20 Hz without
    audio glitches; then Save to box and Run (raw REPL) and a power cycle.
11. **Timing**: beat at 180 BPM with swing and two `@box.every(0.05)` hooks; no late steps or clicks.

12. **The controls, hands free**: `python3 firmware/tools/box_check.py` drives the real engine on the box with pads,
    keys and knobs put in after the switches (chain, roll, tap and hold, MIDI, effect send). All of it must pass.
    Then `python3 firmware/tools/box_check.py --hands` for steps 4 to 6: it asks for each pad, key and knob in
    turn and checks the box saw that one and nothing else, then two three-corner chords that would show a ghost
    pad. Two chords do not test every diode, and the roll-off rule is off while it runs, so try both of those in
    step 4 by hand.

Record what changed and anything still open in `docs/spec.md` (Status) when done.
