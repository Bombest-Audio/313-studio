# Three boxes, one firmware, one curriculum (now four: see the end)

Teams pick one of three boxes at 11:30: drum machine, melodic synth, effects processor. One firmware. Each box is a
starting point (a project and a `my_box.py`), so any box becomes any other with Save to box. Firmware freeze: Fri Nov 27.

## Names everyone uses

| Thing | Name |
|---|---|
| Ids (`project.personality`) | `beat_machine`, `melodic_synth`, `effects_box` |
| Card titles | Drum machine, Melodic synth, Effects processor |
| Table signs | D, S, E |
| Files | `firmware/examples/melodic_synth.py`, `melodic_synth_project.json`, `effects_box.py`, `effects_box_project.json` |
| Project names (shown at the top of the app) | `Drum machine` is shown for the untouched starter name `Starter beat machine`, `Melodic synth`, `Effects processor` |
| Engine version | `box.VERSION = "0.2.0"` |
| Knobs | knob 1, knob 2, knob 3 from the left (TONE, DECAY, FX on the board). Code: `box.knobs.one`, `.two`, `.three`, beside the old names |
| New knob targets | `all.tone_hz`, `all.decay_ms`, `all.attack_ms`. Not volume: the effects box has silent label pads |
| Effects from code | `box.effects.set(drive=0, lofi=0, echo=0, repeats=0.4, time=None)` and the properties `drive`, `lofi`, `echo`, `repeats`, `time` (seconds) |
| Sound setting | `box.sounds["n1"].wave = "saw"` (sine, triangle, square, saw, noise) |
| Team id | `project.brief.team`, 8 random letters and digits, made by the app the first time it is needed |
| Save id | `project.brief.save`, made by each Save to box and written to the box only |
| Sim message | `heard.dirt = {"drive": 0..1, "crush": 0..1}` beside `heard.echo` |

## Same-clicks contract (one test file checks all three starters)

1. All 16 pads hold a sound. Pads 1 to 8 are eight different synth-made sounds: they are the Beat page's rows.
2. The first sound in `sounds` is pad 1's sound.
3. Exactly one pattern, 10 to 14 steps on, all on rows of pads 1 to 8. One changed square ticks mission 3.
4. `screen.boot_text` is `313 READY`.
5. `my_box.py` starts with `import box`, two blank lines, then the same hook the drum starter has (pad 16 shows DROP!
   and calls `box.beat.next_pattern()`). Every other job is its own hook, so one crash pauses one thing. No other code
   shows text when pad 16 is hit.
6. Pad 12 is the pad every team replaces in mission 2.
7. Knob 3 is `fx.echo.mix`. Knob 2 is not a pitch, and its mission 4 job is not its starter job.
8. Nothing uses the motion, hand or mic parts.

## The boxes

**Drum machine.** `firmware/CIRCUITPY/project.json` and `my_box.py`, byte for byte. A test stores their SHA-256.

**Melodic synth.** Sounds `n1` to `n16` on pads 1 to 16, low to high from the bottom left, A minor pentatonic from 110 Hz
(110, 130.81, 146.83, 164.81, 196, 220, 261.63, 293.66, 329.63, 392, 440, 523.25, 587.33, 659.26, 783.99, 880). All the same
recipe: triangle, attack 4, decay 600, tone 3000, no layer, no choke. Tempo 100. Knob 1 `all.tone_hz` 400 to 9000,
knob 2 `all.decay_ms` 80 to 1200, knob 3 `fx.echo.mix` 0 to 0.5. Code: `WAVE`, `ROOT`, `SCALE` at the top, and an
`@box.on_start` hook that tunes `n1` to `n16` by name and sets their wave, so the team's own sound on pad 12 keeps its pitch.

**Effects processor.** Pads 1 to 12 dry sounds made by the synth: pad 1 a one-voice pluck (no layer). Pads 13, 14, 15 hold
silent label sounds `dry`, `crunch`, `space` (volume 0) and code sets the effect, shows its name and plays the last dry
sound again. Pad 16 zap. Each of the three sets every value, so there is no hidden state. Knob 1 `fx.drive` 0 to 0.8,
knob 2 `fx.crush` 0 to 0.6, knob 3 `fx.echo.mix` 0 to 0.5. The loop is dry sounds, so pads 13 to 15 change it live.

