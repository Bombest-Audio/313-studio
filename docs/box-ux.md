# 313 Box on-device UX spec

This is the build spec for the box's controls and OLED screens. The control logic and the boot screen follow it
directly. The screen designs are mocked in Claude Design and signed off before they are built (see
`docs/build-plan.md`). Student-facing wording is in section D.

## Decisions made with the owner

- Pads count from the bottom-left: pad 1 is the bottom-left pad, then left to right, then up a row. The code is
  0-based, so pad 1 is `n = 0`. The starter kick is on pad 1 and MIDI note 36 is on pad 1.
- SOUND, PATTERN, TEMPO, STEP and MUTE all work the same way: tap to stay in the mode, or hold, use the pads and let go
  to go back.
- The screen is the 4x4 pad grid that mirrors the real pads, with the splash's 16-step row under it. Exact values show only as a brief takeover (see B).
- A pattern chosen while the beat plays starts at the end of the bar.
- Save is SHIFT + PLAY held for half a second.
- Tilt moves work only while LIVE is held, or always if the project says so. A project that says "shift" loads as
  "live".

## A. Control map

### Temporary controls without shoulder switches

These chords are for a box without SHIFT (GP1) and LIVE (GP0) switches. The first press of a real SHIFT or LIVE
switch turns them off for good on that box: the box writes a small file, `/shoulders`, and checks for it at every
start. From then on SOUND, PATTERN, STEP and MUTE never wait and the chords do nothing. Delete `/shoulders` to bring
the chords back. If a chord had SHIFT or LIVE on at that first press, it is let go, so nothing stays stuck on.

On a box without switches, SOUND + PATTERN pressed together toggles
SHIFT; STEP + MUTE pressed together toggles LIVE. Repeat the same chord to leave that layer. While SHIFT is on,
STEP + MUTE runs undo once instead of latching LIVE. Entering SHIFT ends a LIVE take. The four chord keys wait up
to 100 ms before doing their normal job, so a chord does not also reset, copy, clear or mute. PLAY, TEMPO and the
pads do not wait, except while SHIFT is on: then a pad or key that comes while a chord key waits waits with it, so
SOUND, a pad and PATTERN still make the chord that turns SHIFT off. When a chord changes the
layer, the screen shows it on the next refresh: the S mark for SHIFT, the LIVE label (REC while the beat plays) for LIVE.
The "SHIFT ON/OFF" and "LIVE ON/OFF" messages still go to the toasts and the log, not to the screen. Locking the box lets a latched layer go, and a LIVE take that was
open ends there, so it is still one undo after unlocking.

### A1. Pad numbering

- `pad_from_key(k) = (3 - k//4)*4 + k%4` is applied in `hw.poll()` before `_pressed` and `_rolled_off`.
- n=0 is bottom-left. MIDI 36 and the starter kick/snare/hats sit on the bottom row with no data change.
- `LEFT_PADS` and `RIGHT_PADS` don't change.

### A2. Hold-or-tap rule (SOUND, PATTERN, TEMPO, STEP, MUTE)

Controls state: `mode` (None = HOME), `home`, `held`, `held_at`, `used`.

| Event | Rule |
|---|---|
| Mode key K down (no SHIFT, not locked, LIVE not held) | If no mode key is already held, `home = mode`. Then `held = K`, `held_at = now`, `used = False`, and `mode = K` at once. The chip, hint and map change on the press. |
| `used` becomes True on | Any pad press (even an empty pad), a knob taking over (caught and applied, via `controls.note_used()`), any SHIFT job, LIVE down, another mode key down. Not on: PLAY, SHIFT alone, tilt, swipe, shake. |
| K up, tap (`not used and now-held_at < TAP_MS`, `TAP_MS = 350`) | If `home == K`: `mode = None` (tap out). Otherwise `mode = K` stays latched. |
| K up, hold (used, or 350 ms or more) | `mode = home`. An unused long hold is a "peek". |
| Mode key J down while K held | J takes the hold, K is marked used, `home` keeps its value, and K's later key-up is ignored. |
| Tap another mode key while latched | The latch switches to it. |
| Hold another key while latched | Momentary, then back to the latch. Example: latched STEP, hold SOUND, tap pad 2, release, and you are back in STEP editing the snare. |
| Mode key while LIVE held | Ignored. Toast "LET GO LIVE" (priority 1). |
| SHIFT down, then a face key | The SHIFT job runs on key-down. No mode change, and the key's key-up is ignored even if SHIFT is let go first. |
| Modes end | Tap the same key, tap another mode key, release a hold, demo lock turns on, or the project reloads. No timeout. |

### A3. Every input

Pad priority: **LOCK > SHIFT held > LIVE held > mode > HOME.**

