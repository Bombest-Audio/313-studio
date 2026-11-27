# The box API (for my_box.py)

This page is shown in 313 Studio and put in every prompt the app copies for a team's AI chat, so keep it short and exact.
The engine already plays the pads, the beat and the knobs. `my_box.py` adds behaviour with hooks.

```python
import box

@box.on_pad                  # runs when a pad is hit
def hit(n):                  # n = 0-15, from the bottom-left pad, left to right, then up a row
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()

@box.every(0.05)             # runs 20 times a second
def bend():
    box.sounds["kick"].pitch = 49 + box.knobs.one * 40
```

## Hooks (decorators)

| Hook | Your function gets | Runs when |
| --- | --- | --- |
| `@box.on_pad` | `n` (0-15) | a pad is played: at home, or with LIVE held (not while a mode key like STEP is using the pad) |
| `@box.on_release` | `n` | a pad that fired `on_pad` is let go |
| `@box.on_key` | `name`: "SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE" | a key is pressed |
| `@box.on_swipe("up")` | nothing | a hand swipes over the window: "up", "down", "left", "right". Only on a box with a hand sensor |
| `@box.on_shake` / `@box.on_tap` | nothing | the box is shaken / tapped. Only on a box with a motion sensor |
| `@box.every(seconds)` | nothing | repeatedly (fastest 0.02 s) |
| `@box.on_start` | nothing | once, when the box starts |

## Things you can use

| Name | What it does |
| --- | --- |
| `box.sounds["kick"]` | A sound by name. Settings: `.pitch` (Hz), `.decay` (seconds), `.attack` (seconds), `.tone` (Hz, 0 = off), `.volume` (0-1), `.fx` (0-1), `.wave` ("sine", "triangle", "square", "saw" or "noise"; a recording reads "clip" and can't be changed). `.play()` plays it. |
| Kit drums | The starter drums read `.wave` "kit". On a kit drum, `.pitch` moves at most an octave up or down, `.decay` can only make it shorter, and `.attack` does nothing. |
| `box.sounds.names()` | List of your sound names |
| `box.pads.sound(n)` / `box.pads.assign(n, "snare")` / `box.pads.pressed(n)` | Which sound pad `n` plays, change it, is it held |
| `box.beat.tempo` | Beats per minute, 60-180 (read or set, e.g. `box.beat.tempo += 5`) |
| `box.beat.swing` | 0.0-0.6 |
| `box.beat.play()`, `.stop()`, `.toggle_play()`, `.playing` | Start, stop, is it playing |
| `box.beat.step`, `box.beat.current` | Step playing now (0-15, -1 just after PLAY), pattern number (0-15) |
| `box.beat.step_ms()` | How long one step lasts, in ms |
| `box.beat.next_pattern()`, `.prev_pattern()`, `.select(n)` | Change pattern now |
| `box.beat.queue(n)` | Change to pattern `n` when the bar ends |
| `box.beat.add_empty()`, `len(box.beat.patterns)` | Add an empty pattern and go to it (False when there are 16), how many patterns there are |
| `box.beat.toggle(sound, step)`, `.set_step(sound, step, on)`, `.is_on(sound, step)`, `.clear()` | Edit the pattern |
| `box.beat.sounds_at(step)` | List of the sound names on that step of the pattern |
| `box.effects.set(drive=0.5, lofi=0.6, echo=0.3, repeats=0.5, time=0.45)` | Effects on every sound except recordings: recordings play dry. `drive` and `lofi` are 0-1, `echo` 0-0.5, `repeats` 0-0.95, `time` 0.02-0.5 seconds. Left out: `drive`, `lofi` and `echo` go to 0, `repeats` to 0.4, `time` stays. |
| `box.effects.drive`, `.lofi`, `.echo`, `.repeats`, `.time` | Read or set one effect, e.g. `box.effects.echo = 0.3`. With `echo` at 0, `repeats` waits until the echo is back. Another name stops the hook with an error. |
| `box.knobs.one`, `.two`, `.three` | Knob positions from the left, 0.0-1.0. Same knobs: `.tone`, `.decay`, `.fx`. On the box, knob 3 also sets the volume (with SHIFT held, its own job instead) |
| `box.motion.tilt_x()`, `.tilt_y()` | Tilt, -1.0 to 1.0 (left/right, back/forward). 0 on a box with no motion sensor |
| `box.motion.shaking()` | True for a moment after a shake |
| `box.hand.distance()`, `.light()`, `.colour()` | Hand near the window 0-1, room light 0-1, (r, g, b). Only on a box with a hand sensor |
| `box.screen.text("HI")`, `.number(120, "BPM")`, `.clear()` | Show a short message (about 10 characters) |
| `box.midi.note_on(36)`, `.note_off(36)`, `.cc(74, 64)` | Send MIDI over USB |
| `box.addons["touch"]` | A plug-in sensor detected at startup. Press Run after connecting it (`if "touch" in box.addons:`). Its reads give None (or `[]`) until it has measured once |
| `box.addons["touch"].touched()` | Touch pads with a finger on them: a list of numbers 0-11 |
| `box.addons["distance"].mm()` | Distance in millimetres, or None if there is no recent reading. Requires the VL53L0X library. Press Run after reconnecting |
| `box.addons["weather"].temp_c()`, `.humidity()` | Temperature in degrees C, humidity in % |
| `box.addons["gamepad"].buttons()`, `.stick()` | Buttons held ("a", "b", "x", "y", "select", "start"), stick (x, y) -1.0 to 1.0 |
| `box.addons["heart"].ir()`, `box.addons["nfc"].tag()` | Pulse sensor light (bigger with a finger on it), card id like "04A2B3C4" or None |

## Rules

- No `while True` loops and no `time.sleep()`: use `@box.every` instead, or the box stops responding.
- Only `import box` (plus `math` or `random` if you need them).
- If your code crashes, the beat keeps playing; that hook pauses until you press Run again.
- Settings need numbers (`.wave` needs a name). `box.sounds["kick"].pitch = "high"` stops that hook and the error names the line. A number
  that is too big or too small is pulled into range.
