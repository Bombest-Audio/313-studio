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
| `music` | `key` (C, C#, D, Eb, E, F, F#, G, Ab, A, Bb, B), `scale` (major, minor, dorian, phrygian, harmonic_minor, major_pent, minor_pent, blues, chromatic) | The key code asks for notes in (`box.music`). Default A minor_pent; a bad value falls back to it |
| `brief` | optional: `team` (8 letters and digits the app makes), `community`, `person`, `need` (strings), `picked` (bool), `pitch` {`who`, `problem`, `sound`}, and `save` (8 letters and digits: the id of the last Save to box, on the box only) | App data for the community card and pitch lines. The box keeps it and ignores it. The app cuts each string to 80 characters and never sends `person` to any AI |

## Sound recipe

| Field | Default | Meaning |
| --- | --- | --- |
| `wave` | sine | sine, triangle, square, saw, pulse, noise, clip, kit, and warm (soft saturated sine), dirty (clipped sine), organ (drawbar mix), chip_tri (4-bit triangle), pulse12 (12.5% pulse). saw, square and pulse (a 25% pulse) are band-limited: one 512-sample table per octave, picked from the note's pitch, so they stay clean up high |
| `pitch` | 220 | Hz. For noise it is where the hiss sits: the noise goes through a band at this pitch (up to 9700 Hz), so 8500 is a hat and 1300 a clap |
| `note` | null | A note name instead of Hz: "C3", "F#2", "Bb4" (A4 = 440 Hz, C4 is middle C). With both, `note` wins and `pitch` becomes its Hz. Never a MIDI number |
| `like` | null | A preset from `docs/presets.json` (on the box: `lib/box/presets.py`). Its fields are the base and the sound's own fields go on top. A name that is not a preset is refused with the closest one |
| `drop` | null | `{"octaves": 2, "ms": 62}` = start 2 octaves up, fall to `pitch` in 62 ms, fast then slow (kick and tom punch). `octaves` is -4 to 6: below 0 the pitch starts low and rises to the note (a riser) |
| `attack_ms`, `decay_ms` | 1, 200 | `decay_ms` is the time to fall 60 dB after the attack. Every hit fades out by itself, and a re-hit or a choke cuts it in 20 ms |
| `hold`, `release_ms` | false, 150 | `hold: true`: a pad press stays at full level until the pad is let go, then fades over `release_ms` (5 to 3000). Played from code or the beat, a held sound plays for at most `decay_ms`. A re-hit of the pad lets go of its last note; nothing holds longer than 10 s. At most 12 held voices sound at once, counting ones still fading; past that the oldest end in 20 ms, so the drums always have channels |
| `tone_hz`, `resonance` | 0, 0.7 | Filter, 0 = off. `tone_hz` 0 to 20000 (the box plays at most 9700), `resonance` 0.1 to 10, but at most 2 on a synth wave (more clips inside the filter whatever the volume). On noise, a tone replaces the band; with the tone off, `resonance` sets how narrow the band is |
| `filter` | low | What `tone_hz` does on a synth wave: `low` keeps what is under it, `high` what is over it (thin, no bass), `band` what is near it (nasal, like a phone) |
| `volume`, `fx` | 0.8, 0 | Level, and effect send: how much of this sound goes into the echo (0 to 1), on top of the echo `fx.echo.mix` puts on everything. Recorded clips have no send |
| `layer` | null | A second voice: `{"wave", "pitch", "decay_ms", "volume"}` (snare = sine body + noise). A noise layer gets its own band at its pitch. With `"semis"` (-24 to 24, may have decimals: 0.1 is a slight detune) the layer follows the main note at that interval instead of `pitch`, so changing the note keeps it in tune |
| `choke` | null | Sounds sharing a choke group cut each other off (closed hat stops open hat) |
| `clip` | null | File in `/sounds/` for wave `clip` (22,050 Hz mono 16-bit WAV, about 88 KB per 2 s). The mixer refuses any other rate: the box logs it and plays on. Four recordings can ring at once (`clipvoices.py`): one that is hit again starts again, and a fifth takes the place of the one that started first |
| `kit` | null | The drum for wave `kit`: one of the voices in `/sounds/kit/kit.json` (below) |
| `sweep` | null | `{"octaves": 2, "ms": 200}`: the cutoff starts `octaves` (-4 to 4) above `tone_hz` and reaches it in `ms` (20 to 4000), fast then slow (acid, pluck). Needs a tone; the cutoff stays 30 to 9700 Hz |
| `wobble` | null | `{"rate": "1/8", "octaves": 2}`: the cutoff moves up and down `octaves` (0 to 4) around `tone_hz`. `rate` is part of a bar (1/1, 1/2, 1/4, 1/8, 1/8t, 1/16, in time with the beat) or Hz (0.05 to 12). With both, the wobble wins and the sweep is dropped |
| `vibrato` | null | `{"rate_hz": 5.5, "cents": 15, "delay_ms": 250}`: the pitch wobbles `cents` (0 to 1200) at `rate_hz` (0.5 to 10), fading in after `delay_ms` (0 to 2000) |
| `chord` | null | One hit plays a chord on the note: 5, maj, min, sus4, maj7, min7, min9. Each note plays at volume / notes; a chord plays 1 voice per note |
| `voices`, `detune_cents` | 1, 0 | 1 to 3 unison copies, `detune_cents` (0 to 40) apart, at volume / voices (supersaw, reese) |
| `glide_ms` | 0 | 0 to 1000: each note slides from the last note this sound played. A gliding sound plays one held note at a time |
| `ring_ratio` | 0 | 0, or 0.25 to 16: the sound times a sine at ratio x pitch (bell, metal). Skipped when that sine would be over 11 kHz |

### Edits: `moves` (never stored)

A sound sent by the app or written by `box.sounds.make` may carry `"moves": {"bright": 1, "length": -1}`: word knobs,
each a whole step from -3 to 3, applied once to the sound's fields after `like`, then dropped. They change the sound as
it is now, never a preset, in this order:

| Move | Changes |
| --- | --- |
| `bright` | `tone_hz` times 2^(0.5 m) (40 to 9700). The tone off is already as bright as it gets: brighter leaves it off, darker starts from 9700 Hz |
| `punch` | `attack_ms` shorter for m > 0 (times 0.5^m), longer for m < 0; `decay_ms` times 0.9^m; m > 0 also adds 0.25 m octaves to a falling `drop` |
| `length` | `decay_ms` and `release_ms` times 1.6^m |
| `space` | `fx` plus 0.15 m (0 to 1) |
| `fat` | m > 0: the layer gets 0.35 m louder, or a new layer 12 half steps down at 0.35 m; m < 0: no layer. Not on a kit drum or a recording |
| `grit` | The wave steps along its ladder, at most 2 rungs: sine, warm, dirty; triangle, saw; square, pulse, pulse12 (a layer on the same wave moves too). `tone_hz` times 1.2^m; m of 3 or more also adds 0.5 to `resonance` (at most 2) |
| `motion` | A bass (under 200 Hz), noise or slow pad (attack 300 ms or more) gets a filter `wobble`: octaves plus 0.6 m, rate 1/8 (0.3 Hz on a pad), and a tone of 4 times the pitch if it had none (noise: its band). Anything else gets `vibrato`: cents plus 10 m, 5.5 Hz, after 250 ms. m < 0 halves it per step |
| `octave` | `pitch` times 2^m and the `note` moves with it; a layer without `semis` moves too |
| `louder` | `volume` times 1.25^m (0 to 1) |

Lower and higher are not moves: use `octave`, or a new `note`. `firmware/tests/fixtures/sound_moves.json` holds the cases the
box (`lib/box/notes.py`) and the app (`app/src/project/soundRecipe.ts`) must both get right.

Noise never repeats: it is a 4,096-sample white table played one sample at a time, times a 1,024-sample one as a ring
(`lib/box/sound.py`).

## Kit drums

`{"wave": "kit", "kit": "snare", "pitch": 190, "decay_ms": 400, "volume": 0.8, "tone_hz": 0, "choke": null}` plays a
drum baked on a computer (`firmware/tools/drumlab`). Only these fields count; a kit drum has no `layer`.

| Field | Default | Meaning |
| --- | --- | --- |
| `kit` | | One of the voices in `kit.json`. Anything else is refused, and the message names the closest drum |
| `pitch` | the drum's `root_hz` | Plays every note `pitch / root_hz` times faster (0.5 to 2). The ring noise keeps its speed |
| `decay_ms` | the drum's `length_ms` | Only shortens: under `length_ms`, every note of the hit lets go at `decay_ms` (20 ms release) |
| `tone_hz` | 0 | Above 0, a low-pass at `tone_hz` (at most 9700), Q 0.7, on each note with no filter of its own |
| `volume` | 0.8 | Multiplies the drum's `level` and each note's `level` |

The box reads `/sounds/kit/kit.json` and only the tables its sounds play when the project loads, never on a hit
(`lib/box/kit.py`). A missing or broken kit does not stop the box: kit drums play a short blip and the console says
so once. `firmware/sounds-preview/<drum>.wav` (not on the box) is each drum at its root pitch, full length and level,
for the app's preview and `tools/starter_levels.py`.

`/sounds/kit/<table>.wav` are mono 16-bit PCM at 22,050 Hz, each a baked synthio waveform (2 to 16,384 samples); a
table two drums share is stored once. `kit.json`:

```json
{"version": 1, "rate": 22050,
 "tables": {"<table>": {"file": "<table>.wav", "length": 3517, "loop_start": 3076, "loop_end": 3517}},
 "voices": {"<drum>": {"root_hz": 49.8, "length_ms": 1063, "choke": "hats" | null, "level": 0.26,
   "notes": [{"table": "<table>", "frequency": 50.0, "level": 0.8,
              "amp": null | LFO, "bend": null | LFO, "gate_ms": 1063, "release_ms": 20,
              "filter": null | {"mode": "LOW_PASS" | "HIGH_PASS" | "BAND_PASS", "hz": 1100, "q": 1.5},
              "ring": null | {"table": "<table>", "hz": 28.53}}]}}}
```

Each note is one `synthio.Note`: the table with its loop points, at `frequency`; `Envelope(attack 0, decay gate_ms,
sustain 0, release release_ms)`; the filter as a `Biquad`; the ring as `ring_waveform` and `ring_frequency`. An LFO is
`{"table": [33 whole numbers], "rate", "scale", "offset", "phase_offset"}`, played once with interpolation. The
amplitude is the amp LFO with its scale and offset times the level, or the level as a plain number. `phase_offset` is
used as given, held at or above minus one control block so the first read never falls before the table. 1 to 4 notes
per drum. These are the meanings `tools/drumlab/boxsim/run_box.py` plays.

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
recorded sound the app holds. Audio recorded on the box itself stays on the box, so Export names those sounds. A sibling `.wav.box` marker means the box recorded or erased the file. Save and Run keep those changes when saving the same team’s work, even after a restart.
Files from before clips were packed have no `clips` and import as they are. Import drops a clip with an unsafe
name, audio that is not a WAV, or more than 200 KB.