| Input | Action | Feedback |
|---|---|---|
| Pad, HOME / DEMO | Plays the sound. Fires hooks and MIDI. | Map cell flashes; the note line left of the grid shows the name for 1 s (`SNARE`, or `EMPTY`) |
| Pad, SOUND | Selects and previews. Stays latched. Empty pad: nothing. | Big line shows the name; "PAD 7 EMPTY" (p1) |
| Pad, PATTERN | n < count: while the beat is stopped, switch now. While it plays, queue the switch for the end of the bar: the header shows P1>3 and the waiting map cell blinks until step 1 comes round (a second pad replaces the queued one). n == count (and fewer than 16): new empty pattern, switch, undoable. n > count: refused. Picking one pattern turns a chain off. | "NEW PAT 4" / "NO PAT 9" / "NO CHN" (p1) |
| PATTERN held + 2 or more pattern pads | A chain: those patterns play in that order, one bar each, round and round (up to 16 bars, the same pattern may repeat). The first pad is still a plain pick; the chain is set from the second pad on. Stopped: the first pattern shows at once. Playing: the bar that is playing finishes, then the chain starts from its first pattern. If the bar that is playing already is the chain's first pattern, it counts as the first bar and the second pattern comes next. Each hold of PATTERN starts a new chain. With PATTERN latched, taps never chain. The new-pattern pad is never part of a chain. | "CHN 4" (bars in the chain) (p1) |
| Pad, TEMPO | Previews the sound and counts as a tap. BPM from tap 2, averaged over up to 5 taps; taps reset after 2000 ms. | Tap 1: "TAP AGAIN" (p1); then BPM in the big line and header |
| Pad, STEP | Toggles step n+1 of the selected sound. | Map and strip |
| Pad, MUTE | Toggles mute of that pad's sound. | "SNARE OFF" / "SNARE ON" (p1) |
| SHIFT + pad (any mode) | Selects silently. Counts as used. | Name, map |
| LIVE held + pad (any mode) | Plays, and records on the nearest step if playing. A hit just before the downbeat goes on step 1 of the bar about to start, in the pattern that is coming up at that moment (the chain's next one, or a queued one). It is written in at once and stays there. Selection does not change; the strip shows the last-hit sound while LIVE is held. Fires hooks and MIDI. | Strip FLASH cell |
| LIVE held + pad kept down (beat playing) | A roll: once the pad has been down 200 ms it plays again on every step and each hit is recorded, until the pad or LIVE comes up. A step that already has the sound is left to the beat, so nothing doubles. `on_pad` and the MIDI note fire once, on the press. The whole take is still one undo. | Strip FLASH cell per hit |
| LIVE down / up | On down while playing: undo snapshot. On up: "+6 HITS" (p1) if there were hits, and the snapshot becomes the undo slot. Stopped: plays only; hint "PLAY TO REC". | |
| PLAY | Start (from step 1) or stop on key-down, in every mode. Never counts as used. | Transport glyph |
| SHIFT + PLAY | Save, after PLAY has been held 500 ms with SHIFT down. A fill bar grows along the big line while you hold. Letting go early does nothing. | Fill bar, then "SAVED" + glitch / "NO SAVE" (p3) |
| SHIFT + STEP | Clears the selected sound in this pattern (undoable). | "CLR KICK" |
| SHIFT + PATTERN | Copies to a new pattern and switches (undoable). | "COPY>PAT 2" / "PATS FULL" |
| SHIFT + MUTE | Turns all sounds back on. | "ALL ON" |
| SHIFT + SOUND | Restores the selected sound to its last loaded or saved recipe (`_saved_sounds`), from before `on_start` ran. If team code tuned it (melodic synth), Run tunes it again. Re-arms pickup. | "RESET KICK" |
| SHIFT + TEMPO | Restores tempo and swing to the last loaded or saved values. | "RESET 120" |
| SHIFT + LIVE | Undo. Pressing it again is redo (one slot that swaps). | "UNDO" / "REDO" / "NO UNDO" |
| SHIFT held 400 ms with nothing used | Help sheet (B6). Disappears when anything is used or on release. | |
| SHIFT jobs | Never change the mode. | |

- **Undo covers:** SHIFT+STEP, SHIFT+PATTERN copy, PATTERN new pad, a LIVE take, shake/tap randomize and clear.
- **Undo does not cover:** STEP taps, knobs, mute, resets.
- **Snapshot:** a deep copy of `patterns` plus `current`.
- **Chain:** not part of undo. An undo that removes a pattern also takes it out of the chain. A chain is turned off by any single pick: a pattern pad, SHIFT+PATTERN, the new-pattern pad, a `next_pattern` or `prev_pattern` gesture, `box.beat.select()` in team code, or the app setting `beat.current`. The chain is saved with the project (`beat.chain`).

### A4. Knobs

| Layer (priority SHIFT > TEMPO > normal) | TONE | DECAY | FX |
|---|---|---|---|
| normal (HOME, SOUND, PATTERN, STEP, MUTE, LIVE) | `knobs.tone` | `knobs.decay` | box volume |
| TEMPO mode | BPM 60-180 | swing 0-0.6 | box volume |
| SHIFT held | pitch bend +/-24 semitones, relative | selected sound level | `knobs.fx` |
| DEMO | nothing (`box.knobs.*` still reads in team code) | nothing | box volume |

Lessons, cards and the app call them knob 1, 2 and 3 from the left: TONE, DECAY and FX on the board. The board label
does not decide the job: knob 3 is the box volume, and runs the project's `knobs.fx` mapping only while SHIFT is held.
Team code has `box.knobs.one`, `.two` and `.three` (raw positions, whatever the job), and the old names still work.

- **Volume at power-on:** the first knob reading sets the volume to where knob 3 sits, with no catch and nothing on
  the screen, so the knob reads as the volume. After that knob 3 catches like the others, so letting go of SHIFT
  after an FX turn never jumps the volume (`controls.VOLUME_KNOB`, `follow_volume_at_boot`).
- **Demo lock** leaves knob 3 setting the volume: a demo still needs one.
- **The volume is linear from quiet to loud.** Half the knob is half the level. The top of the turn is much louder
  than before (about 4 times the old full volume), and a soft clip at the very end of the sound path rounds off a
  loud beat instead of letting it crackle (`loudness.py`, `hw._make_loud`).
- The knob event to the app carries the job the knob did (`t`), so a volume turn is never counted as knob 3's own
  mapping.

- **Catch pickup** (replaces "move 3% then jump"):
  - Re-arms on: a layer change, a selected-pad change, project load, unlock, SHIFT+SOUND, undo, and `box.effects` in team code, for the knobs that drive an effect it changed (so a resting knob can't undo a preset, and a moving effect leaves the other knobs alone).
  - An armed knob does nothing until raw is within 0.03 of `mapping.inverse(current)` or crosses it between readings.
  - The knob's line shows the current value and `<` or `>` in column 13 until it catches.
  - Bend needs no catch.
- **TONE OFF:** on a `tone_hz` target, raw 1.0 (after `steady()`, so smoothed 0.99 or more) means `tone_hz = 0`, shown as "TONE OFF" (filter open). `inverse(0) = 1.0`. No data change.
- **`all.*` targets** (`all.tone_hz`, `all.decay_ms`, `all.attack_ms`) set every sound the synth makes. They catch, show and go to TONE OFF like one sound's setting, reading the selected sound if it is a note you can hear, else the first pad's that is. Recordings are left alone.
- **No echo** set by team code (a stored mix of 0.006) shows as `ECHO 0%`.

### A5. Sensors

- **Tilt:**
  - `moves.when` is "live" (the new default: works only while LIVE is held) or "always".
  - Projects that say "shift" load as "live".
  - Tilt never toasts.
- **Swipe and shake:** built-in actions work in every mode except DEMO.
  - Toasts (p1): "125 BPM", "PAT 2", "NEW BEAT", "CLEARED".
  - `prev_pattern` now wraps.
- **Tap:** `moves.tap` stays a no-op until `hw.py` emits taps. This is documented, not built.

### A6. Demo lock: "engine edits off, team code on"

**Blocked:**
- All 5 mode keys (tap and hold)
- SHIFT itself, every SHIFT combo, the SHIFT knob layer, SHIFT+pad, the help sheet
- LIVE recording (LIVE pads still play)
- All built-in knob mappings except knob 3's box volume
- Tilt, including "always"
- Hand distance
- Swipe and shake actions other than `toggle_play`

**Allowed:**
- Pads, with sound, `on_pad`/`on_release` and MIDI
- PLAY (SHIFT+PLAY acts as PLAY)
- Gesture `toggle_play`
- Every hook and timer (`on_key` fires for locked keys)
- `box.*`
- All live-link commands

**Behaviour:**
- Turning the lock on clears mode, home, held, shift and live.
- A locked key toasts "LOCKED" (p2) at most once per 2 s, and only if no `on_key` hook is registered.
- Unlock is only from the app.

### A7. Hooks and MIDI

| State | on_pad / on_release | pad MIDI | on_key | swipe / shake / tap hooks, every | built-in gesture |
|---|---|---|---|---|---|
| HOME | yes | yes | yes | yes | yes |
| LIVE held | yes | yes | yes | yes | yes |
| DEMO | yes | yes | yes | yes | toggle_play only |
| Modes, held or latched; SHIFT+pad | no | no | yes | yes | yes |

- The engine keeps `_fired` (hooks) and `_midi_on` sets, so release hooks and note-offs only follow presses that fired, even across a mode change.
- **Knob MIDI.** With `midi.enabled`, a knob that moves sends its controller number (`midi.knob_cc`, values 0 to 127) on `midi.channel`. It is the raw knob position: the same in every layer and mode, with or without catch pickup, and on a locked box. Nothing is sent until a knob moves, so switching MIDI on never sends where the knobs sit.
- This fixes the starter's pad 16 changing the pattern in STEP mode.

### A8. Known problems resolved

| Problem | Fix |
|---|---|
| Pick message overwritten by the mode-exit blank | Modes never toast; picks are the big line's resting text |
| on_start text overwritten by boot text | Boot is its own phase; toasts posted before the play screen are queued |
| RECORD never shows | Forced draw and refresh before `record_samples()` (chip MIC, "RECORD 2S"), then "GOT CLIP" or "NO SOUND" (p3). The same when team code records (`box.sounds["slot1"].record()`) |
| Playhead invisible on a lit step | Cap at rows 0-1 |
| Status line shows only one of mode/SHIFT/LIVE | Chip, SHIFT badge and transport/REC glyph are separate |
| Underscores | One `display_name(name, room)` |
| LIVE ignored in modes | LIVE outranks modes |
| SHIFT does nothing on pads | Quiet select |
| SHIFT+SOUND / SHIFT+TEMPO just latch | Reset jobs |
| Shift functions don't exit modes | Kept on purpose, stated |
| SHIFT has three jobs | Two: key/pad jobs and the knob layer. The tilt gate moved to LIVE |
| TEMPO layer hides SHIFT layer | SHIFT wins |
| Demo lock incomplete | A6 |
| Hooks/MIDI fire in every mode | A7 |
| Silent empty patterns | Gap refused |
| A pattern pad does not stick while a chain runs ("CHAIN ON") | A single pick turns the chain off; a chain is made on the box by holding PATTERN |
| prev stops, next wraps | Both wrap |
| Knobs jump | Catch pickup |
| TONE OFF unreachable | Raw 1.0 rule |
| Gestures silent | Toasts |
| No play/stop indicator | Transport glyph |
| Tap tempo silent until tap 3 | Feedback from tap 1 |
| `play_view` unused | Now drives the HOME big line |

## B. Screen spec (128x64; page p = rows 8p to 8p+7)

This section follows `docs/superpowers/specs/2026-11-17-minimal-ui-design.md`. It replaces the first screen design (header chip, status line,
big line, info lines, help sheet). The home screen shows the beat and nothing else.

### B1. Fonts

- **F57:** 5x7 glyphs in 6x8 tiles, scale 1. Characters: A-Z, 0-9, ` +-%>:<./!?#=/`, plus icons: inverted S, mute.
- **F57B:** the same glyphs in 6x7 tiles. Scale 3 for takeover values (18x21 per character), scale 2 for values of 7 to 10 characters.
- **F35:** 3x5 font, boot tagline only.
- All fonts are pure row data in `pixfont.py`. A shim provides `get_glyph().tile_index`, so `TextGrid` works unchanged.
- **terminalio is dropped**, because its 12-px glyphs straddle pages.

### B2. Regions

| Area | x, y, w, h | Built from |
|---|---|---|
| Pad grid | 37, 0, 54, 54 | 16 TileGrids of 12x12, 14 px pitch. Pad n at x = 37 + 14(n % 4), y = 14(3 - n // 4). Pad 1 (`n = 0`) is at (37, 42), pad 16 at (79, 0) |
| Step row | 0, 58, 128, 6 | 16 TileGrids of 6x6 at x = 1 + 8k, y58 |
| Left strip | 0, 0, 37, 54 | Label TextGrid (6 columns, F57) at y0, note TextGrid (6 columns) at y10 |
| Right strip | 92, 0, 36, 54 | Marks TextGrid at x122: inverted `S` at y0 while SHIFT is held, `!` at y10 while a hook is paused |
| Takeover | 0, 0, 128, 54 | One group: label TextGrid (F57) centred at y9, value TextGrid (F57B scale 3) centred at y20, bar outline at y24. Shown or hidden whole. The step row stays visible |

### B3. The View (the contract between the engine, the box and the app)

`view.build(state)` returns this dict. `softscreen.py`, `display.py`, `oledView.ts` and `oledRender.ts` all draw it.

```
View = {
  "label": [text, style],     # left strip. text up to 6 characters, "" on home. style "plain" or "inv"
  "note":  text,              # up to 6 characters, "" when none
  "marks": {"shift": bool, "hook": bool},
  "grid":  16-character string, pad 1 first
  "row":   16 ints, flags ON = 1 (the pattern has a hit on this step) and HEAD = 4 (the playhead)
  "take":  None, or {"label": text, "value": text, "arrow": "" or "<" or ">",
                     "style": "plain" or "inv", "bar": float or None, "glitch": bool}
}
```

Grid codes (each tile is 12x12):

| Code | Look |
|---|---|
| B | blank |
| D | 2x2 dot in the centre |
| O | 1 px outline |
| S | solid |
| M | dot with a 1 px outline around the tile |
| H | solid with a 4x4 hole in the centre |
| C | outline with a 4x4 solid centre |
| X | 5x5 X in the centre (muted) |
| P | plus in the centre |

`S` on the home grid means this pad hit on this step. The View stays a pure function of the state: the renderer fades the tile through
Bayer levels 4, 8 and 12 over the step (the splash's dither), and drops fade frames first when the refresh budget is tight.

### B4. The grid in each mode

| Mode | Grid |
|---|---|
| HOME, LIVE, DEMO | `D` = pad has a sound, `B` = empty, `M` = the selected sound, `X` = muted, `S` = hit now |
| SOUND | `S` = selected, `O` = other pads with a sound, `B` = empty |
| PATTERN | `O` = existing pattern, `S` = current pattern, `P` = next free (new pattern), `B` = beyond. With a chain on (the engine's `chain` list, 1-based, entries may repeat, at most 16): chained patterns `S` and the current one `H`. A chain ends on any single pick. A queued pattern blinks `S` until the bar ends |
| TEMPO | Bottom row is the quarter-note counter: `S` = current beat while playing, or taps so far while stopped. The upper 12 tiles are `B` |
| STEP | The 16 steps of the selected sound, pad 1 = step 1. `S` = on, `O` = off. The playhead tile is `H` on an on step and `C` on an off step |
| MUTE | `X` = muted, `O` = on, `B` = empty |

### B5. Step row

- 16 cells at x = 1 + 8k, y58, the splash's step art: the playhead is a solid 6x6, a step where any sound in the current pattern plays is a
  6x6 outline, an empty step is a 6x1 line at y63.
- It shows every sound in the current pattern, in every mode. While stopped there is no solid playhead.

### B6. Labels, note line and marks

| State | Label |
|---|---|
| HOME | empty |
| SOUND, STEP, MUTE | `SOUND`, `STEP`, `MUTE` |
| PATTERN | `PAT 2` (the current pattern) |
| TEMPO | the BPM, `120BPM` |
| DEMO | `DEMO` |
| Mic record | `MIC` (inverted) |
| LIVE held, stopped | `LIVE` |
| LIVE held, playing | `REC` (inverted) |

- A latched mode label is inverted: a white 36x9 tile at x0, y0 (always six columns wide) with black text. A held mode label is plain text.
  Label glyphs sit at y1, note glyphs at y11, and both start at x0.
- **Note line:** replies to a pad tap do not take over. They show for 1000 ms under the label, 6 characters at most:
  the sound name on any pad press or SOUND pick or SHIFT+pad (`SNARE`, left of the grid), `OFF` / `ON` in MUTE, `TAP 2` in TEMPO, `NEW P4`, `NO P9`, `CHN 4`
  in PATTERN, `EMPTY` for an empty pad. Names are upper-cased, underscores become spaces, and long ones are cut.
- **Marks:** inverted `S` (a white 6x9 tile at x122, y0) while SHIFT is held, and `!` (glyph at x122, y11) while a team hook is paused after an error.
  Nothing else is ever in the right strip.
- SHIFT never changes the label, so mode, SHIFT and LIVE can show at once.

### B7. Takeover and toasts (one slot, pure `toast.py`)

A takeover replaces the grid and both strips with one message, and the step row stays.

```
          T O N E            label, F57, centred, y8
         2 4 0 0             value, F57B scale 3, centred, y20
 []_[]_[]_[]_ ...            step row
```

The value is F57B at scale 3 up to 6 characters (5 when an arrow is shown), else scale 2 (y24). The arrow is F57B scale 2 at x3 (`<`) or x113 (`>`), y24.
An inverted takeover is a white band across the screen from y4 to y43 with black text. The save bar is a 100x12 outline at x14, y24 with a fill inside.

Shown for:
- a knob turn: label and value, until 1000 ms after the last move. An uncaught knob shows `<` or `>` beside the value until it catches.
  SHIFT knobs are labelled `PITCH`, `LEVEL` and the label of knob 3's own mapping (`ECHO` on the starters). Knob 3
  alone is labelled `VOL`.
- every message below except the note-line replies above;
- team text from `box.screen.text` and `box.screen.number`, with no label;
- the save hold: label `SAVE` and a bar that fills over 500 ms.

| Priority | Kind | Time | Examples |
|---|---|---|---|
| 3 | Error (inverted: white band, black text) | 2500 ms | ERR L12, NO SAVE, NO SOUND |
| 2 | Confirm or team | 1500 ms (team: their seconds) | SAVED (with glitch), CLR KICK, COPY>PAT 2, UNDO, RESET KICK, LOCKED, GOT CLIP, RECORD 2S, `box.screen.text` |
| 1 | Event | 1000 ms | ALL ON, +6 HITS, gestures, LET GO LIVE |

Rules:
- A new message replaces the current one if its priority is the same or higher, or if the current one has expired. With equal priority the newest wins.
- A lower-priority message is dropped, except team text, which is queued one deep.
- An error replaces a knob takeover, and the knob takeover does not come back after it.
- Mode changes never post. Text is cut to 10 characters.
- `box.screen.clear()` clears priority 2 and below.
- The home screen never keeps text. `play_view` is kept in `project.json` for old projects and ignored: every value shows the home grid.

### B8. Motion

- **Hit fade:** a pad that fires is solid on its step, then fades through Bayer levels 4, 8 and 12 (4x4 matrix `[[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]`).
  Fade frames are the first thing dropped under budget, and a hit with none is a one-step flash.
- **Takeover in and out:** while stopped, a hard cut both ways. While playing, a top-down wipe in 7 bands of one page (8 rows) each, one band per
  refresh. Refreshes also run between steps when they end before the next step, so a wipe takes about 60 to 80 ms. The band goes first, so on a
  wipe out the label, grid and marks under it are corrected after the wipe ends.
- **Glitch** (value group x +2 for one refresh, plus an XOR scanline): only on SAVED.
- Mode changes and grid changes are hard cuts.

### B9. Boot and hand-off (pure `bootanim.py`; runs as a frame state machine in the main loop, beat stopped, input polled)

| Time (ms) | What |
|---|---|
| 0-2000 | The boot animation shows an upright "313" in a rectangle too short for it. The numerals break out above and below the box. The F57 mark is scale 6 (102x42 at x13, y5), with a 2 px box from x4 to x123 and y12 to y38. |
| 2000-2200 | "313" dithers out; the y51 rule and y56 tagline stay. |
| 2200-2400 | Team card dithers in. With a logo: logo at x48, y0 and text F57B scale 2 centred at y34. No logo: up to 7 characters at scale 3, centred at y15; otherwise scale 2 at y18. |
| 2400-3600 | Hold |
| 3600-3800 | Card and tagline dither out |
| 3800-3990 | The rule drops from y51 and splits into 16 cells, landing as the step row at y58 |
| ~3990 | The pad grid dithers in above the step row (4 frames of 50 ms). Ready at about 4.2 s. |

- The card is shown only if `boot_text` is not "" or "313 READY", or a logo is set. With no card, the hand-off starts at 2000 and the screen is ready at about 2.7 s.
- Any pad or key during boot jumps straight to the home screen (one full redraw), and the input is still handled.
- Queued messages (on_start text, load errors) start their timers when the boot ends.
- Then the box shows its serial number, like `313-007`, for 1 second, at event priority. Any other message at the end of
  the boot takes its place. A box with no serial number shows nothing.

### B10. Screen states to mock

1. Boot at 0 / 400 / 800 / 900 / 1020 / 1450 ms
2. Card with logo; card with text only
3. Hand-off: rule dropping, grid dithering in
4. HOME stopped
5. HOME playing: playhead on a lit step and on an empty step, a hit solid, hit at fade 1, 2 and 3
6. SOUND latched and held, with a note line (`SNARE`)
7. PATTERN latched (with `P`), held, with a chain on, `NEW P4`, `NO P9`, a queued pattern blinking
8. TEMPO latched with `120BPM`, `TAP 2`, the counter while playing
9. STEP latched and held, playhead hole and centre
10. MUTE latched (`X` tiles) and held, `OFF` and `ON`
11. SHIFT held: the `S` mark, inside latched STEP
12. LIVE stopped; REC with a hit; +6 HITS takeover
13. Knob caught; knob uncaught with `<` and `>`; TONE OFF; PITCH +3
14. SAVE hold bar at 0, 50 and 100 percent; SAVED with glitch; NO SAVE
15. ERR L12 inverted; then the grid with the `!` mark after it ends
16. DEMO idle; LOCKED
17. Gestures: 125 BPM, PAT 2, NEW BEAT, CLEARED
18. UNDO / REDO / NO UNDO; RESET KICK; RESET 120
19. MIC and RECORD 2S, then GOT CLIP and NO SOUND
20. Team DROP! and `on_start` text right after the hand-off
21. A takeover over a playing beat: wipe in at bands 1 to 7, wipe out

## C. Cost check

Measured on the first box on 2026-11-19 with `firmware/tools/bench_screen.py` (SH1106, 400 kHz I2C, RP2350 at 150 MHz). Run it again after
any change to `display.py`, `view.py` or the screen bus.

- **Where the time goes:** mostly the wire. A two-page band across the screen takes 12 ms at 400 kHz, 35 ms at 100 kHz and 8 ms at 1 MHz, so
  about 7.6 ms of it is the bus and 4.5 ms is displayio. The SH1106 is rated to 400 kHz, so the box stays there.
- **Model:** `view.cost(width, pages) = 0.8 ms + 0.055 ms per page-column`, fitted to the numbers below. Pad tiles use their measured cost
  (2.3 ms on 2 pages, 4.0 ms on 3). `SEND_PYTHON_MS = 2` is kept out of each send's budget for the Python part of the send.
- **Budget:** `REFRESH_BUDGET_MS = 12`. `view.plan(old, new, budget)` writes areas in priority order: step row, wipe band and marks, then label and
  note, then grid tiles, then the takeover, then hit fades (dropped first). The rest goes out on the next send.
- **When sends happen:** while the beat plays, the engine leaves 40 ms for drawing and planning before it starts either job. On box 313-001,
  each reached 16 ms during a busy synth test. It checks the current time again after planning and sends if the estimated cost fits
  with at least `SCREEN_GAP_MS` (3 ms) to spare. The display adjusts its estimate from recent sends. An area larger than the normal
  budget needs a longer gap and can stay pending until playback stops.
- **Garbage collection** takes about 15 ms on the box and can land anywhere. While the beat plays, the engine collects early, in a gap between
  steps, once less than 48 KB is free (`engine._collect_in_gap`). A heap reading reached 29 ms during the synth stress on box 313-001,
  so the engine also leaves 32 ms plus the 3 ms guard before starting a reading. A pending collection keeps its separate gap check.

| Area | Measured |
|---|---|
| A step row cell (6x6) | 1.1-1.3 ms |
| A pad tile (12x12), 2 pages / 3 pages | 2.1-2.5 ms / 2.9-4.8 ms |
| All 16 pad tiles | 32 ms |
| Label, note (36x9) | 3.1-3.6 ms |
| A takeover band, one page, shown / hidden | 6-9 ms / 5 ms |
| The whole takeover at once (stopped) | about 54 ms, plus about 9 ms of Python |
| Garbage collection | 14-15 ms |

| Playing (each send, Python and wire) | Middle | Worst |
|---|---|---|
| Demo beat, 120 and 180 BPM | 5.5-7 ms | about 17 ms (a garbage collection inside the send) |
| All 16 pads hitting every step, 120 BPM | 11.5 ms | 17.5 ms |
| All 16 pads hitting every step, 180 BPM | 12.3 ms | 23 ms |
| Knob takeovers over all 16 pads, 120 BPM | 10 ms | about 30-48 ms when a takeover's big value changes at once |

- **Not good enough yet:** a knob value changing inside a takeover is sent as one area (the big value crosses 4 pages), up to about 30 ms when
  every digit changes. Splitting it by page is the next step if it shows as a late pad while playing.
- At 180 BPM a step is 83 ms. Free memory with the engine running: about 155 KB.

## D. Keys panel copy

**Intro:** Every mode key works two ways. Tap it to stay in that mode. Hold it, use the pads, then let go to go back. The pads on the screen show what the pads do.

| Key | Text |
|---|---|
| Pads | Pad 1 is bottom left. Pads count left to right, then up a row. In code, pad 1 is n = 0. |
| SOUND | Tap a pad to pick its sound and hear it. The knobs change the sound you picked. |
| PATTERN | Tap a pad to jump to that pattern. The pad with a plus starts a new empty pattern. Hold PATTERN and tap two or more patterns and they play in that order, round and round. Tap one pattern to go back to just that one. |
| TEMPO | Tap any pad in time to set the speed. Knob 1 also sets the speed and knob 2 adds swing. |
| STEP | The pads become the 16 steps of your sound. Pad 1 is step 1. Tap to turn a step on or off. |
| MUTE | Tap a pad to silence its sound. Tap it again to bring it back. |
| PLAY | Starts and stops the beat. It works in every mode. |
| LIVE | Hold it while the beat plays and hit pads. Each hit lands on the nearest step. On a box with a tilt sensor, tilt moves work while you hold it. Hold a pad down while you hold LIVE and it repeats on every step. |
| SHIFT | Hold it for the second job of a key, a pad or a knob. The jobs are listed below. |
| No SHIFT or LIVE key? | Some boxes don't have them yet. Press SOUND and PATTERN together to turn SHIFT on or off. Press STEP and MUTE together to turn LIVE on or off. |
| SHIFT + PLAY | Hold PLAY for half a second while holding SHIFT to save your work to the box. |
| SHIFT + STEP | Clear the picked sound from this pattern. |
| SHIFT + PATTERN | Copy this pattern into a new one and go there. |
| SHIFT + MUTE | Turn every sound back on. |
| SHIFT + SOUND | Put the picked sound back the way it was saved. |
| SHIFT + TEMPO | Put the speed and swing back the way they were saved. |
| SHIFT + LIVE | Undo the last big change, like a clear or a recording. Press it again to bring it back. |
| SHIFT + pad | Pick that pad's sound without playing it. |
| SHIFT + knobs | Knob 1 bends the pitch (PITCH), knob 2 sets how loud the sound is (LEVEL), and knob 3 does the job you picked for it in Controls, then Knobs. |
| Knobs | Knob 3, on the right, is the box volume. After you pick a new sound, a knob waits until it reaches that sound's setting. The arrow shows which way to turn. With MIDI on, each knob also sends a controller message as you turn it. |
| Demo lock | Only the pads, PLAY and the volume knob work. Your code keeps running. |
| Your code | on_pad runs when a pad plays a sound. It does not run while a key like STEP is on. |

## E. Implementation outline

The screen items in this section describe the first screen design. The minimal design is built from
`docs/superpowers/plans/2026-11-17-minimal-ui.md` instead. Section A's wording about the chip, hint and help sheet is
left for the controls work to update.

### New pure modules (CPython-testable)

| Module | Job |
|---|---|
| `lib/box/keymodel.py` | Hold-or-tap state, `TAP_MS`, used, superseded, consumed, the SHIFT sheet timer, lock policy table (`allowed(action, locked, mode)`) |
| `lib/box/toast.py` | Priority slot, team queue, boot deferral |
| `lib/box/view.py` | `build(state) -> View` (chip id, status, flags, transport, big, lines A-D, 16 map tiles, 16 strip tiles, sheet bands), `display_name()`, cost model, `plan()` |
| `lib/box/pixfont.py` | F57, F57B, F35 rows, icons, chip sheet, map, strip and Bayer tiles |
| `lib/box/bootanim.py` | The timeline and card layout |

### Files to change

| File | Change |
|---|---|
| `controls.py` | Thin wrapper over keymodel: pad priority, SHIFT table (STEP, PATTERN, MUTE, SOUND, TEMPO, LIVE), SHIFT+pad, LIVE override, layer priority, gap rule, tap from 2 taps, `pad_hook` actions, `note_used()`, `set_locked()` |
| `engine.py` | toast.py replaces `message`; new ops `reset_sound`, `reset_tempo`, `undo`, `new_pattern`; undo slot; `_saved_sounds` / saved tempo; gesture lock and toasts; `_fired` / `_midi_on` sets; catch pickup with re-arm; lock checks in `_map_tilt` / `_map_hand_distance`; tilt gated on LIVE; forced draw in `_record_clip`; boot phase; `_draw` uses `view.build` |
| `display.py` | New regions, fonts, chip sheet, 16+16 TileGrids, palette-swap error, overlay, budgeted apply, sheet bands, `force()`, boot renderer |
| `mapping.py` | `inverse()`, `caught()`, TONE OFF rule, `knob_parts()` (keep `knob_label`) |
| `sequencer.py` | `prev_pattern` wraps; `add_empty()`; `snapshot()` / `restore()` |
| `hw.py` | `pad_from_key` |
| `project.py` | `moves.when` "live" / "always", with the "shift" alias; default "live" |
| `project.json` | `moves.when` "live" |
| Comments and docs | `pins.py`, `api.py`, `hooks.py`, `my_box.py` ("0 = bottom-left"), `docs/box-api.md`, `docs/spec.md`, `docs/live-link.md`, `project-format.md` |
| `sim/fake_display.py` | Snapshot = the View dict (keep `top` / `big` / `steps`, add the rest) |
| App | `Keys.tsx` (D), `oledView.ts`, `oledRender.ts`, `Oled.tsx` (render the View snapshot), `Moves.tsx` ("While holding LIVE" / "Always"), `boxLayout.ts` PADS y flip, `Pads.tsx`, `BoxModel.tsx`, `types.ts:41`, `Box.tsx` (lock text) |

### Tests

**`test_keys.py`**
- test_tap_under_350ms_latches
- test_tap_again_returns_home
- test_hold_with_pad_returns
- test_long_hold_is_peek
- test_short_press_with_pad_is_hold
- test_knob_takeover_counts_as_used
- test_jitter_not_used
- test_hold_sound_inside_latched_step_returns_to_step
- test_second_mode_key_takes_hold
- test_superseded_release_ignored
- test_mode_enters_on_key_down
- test_same_rule_all_five_keys
- test_sound_stays_latched_after_pick
- test_mode_keys_ignored_while_live
- test_live_outranks_modes
- test_live_stopped_plays_only
- test_live_does_not_change_selection
- test_shift_jobs_never_change_mode
- test_shift_consumed_release_ignored
- test_shift_pad_selects_quietly
- test_shift_sound_resets_sound
- test_shift_tempo_resets_tempo
- test_shift_live_undo_redo
- test_layer_priority_shift_over_tempo
- test_pattern_gap_refused
- test_pattern_next_pad_creates_empty
- test_tap_tempo_feedback_from_first_tap
- test_pad_from_key_bottom_left_is_zero
- test_roll_off_halves_unchanged

**`test_demo_lock.py`**
- test_lock_blocks_every_listed_input (parametrized)
- test_lock_clears_mode_shift_live
- test_shift_held_then_lock_play_does_not_save
- test_on_key_fires_when_locked
- test_locked_toast_only_without_on_key
- test_lock_keeps_pads_play_hooks_midi

**`test_hooks_gating.py`**
- test_on_pad_only_home_live_demo
- test_midi_only_when_played
- test_release_pairs_across_mode_change
- test_starter_pad16_silent_in_step_mode

**`test_undo.py`**
- test_undo_live_take
- test_undo_clear_sound
- test_undo_copy
- test_undo_shake_randomize
- test_nothing_to_undo

**`test_knob_pickup.py`**
- test_waits_until_caught
- test_catch_on_crossing
- test_rearms_on_sound_change
- test_uncaught_shows_arrow
- test_tone_top_is_off

**`test_toast.py`**
- test_mode_change_never_blanks_pick
- test_lower_priority_dropped
- test_same_priority_newest_wins
- test_team_text_queued_behind_error
- test_on_start_text_after_handoff
- test_clear_returns_to_resting
- test_play_view_resting

**`test_view.py`**
- test_chip_per_state
- test_header_mode_shift_live_together
- test_display_name_everywhere
- test_map_bottom_left_is_pad_1
- test_map_meaning_per_mode
- test_playhead_visible_on_lit_and_unlit
- test_strip_shows_selected_sound
- test_info_lines_per_state
- test_hints_fit_14_columns
- test_sheet_after_400ms_unused_only
- test_all_glyphs_exist
- test_budget_splits_mode_change
- test_record_screen_before_block
- test_gesture_toasts

**`test_bootanim.py`**
- test_timeline_matches_approved
- test_card_with_logo
- test_card_text_only
- test_card_skipped_when_default
- test_input_skips_boot

**`test_textgrid.py`**
- test_pixfont_shim_page_aligned

**`test_screen_timing.py`**
- test_step_tick_under_budget
- test_no_dither_while_playing

**Rewrites:**
- `test_controls_complete.py`:
  - ShiftKeyTests: SHIFT+SOUND and SHIFT+TEMPO no longer latch.
  - test_layers: SHIFT over TEMPO.
  - Knob tests read lines B-D, not `big`.
  - test_shift_decay_sets_the_sound_level must catch first.
  - test_status_line_shows_shift becomes a flags check.
  - ScreenRowTests become map and strip tests.
- `test_engine_logic.py`: DemoLockTests.
- `test_sim_serial.py`: ScreenTests.
- `app/test/boxLayout.test.ts`.

### Order to the Dec 3 freeze

1. Day 1: bench the per-TileGrid area cost, the F57B scale-2 line, and overlay writes.
2. Pad remap and its docs, in one commit.
3. keymodel, controls, gating, undo and their tests.
4. toast and view logic.
5. Claude Design sign-off.
6. pixfont and display.
7. Boot.
8. App.
9. Tune `TAP_MS` and the budget on the board.

### Risks

- If displayio merges dirty areas across the whole group, section C is wrong. Check on day 1.
- The scale-2 cost may be above the model (3 ms per digit was measured).
- Catch pickup can feel like a dead knob. The arrows must be legible; test with a student.
- Gating `on_pad` changes behaviour for existing team code. Document it, and check `firmware/examples/`.
- Moving `moves.when` from "shift" to "live" means the app and saved projects have to move together.
- About 45 extra TileGrids plus the undo copy: check `gc.mem_free()`.
- The 2 s mic record still freezes the screen, and it pauses the speaker: the mic cannot wait while the sound card's buffer is filled.
- 18 days to the freeze, so cut in this order: help-sheet wipe, then map beat flashes, then the boot rule drop.