Levels: the three starters should sound about as loud as each other (RMS of the starter pattern within 3 dB, worked out
by a script from the recipes, checked by ear on the listen test).

## Firmware rules

- Never edit `hw._setup_audio`, `_make_*`, `sound.py`, `sequencer.py`, `engine.py`, `view.py`, `display.py`, `project.py`, the drum
  `project.json` or `my_box.py`. Existing audio and beat tests pass with no edits to their existing cases.
- `hw.play_clip` catches `OSError, ValueError, RuntimeError, MemoryError`, logs, and the box plays on.
- `Settings.set_fx(values)` clamps, skips values that did not change, then makes one `apply_fx()`. `box.effects.set` calls it,
  then rearms the knobs if something changed, so a resting knob cannot undo a preset.
- Ghost echo: CircuitPython's Echo stops writing its buffer when `mix` is 0.01 or less, so an old echo comes back later.
  `box.effects` with `echo` 0 stores mix 0.006 and feedback 0, which keeps the buffer refilling at about -38 dB. Check this
  against the C source before relying on it.
- Fallback starters that work on today's firmware live in `firmware/examples/fallback/` with their own tests. They ship only
  if the listen test fails.

## App rules

- `starterFor(project)` and `starterCodeFor(project)`: missions, the Beat page and Back to last working compare with the
  team's own box. Unknown id: the drum starter.
- Mission 2 needs a save whose project has a team sound on a pad. The pick is also a save, so a plain "saved" flag is not enough.
- First pick on an untouched project asks nothing. Picking your own card again keeps your work. Switching resets the saved
  flag and the knob record, never the earned ticks.
- On connect the app asks the box for its project (`dump`). Another team's id there: show "This box has another team's work.
  Press Save to box to put yours on it." and treat our project as the one to write. Only a box that
  holds the last save from this Chromebook gives its beat to the page. Until the box answers, live changes wait, and Save
  and Run ask it first. A box that does not answer takes a second press.
- The Beat page shows the pattern the box is on.
- Engine older than 0.2.0 on a real box: "This box needs an update. Tell a helper." Everything else still works.
- Box page: three cards first, the others in a closed "More starting points".
- Picture of the box: each knob shows its number and its job now ("1 Drive").
- Virtual box: drive and lo-fi with the curves in `mapping.py`, the echo mix law of the C source, clips dry and through the
  volume, letter keys for the 16 pads (rows `1234`, `QWER`, `ASDF`, `ZXCV`, so `Z` is pad 1), never while typing in a field.
- Clips at 22,050 Hz, old 16 kHz clips converted on load and on import, volume baked in when saved.
- Print (stretch): a dry sample (pack or recording) rendered through the project's effects in the page, dry and wet on two pads.

## A fourth box: melody game (added Nov 25)

Table sign G, id `rhythm_game` (kept so saved projects load), card title Melody game. Files:
`firmware/examples/rhythm_game.py` and `rhythm_game_project.json`. It keeps the same-clicks contract above; the tests
run it with the other three. See `2026-11-25-melody-game-design.md` for how it plays.

- Sounds `n1` to `n16`, the synth's notes. Pattern 1 holds a count-in on `n1` (steps 1 to 4) and a six-note tune from step 5:
  10 steps on. The code adds pattern 2 for the player's bar, with only the count-in.
- The game starts on PLAY, like the other boxes. PLAY while it is the player's bar goes back to pattern 1 (LISTEN).
- Pad 16 keeps DROP! and `next_pattern()`. It swaps whose bar is next; the game keeps going.
- Half the bars are the player's, so the beat plays fewer notes. The half-minute test asks for 50 beat hits, not 100.
- Knobs as the synth. The kickoff clip `audio/game.mp3` is rendered from the recipes (triangle notes, 90 BPM): a LISTEN
  bar, a played-back bar a little loose, twice, at the synth clip's loudness.
