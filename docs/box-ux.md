# 313 Box on-device UX spec

This is the build spec for the box's controls and OLED screens. The control logic and the boot screen follow it
directly. The screen designs are mocked in Claude Design and signed off before they are built (see
`docs/build-plan.md`). Student-facing wording is in section D.

## Decisions made with the owner

- Pads count from the bottom-left: pad 1 is the bottom-left pad, then left to right, then up a row. The code is
  0-based, so pad 1 is `n = 0`. The starter kick is on pad 1 and MIDI note 36 is on pad 1.
- SOUND, PATTERN, TEMPO, STEP and MUTE all work the same way: tap to stay in the mode, or hold, use the pads and let go
  to go back.
- The screen has a header chip, the sound name, a 4x4 pad map that mirrors the real pads, and the 16-step strip.
- A pattern chosen while the beat plays starts at the end of the bar.
- Save is SHIFT + PLAY held for half a second.
- Tilt moves work only while LIVE is held, or always if the project says so. A project that says "shift" loads as
  "live".

## A. Control map

### Temporary controls without shoulder switches

On the first board, GP1 SHIFT and GP0 LIVE have no fitted switches. SOUND + PATTERN pressed together toggles
SHIFT; STEP + MUTE pressed together toggles LIVE. Repeat the same chord to leave that layer. While SHIFT is on,
STEP + MUTE runs undo once instead of latching LIVE. Entering SHIFT ends a LIVE take. The four chord keys wait up
to 100 ms before doing their normal job, so a chord does not also reset, copy, clear or mute. PLAY, TEMPO and the
pads do not wait, except while SHIFT is on: then a pad or key that comes while a chord key waits waits with it, so
SOUND, a pad and PATTERN still make the chord that turns SHIFT off. With a real SHIFT switch held, STEP + MUTE is
undo, as SHIFT + LIVE is. The physical shoulder switches keep their original jobs when fitted. The screen says "SHIFT ON/OFF" or
"LIVE ON/OFF" when a chord changes the layer. Locking the box lets a latched layer go, and a LIVE take that was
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
| Pad, HOME / DEMO | Plays the sound. Fires hooks and MIDI. | Map cell flashes |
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
| SHIFT + SOUND | Restores the selected sound to its last loaded or saved recipe (`_saved_sounds`). Re-arms pickup. | "RESET KICK" |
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
| normal (HOME, SOUND, PATTERN, STEP, MUTE, LIVE) | `knobs.tone` | `knobs.decay` | `knobs.fx` |
| TEMPO mode | BPM 60-180 | swing 0-0.6 | project FX |
| SHIFT held | pitch bend +/-24 semitones, relative | selected sound level | box volume |
| DEMO | nothing (`box.knobs.*` still reads in team code) | nothing | nothing |

- **Catch pickup** (replaces "move 3% then jump"):
  - Re-arms on: a layer change, a selected-pad change, project load, unlock, SHIFT+SOUND, undo.
  - An armed knob does nothing until raw is within 0.03 of `mapping.inverse(current)` or crosses it between readings.
  - The knob's line shows the current value and `<` or `>` in column 13 until it catches.
  - Bend needs no catch.
- **TONE OFF:** on a `tone_hz` target, raw 1.0 (after `steady()`, so smoothed 0.99 or more) means `tone_hz = 0`, shown as "TONE OFF" (filter open). `inverse(0) = 1.0`. No data change.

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
- All built-in knob mappings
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
| RECORD never shows | Forced draw and refresh before `record_samples()` (chip MIC, "RECORD 2S"), then "GOT CLIP" or "NO SOUND" (p3) |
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

### B1. Fonts

- **F57:** 5x7 glyphs in 6x8 tiles, scale 1.
  - Characters: A-Z, 0-9, ` +-%>:<./!?#=/`, plus icons: play, stop, rec dot, inverted S, mute.
