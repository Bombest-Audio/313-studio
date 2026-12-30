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
| `@box.on_step` | `n` (0-15) | the beat plays a step (while the beat plays) |
| `@box.every(seconds)` | nothing | repeatedly (fastest 0.02 s) |
| `@box.on_start` | nothing | once, when the box starts |

## Things you can use

| Name | What it does |
| --- | --- |
| `box.sounds["kick"]` | A sound by name. Settings: `.pitch` (Hz), `.note` (a note name, below), `.decay` (seconds), `.attack` (seconds), `.tone` (Hz, 0 = off), `.volume` (0-1), `.fx` (0-1), `.wave` ("sine", "triangle", "square", "saw", "pulse", "noise", "warm", "dirty", "organ", "chip_tri" or "pulse12"; a recording reads "clip" and can't be changed). |
| `.play()`, `.play("E3")`, `.play(up=7)`, `.stop()` | Play it once; play it at that note (or that many half steps up) without changing the sound; let go of its held notes. Up to 4 notes from code ring together, so a loop of `.play` calls makes a chord |
| `.tweak(bright=1, length=-1)` | Moves, each a step from -3 to 3 from how the sound is now: `bright` (darker is -), `punch` (softer is -), `length`, `space` (echo), `fat`, `grit` (dirtier), `motion` (wobble or vibrato), `octave`, `louder` |
| `box.sounds.make("bass", like="pluck_bass", note="C2")` | Make or remake a sound from a preset (list below). Put it on a pad with `box.pads.assign` |
| `box.note("A4")` | A note name in Hz: 440.0 |
| `box.music.key` | The song's key, read or set: "A minor", "C major", "F# minor pentatonic", "D blues" |
| `box.music.scale(3)` | The key's notes from octave 3, one octave up: A minor pentatonic gives ["A3", "C4", "D4", "E4", "G4", "A4"] |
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
| `box.beat.toggle(sound, step)`, `.set_step(sound, step, on)`, `.is_on(sound, step)`, `.clear()` | Edit the pattern. Steps are 0-15; `sound` is one of `box.sounds.names()` |
| `box.beat.sounds_at(step)` | List of the sound names on that step of the pattern |
| `box.effects.set(drive=0.5, lofi=0.6, echo=0.3, repeats=0.5, time=0.45)` | Effects on every sound except recordings: recordings play dry. `drive` and `lofi` are 0-1, `echo` 0-0.5, `repeats` 0-0.95, `time` 0.02-0.5 seconds. Left out: `drive`, `lofi` and `echo` go to 0, `repeats` to 0.4, `time` stays. |
| `box.effects.drive`, `.lofi`, `.echo`, `.repeats`, `.time` | Read or set one effect, e.g. `box.effects.echo = 0.3`. With `echo` at 0, `repeats` waits until the echo is back. Another name stops the hook with an error. |
| `box.knobs.one`, `.two`, `.three` | Knob positions from the left, 0.0-1.0. Same knobs: `.tone`, `.decay`, `.fx`. On the box, knob 3 also sets the volume (with SHIFT held, its own job instead) |
| `box.motion.tilt_x()`, `.tilt_y()` | Tilt, -1.0 to 1.0 (left/right, back/forward). 0 on a box with no motion sensor |
| `box.motion.shaking()` | True for a moment after a shake |
| `box.hand.distance()`, `.light()`, `.colour()` | Hand near the window 0-1, room light 0-1, (r, g, b). Only on a box with a hand sensor |
| `box.screen.text("HI")`, `.number(120, "BPM")`, `.clear()` | Show a short message (about 10 characters) |
| `box.midi.note_on(36)`, `.note_off(36)`, `.cc(74, 64)` | Send MIDI over USB. Numbers are 0-127 |
| `box.addons["touch"]` | A plug-in sensor detected at startup. Press Run after connecting it (`if "touch" in box.addons:`). Before the first reading, reads give None or `[]`; `stick()` gives `(0.0, 0.0)` |
| `box.addons["touch"].touched()` | Touch pads with a finger on them: a list of numbers 0-11 |
| `box.addons["distance"].mm()` | Distance in millimetres, or None if there is no recent reading. Requires the VL53L0X library. Press Run after reconnecting |
| `box.addons["weather"].temp_c()`, `.humidity()` | Temperature in degrees C, humidity in % |
| `box.addons["gamepad"].buttons()`, `.stick()` | Buttons held ("a", "b", "x", "y", "select", "start"), stick (x, y) -1.0 to 1.0 |
| `box.addons["heart"].ir()`, `box.addons["nfc"].tag()` | Pulse sensor light (bigger with a finger on it), card id like "04A2B3C4" or None |

## Notes and presets

A note is a name: a letter, then `#` or `b`, then an octave. "C4" is middle C, "A4" is 440 Hz, "C3" is an octave lower.
Lower or higher means a new note, not a move. A sound that holds keeps playing while its pad is down; from code it plays
for at most its decay, so code can never leave a note on.

Presets for `like`:

- `sub_bass`: clean deep bass that holds while the pad is down
- `boom_bass`: long booming bass with a thump at the start
- `pluck_bass`: short plucked synth bass with a sub under it
- `acid_bass`: squelchy rubbery bass with a peaky filter
- `reese_bass`: dark growling bass of two saws a hair apart, holds
- `chip_lead`: 8-bit video game lead that holds
- `saw_lead`: bright buzzy lead of two saws that holds
- `square_lead`: hollow square lead that holds
- `soft_pad`: soft slow pad that swells in and fades out
- `string_pad`: string section pad with a slow start that holds
- `organ`: drawbar organ that holds, with a little vibrato
- `ep_keys`: soft electric piano with a bell-like top
- `marimba`: woody mallet that knocks and fades
- `bell`: glassy metal bell with a long ring
- `pluck`: short synth pluck, good for melodies and as a guitar stand-in
- `stab`: short bright hit to play on the beat
- `chord_stab`: minor seventh chord hit that closes like a dub techno stab
- `riser`: rises up for two seconds, before a drop
- `zap`: quick zap that falls fast
- `laser`: long falling laser with echo
- `dirty_boom`: distorted boom that cuts through small speakers
- `growl_bass`: thick growling saws with a slow moving filter, holds
- `wobble_bass`: bass whose filter wobbles in time with the beat, holds
- `funk_bass`: round square bass with a little bite, holds
- `organ_bass`: warm organ bass
- `log_drum`: knocky pitched log drum that slides between notes
- `chip_bass`: stepped retro triangle bass that holds
- `whistle`: high gliding whistle that holds
- `flute`: breathy soft flute that holds
- `rave_saw`: huge detuned saws that dip in, holds
- `brass`: blatty synth horn with a scoop, holds
- `vox_ah`: vocal-ish ah sound that holds
- `air_horn`: loud air horn blast that holds
- `music_box`: tiny music box
- `steel_drum`: bright steel pan with a dip
- `kalimba`: thumb piano
- `space_pad`: wide floating pad that holds
- `house_stab`: organ chord stab
- `big_chord`: big bright saw chord
- `coin`: video game coin pickup jump
- `sub_drop`: big falling boom
- `siren`: wailing siren that holds
- `ufo`: warbly flying saucer
- `wind`: breathy wind that holds
- `hiss`: soft tape hiss that holds

## Rules

- No `while True` loops and no `time.sleep()`: use `@box.every` instead, or the box stops responding.
- Only `import box` (plus `math` or `random` if you need them).
- If your code crashes, the beat keeps playing; that hook pauses until you press Run again.
- Settings need numbers (`.wave` and `.note` need a name). `box.sounds["kick"].pitch = "high"` stops that hook and the error names the line. A number
  that is too big or too small is pulled into range.
