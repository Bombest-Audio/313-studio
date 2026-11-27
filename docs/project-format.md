# project.json (format 1)

Everything simple mode sets lives in this one file on the box. The starter is
`firmware/CIRCUITPY/project.json`; the box fills defaults and clamps ranges (`lib/box/project.py`); the app's types
are `app/src/project/types.ts`. Change all three together.

| Key | Shape | Notes |
| --- | --- | --- |
| `format` | `1` | Bump only with a migration in project.py and the app |
| `name`, `personality` | strings | personality: beat_machine, melodic_synth, effects_box, rhythm_game (the four boxes; rhythm_game is the melody game), pocket_synth, midi_controller, addon_mod, toolkit |
| `volume` | 0-1 | Firmware caps at half on batteries |
| `demo_lock` | bool | true: only pads and PLAY work on the box (`controls.py`). Default false |
| `sounds` | name -> recipe | See below |
| `pads` | 16 sound names or null | 0 is the bottom-left pad, then left to right, then up a row |
| `beat` | `tempo` 60-180, `swing` 0-0.6, `current`, `chain` [pattern indexes], `patterns` [{sound: "x...x..."}] | Up to 16 patterns of 16 steps. A chain plays its patterns in order, one bar each; an empty chain is off |
| `knobs` | `tone`, `decay`, `fx` -> mapping | Mapping = `{"target", "min", "max"}` |
| `moves` | `when` "live"/"always" ("shift" loads as "live"), `tilt_x`, `tilt_y` mappings, `shake`, `tap` actions | Tilt on a pitch target = semitones around the starting pitch |
| `hand` | `swipe_up/down/left/right` actions, `distance` mapping, `colour` | |
| `fx` | `echo` {mix, time_ms, feedback}, `crush`, `drive` | `echo.mix` is the echo on every sound. A sound's own `fx` adds more for that sound through a second echo with the same time and feedback (`fxsend.py`, `hw._make_send`). Recordings play dry. Team code sets these with `box.effects` (`Settings.set_fx`), where "no echo" is stored as mix 0.006 and feedback 0 (the reason is at `ECHO_QUIET` in `mapping.py`) and the mix stops at 0.5 (the reason is at `FX_RANGES` in `settings.py`). Echo uses `audiodelays.Echo`; drive/crush use `audiofilters.Distortion` (untested on the board until bring-up) |
| `screen` | `boot_text`, `logo` (null, or 32 whole numbers: one per row, top bit = left pixel), `play_view` | `play_view` is kept so old projects load, and the box ignores it: the home screen always shows the pad grid. |
| `midi` | `enabled`, `channel` 1-16, `pad_notes[16]`, `knob_cc[3]` (0-119: 120 and up are MIDI's channel mode messages, such as all notes off) | When enabled, a played pad sends its note and a moved knob sends its controller number. Bad values fall back to defaults |
| `brief` | optional: `team` (8 letters and digits the app makes), `community`, `person`, `need` (strings), `picked` (bool), `pitch` {`who`, `problem`, `sound`}, and `save` (8 letters and digits: the id of the last Save to box, on the box only) | App data for the community card and pitch lines. The box keeps it and ignores it. The app cuts each string to 80 characters and never sends `person` to any AI |

## Sound recipe

| Field | Default | Meaning |
| --- | --- | --- |
| `wave` | sine | sine, triangle, square, saw, noise, clip |
| `pitch` | 220 | Hz. For noise it is where the hiss sits: the noise goes through a band at this pitch (up to 9900 Hz), so 8500 is a hat and 1300 a clap |
| `drop` | null | `{"octaves": 2, "ms": 62}` = start 2 octaves up, fall to `pitch` in 62 ms (kick and tom punch) |
| `attack_ms`, `decay_ms` | 1, 200 | Envelope; sustain is always 0, so every hit fades out by itself |
| `tone_hz`, `resonance` | 0, 0.7 | Low-pass filter, 0 = off. `tone_hz` 0 to 20000, `resonance` 0.1 to 10. On noise, a tone replaces the band; with the tone off, `resonance` sets how narrow the band is |
| `volume`, `fx` | 0.8, 0 | Level, and effect send: how much of this sound goes into the echo (0 to 1), on top of the echo `fx.echo.mix` puts on everything. Recorded clips have no send |
| `layer` | null | A second voice: `{"wave", "pitch", "decay_ms", "volume"}` (snare = sine body + noise). A noise layer gets its own band at its pitch |
| `choke` | null | Sounds sharing a choke group cut each other off (closed hat stops open hat) |
| `clip` | null | File in `/sounds/` for wave `clip` (22,050 Hz mono 16-bit WAV, about 88 KB per 2 s). The mixer refuses any other rate: the box logs it and plays on |

## Targets and actions

Targets: `none`, `selected.<param>` (the selected pad's sound), `sounds.<name>.<param>` with param one of pitch,
decay_ms, attack_ms, tone_hz, volume, fx; `all.tone_hz`, `all.decay_ms`, `all.attack_ms` (every sound the synth makes;
recordings are left alone, and the knob reads the selected sound, or the first pad's note); or `fx.echo.mix`, `fx.echo.feedback`, `fx.crush`, `fx.drive`,
`beat.tempo`, `beat.swing`, `volume`. Source: `lib/box/mapping.py`.

Actions: none, tempo_up, tempo_down, next_pattern, prev_pattern, randomize, clear, toggle_play.

## A file that is wrong

The box always boots. A value of the wrong kind (text where a number goes, a group that is not a group) is replaced
by its default and listed in the boot errors. If the loader still meets a shape it cannot read, the box starts on
a small fallback project and says so. The app is stricter: Import refuses a project file whose beat, mappings or
sounds have the wrong shape, so a bad file is never written to the box.

## Project file (the app's Export and Import)

One `.313.json` file holds `project`, `code`, `aiLog` and `clips`. `clips` maps a name to a base64 WAV, one per
recorded sound the app holds. Audio recorded on the box itself stays on the box, so Export names those sounds.
Files from before clips were packed have no `clips` and import as they are. Import drops a clip with an unsafe
name, audio that is not a WAV, or more than 200 KB.