- **F57B:** the same glyphs in 6x7 tiles. Used at scale 2 (12x14) for the big line and team card, and at scale 3 for the short card.
- **F35:** 3x5 font, boot tagline only.
- **Implementation:**
  - All fonts are pure row data in `pixfont.py`, built into one Bitmap each at boot.
  - A shim provides `get_glyph().tile_index`, so `TextGrid` works unchanged.
- **terminalio is dropped**, because its 12-px glyphs straddle pages.

### B2. Regions

| Area | x, y, w, h | Pages | Built from |
|---|---|---|---|
| Mode chip | 0, 0, 46, 9 | 0-1 | 1 TileGrid; pre-rendered 46x9 chip sheet, F57 text at x2, y1 (7 characters) |
| Status | 48, 0, 60, 8 | 0 | TextGrid, 10 columns: `P1  120BPM` (format `P%-2d %3dBPM`) |
| Flags | 108, 0, 12, 8 | 0 | TextGrid, 2 columns: col 0 = inverted S while SHIFT is held; col 1 = `!` while any hook is paused (`hooks._disabled`) |
| Transport | 122, 0, 6, 8 | 0 | Its own 1-tile TileGrid: stop / play / rec dot; an inverted play tile for one step on steps 1, 5, 9, 13 |
| Big line | 4, 9, 120, 14 | 1-2 | TextGrid, 10 columns, F57B scale 2. Error: palette swap (white bar, black text) |
| Rule | 0, 23, 128, 1 | 2 | Static |
| Pad map | 2, 24, 32, 32 | 3-6 | 16 separate 8x8 TileGrids. Pad n at x = 2 + 8(n%4), y = 24 + 8(3 - n//4): pad 1 at (2,48), pad 16 at (26,24) |
| Line A (hint) | 40, 24, 84, 8 | 3 | TextGrid, 14 columns |
| Lines B, C, D | 40, 32 / 40 / 48, 84, 8 | 4 / 5 / 6 | TextGrid, 14 columns each: knob lines `LABEL(5) value(8, right-aligned) arrow(1)` |
| Step strip | 0, 56, 128, 8 | 7 | 16 TileGrids of 8x8 at x = 8s |
| Overlay | 0, 0, 128, 64 | all | 16x8 grid of 8x8 Bayer tiles (5 levels); only in the group during boot and hand-off |

### B3. Header chip per state

| State | Chip |
|---|---|
| HOME | plain text "HOME" |
| Latched mode | white fill, black text: SOUND / PATTERN / TEMPO / STEP / MUTE |
| Held mode | 1-px outline, white text |
| LIVE held, stopped | outline "LIVE" |
| LIVE held, playing | fill "REC" (transport shows the rec dot) |
| DEMO | fill "DEMO" |
| Mic record | fill "MIC" |

- That is 15 chip tiles in all.
- SHIFT never takes over the chip; it is only the badge. So mode, SHIFT and LIVE can all show at once.

### B4. Map tiles and meaning

Tiles (art 7x7 inside 8x8):

| Tile | Look |
|---|---|
| BLANK | nothing |
| DOT | 3x3 in the centre |
| OUTLINE | 1-px outline |
| SOLID | filled |
| MARK | outline + 3x3 centre |
| HOLE | solid with a 3x3 hole |
| MUTED | outline + X |
| PLUS | outline + plus |

| Mode | Meaning |
|---|---|
| HOME / LIVE / DEMO | OUTLINE = has a sound, DOT = empty, MARK = selected, MUTED = muted. A pad whose sound fires (hit or beat) shows SOLID for one step, at most 8 cell changes per tick. |
| SOUND | SOLID = selected, OUTLINE = others, DOT = empty |
| PATTERN | SOLID = current, OUTLINE = exists, PLUS = next free, BLANK = beyond |
| TEMPO | Bottom row is a quarter-note counter: SOLID = current beat while playing, or taps so far while stopped. Upper 12 cells OUTLINE. |
| STEP | SOLID = on, OUTLINE = off; playhead HOLE on a lit step, MARK on an unlit one |
| MUTE | MUTED = muted, OUTLINE = on, DOT = empty |

### B5. Step strip

- **What it shows:** always the selected sound in this pattern. While LIVE is held, the last-hit sound.
- **Tiles** (rows 0-7, art at x1-6):

| Tile | Look |
|---|---|
| OFF | row 7 |
| OFF_BEAT (steps 1, 5, 9, 13) | rows 6-7 |
| ON | rows 3-7 |
| ON_DIM | rows 3-7 in a 50% Bayer pattern (selected sound muted) |
| HEAD_OFF, HEAD_OFF_BEAT, HEAD_ON, HEAD_ON_DIM | the same, plus a cap at rows 0-1 (row 2 left as a gap) |
| FLASH | rows 0-7 solid, for one step after a LIVE record |

- The playhead is the only thing that ever uses rows 0-1, and it is drawn only while playing.

### B6. Info lines by state

| State | A | B | C | D |
|---|---|---|---|---|
| HOME | PADS PLAY | TONE 2400HZ | DECAY 350MS | ECHO 0% |
| SOUND | PAD = PICK | knob | knob | TAP AGAIN=EXIT (latched) / LET GO = BACK (held) |
| PATTERN | PAD = PATTERN | knob | knob | exit line |
| TEMPO | TAP IN TIME | BPM 120 | SWING 0% | exit line |
| STEP | PAD = STEP | knob | knob | exit line |
| MUTE | PAD = MUTE | knob | knob | exit line |
| LIVE | HITS RECORD / PLAY TO REC | knob | knob | knob |
| DEMO | PADS + PLAY | (blank) | KNOBS LOCKED | (blank) |
| SHIFT held | SHIFT=2ND JOB | PITCH +0 | LEVEL 90% | VOL 60% |

- An FX turn inside a mode shows its line on D for 1000 ms, then D goes back to the exit text.
- Knob turns never toast.

**SHIFT help sheet** (after 400 ms unused):
- Covers y9-55 with three opaque bands (pages 1-2, 3-4, 5-6), added one band per refresh as a top-down wipe and removed the same way.
- Five F57 lines at y16, 24, 32, 40, 48, starting at x1:

```
PLAY=SAVE  LIVE=UNDO
STEP=CLEAR PATRN=COPY
MUTE=ALL ON PAD=PICK
SOUND/TEMPO=RESET
KNOBS PITCH LEVEL VOL
```

- The header and strip stay visible.

### B7. Big line and toasts (one slot, in the big line, pure `toast.py`)

**Resting text (priority 0):**
- HOME follows `play_view`: grid or sound = sound name; bpm = "120 BPM"; message = the last team text.
- SOUND, STEP, MUTE, LIVE: the sound name.
- PATTERN: "PATTERN 2".
- TEMPO: "120 BPM".

| Priority | Kind | Time | Examples |
|---|---|---|---|
| 3 | Error (inverted) | 2500 ms | ERR L12, NO SAVE, NO SOUND |
| 2 | Confirm / team | 1500 ms (team: their seconds) | SAVED, CLR KICK, COPY>PAT 2, UNDO, RESET KICK, LOCKED, GOT CLIP, RECORD 2S, `box.screen.text` |
| 1 | Event | 1000 ms | NEW PAT 4, NO PAT 9, SNARE OFF, ALL ON, TAP AGAIN, +6 HITS, gestures, CHAIN ON, LET GO LIVE |

Rules:
- A new toast replaces the current one if its priority is the same or higher, or if the current one has expired. With equal priority the newest wins.
- A lower-priority toast is dropped, except team text, which is queued one deep.
- Mode changes never toast.
- Text is cut to 10 characters.
- Toasts never touch the chip, status, flags, transport, map, lines A-D or strip.
- `box.screen.clear()` clears priority 2 and below.

### B8. Transitions

- **Bayer dither** (4x4 matrix `[[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]`, 4 frames of 50 ms):
  - Only at boot and hand-off, with the beat stopped.
  - Done by writing overlay tile indexes (128 writes per frame).
- **Glitch** (big-line Group x +2 for one refresh, then back, plus an XOR scanline): only on SAVED and the hand-off chip.
- Everything else is a hard cut.

### B9. Boot and hand-off (pure `bootanim.py`; runs as a frame state machine in the main loop, beat stopped, input polled)

| Time (ms) | What |
|---|---|
| 0-2000 | The approved animation, unchanged. "313" is F57 at scale 6 (102x42 at x13, y4). |
| 2000-2200 | "313" dithers out; the y51 rule and y56 tagline stay. |
| 2200-2400 | Team card dithers in. With a logo: logo at x48, y0 (pages 0-3) and text F57B scale 2 centred at y34 (pages 4-5). No logo: up to 7 characters at scale 3, centred at y15; otherwise scale 2 at y18. |
| 2400-3600 | Hold |
| 3600-3800 | Card and tagline dither out |
| 3800-3990 | The rule drops from y51 and splits into 16 dashes, becoming the strip baseline (the boot squash in reverse) |
| ~3990 | One full play-screen draw, then 2 frames of chip glitch-in. Ready at about 4.1 s. |

- The card is shown only if `boot_text` is not "" or "313 READY", or a logo is set. With no card, the hand-off starts at 2000 and the screen is ready at about 2.5 s.
- Any pad or key during boot jumps straight to the play screen (one full redraw), and the input is still handled.
- Queued toasts (on_start text, load errors) start their timers then.
- The old boot `screen_text` and the centred logo overlay are removed.

### B10. Screen states to mock

1. Boot at 0 / 400 / 800 / 900 / 1020 / 1450 ms
2. Card with logo; card with text only
3. Hand-off mid-dither and mid-drop
4. HOME stopped
5. HOME playing: head on a lit step and on an unlit step, a map flash, the downbeat transport pulse
6. SOUND latched and held
7. PATTERN latched (with PLUS), held, NO PAT 9, CHAIN ON
8. TEMPO latched, TAP AGAIN, BPM knob lines
9. STEP latched and held, map playhead
10. MUTE latched (MUTED cells, ON_DIM strip) and held
11. SHIFT held: badge, relabelled knob lines, inside latched STEP
12. SHIFT help sheet
13. LIVE stopped (PLAY TO REC); LIVE REC with FLASH; +6 HITS
14. Knob caught; knob uncaught with arrow; TONE OFF; PITCH +3
15. SAVED with glitch frame; NO SAVE
16. ERR L12 inverted with the `!` flag
17. DEMO idle; LOCKED
18. Gestures: 125 BPM, PAT 2, NEW BEAT, CLEARED
19. UNDO / REDO / NO UNDO; RESET KICK; RESET 120
20. MIC + RECORD 2S, then GOT CLIP / NO SOUND
21. Team DROP!, and on_start text right after the hand-off
22. `play_view` = bpm

## C. Cost check

- **Model:** 0.2 ms per area + 0.042 ms per page-column. This gives 8x8 = 0.55, 128x8 = 5.6, full screen about 45 ms.
- **Budget:** `REFRESH_BUDGET_MS = 12`. `view.plan(old, new, budget)` writes TileGrids in priority order: chip/status/transport, then line A, then map/strip, then big line, then lines B-D, then map flashes (dropped first).
- **Pacing:** the rest goes out on the next refresh, which is after the next step while playing, or the next loop pass while stopped.

| Event | Areas | Estimate |
|---|---|---|
| Step tick, HOME | 2 strip cells (1.1) + up to 8 map flashes (4.4) + transport on beats (0.45) | 1.1-6.0 ms |
| Step tick, STEP | 2 strip + 2 map | 2.2 ms |
| Step tick, TEMPO | 2 strip + 2 counter cells on quarter notes | 1.1-2.2 ms |
| Knob turn (at most every 100 ms or per step) | 3-6 characters of one line (≤36 columns) | 1.0-1.7 ms |
| Tempo knob or tap | header 3 digits (1.0) + big line 3 digits (36 columns x 2 pages, 3.2) + knob line (1.7) | about 6 ms |
| Mode change | chip 4.1 + A 3.7, then map ≤16 cells 8.8, then big line 10.3, then D 3.7 | 4 frames: 7.8 / 8.8 / 10.3 / 3.7 |
| Sound pick | big line 10.3; then 2 map + strip ≤16 (≤9.9); then 3 knob arrows (≤3) | 3 frames |
| SHIFT down / up | badge 0.45 + lines A-D (4 x 3.7) | 2 frames: 7.9 / 7.4 |
| Help sheet in or out | 3 bands of 2 pages (11.2 each) | 3 frames |
| Toast in or out | big line, changed span only | 2-10.3 ms |
| Error | inverted big line 10.3 + flag 0.45 | 10.8 ms |
| Play / stop | transport + 1-2 strip cells | 1.0-1.6 ms |
| Mic pre-record | forced unbudgeted send of chip + big line | about 14 ms, beat irrelevant |
| Boot, hand-off | full frames | 45-50 ms each, beat stopped only |

- At 180 BPM a step is 83 ms, and no refresh while playing goes over 12 ms.
- **First job on day 1:** check per-TileGrid areas with `probe_screen.py`.

## D. Keys panel copy

**Intro:** Every mode key works two ways. Tap it to stay in that mode. Hold it, use the pads, then let go to go back. The screen always says what the pads do.

| Key | Text |
|---|---|
| Pads | Pad 1 is bottom left. Pads count left to right, then up a row. In code, pad 1 is n = 0. |
| SOUND | Tap a pad to pick its sound and hear it. The knobs change the sound you picked. |
| PATTERN | Tap a pad to jump to that pattern. The pad with a plus starts a new empty pattern. |
| TEMPO | Tap any pad in time to set the speed. TONE also sets the speed and DECAY adds swing. |
| STEP | The pads become the 16 steps of your sound. Pad 1 is step 1. Tap to turn a step on or off. |
| MUTE | Tap a pad to silence its sound. Tap it again to bring it back. |
| PLAY | Starts and stops the beat. It works in every mode. |
| LIVE | Hold it while the beat plays and hit pads. Each hit lands on the nearest step. Tilt moves work while you hold it. |
| SHIFT | Hold it for the second job of a key, a pad or a knob. Keep holding and the screen lists them all. |
| SHIFT + PLAY | Hold PLAY for half a second while holding SHIFT to save your work to the box. |
| SHIFT + STEP | Clear the picked sound from this pattern. |
| SHIFT + PATTERN | Copy this pattern into a new one and go there. |
| SHIFT + MUTE | Turn every sound back on. |
| SHIFT + SOUND | Put the picked sound back the way it was saved. |
| SHIFT + TEMPO | Put the speed and swing back the way they were saved. |
| SHIFT + LIVE | Undo the last big change, like a clear or a recording. Press it again to bring it back. |
| SHIFT + pad | Pick that pad's sound without playing it. |
| SHIFT + knobs | TONE bends the pitch, DECAY sets how loud the sound is, and FX sets the box volume. |
| Knobs | After you pick a new sound, a knob waits until it reaches that sound's setting. The arrow shows which way to turn. |
| Demo lock | Only the pads and PLAY work. Your code keeps running. |
| Your code | on_pad runs when a pad plays a sound. It does not run while a key like STEP is on. |

## E. Implementation outline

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
- The 2 s mic record still freezes the screen.
- 18 days to the freeze, so cut in this order: help-sheet wipe, then map beat flashes, then the boot rule drop.
