# Minimal UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the box's busy screens with the pad-mirror home screen, takeovers and note line, and restyle the web app to the quiet look, before the Dec 3 freeze.

**Architecture:** One new `View` dict (fixed in Task 1) is the contract between the engine, the firmware renderers (`softscreen.py`, `display.py`) and the app renderers (`oledView.ts`, `oledRender.ts`). Two tracks run in separate Claude sessions on disjoint files: firmware (Tasks 3 to 8) and app (Tasks 9 to 12). Drawing code in both tracks waits for the mock sign-off (Task 2).

**Tech Stack:** CircuitPython 9 (RP2350-Plus, SH1106 128x64, displayio), CPython 3 `unittest` for pure modules, Preact + TypeScript + Vite + vitest for the app.

**Spec:** `docs/superpowers/specs/2026-11-17-minimal-ui-design.md`

## Global Constraints

- Freeze Dec 3, event Dec 5. Mock signed off by Nov 20. Bench on the box on day 1 of the firmware track.
- While playing, every screen refresh stays under `REFRESH_BUDGET_MS = 12`. Cost model: 0.2 ms per TileGrid area plus 0.042 ms per page-column.
- Pad grid: 16 tiles 12x12, 14 px pitch, top-left x37 y0, pad n at x = 37 + 14(n % 4), y = 14(3 - n // 4). Pad 1 (`n = 0`) is bottom left.
- Step row: 16 cells at x = 1 + 8k, y58. Playhead solid 6x6, a step with any hit in the pattern a 6x6 outline, an empty step a 6x1 line at y63.
- Left strip x0-36, mode label F57, at most 6 characters. Right strip x92-127, marks only: inverted `S` for SHIFT, `!` for a paused hook.
- Takeover: label F57 centred at y8, value F57B scale 3 centred at y20, step row stays. Errors inverted. Knob takeover lasts 1000 ms after the last move.
- Note line: 1000 ms, left strip, second line under the mode label, at most 6 characters.
- Labels: `SOUND`, `PAT 2`, `120BPM`, `STEP`, `MUTE`, `LIVE`, `REC`, `DEMO`, `MIC`. A latched mode label is inverted, a held mode label is plain.
- `play_view`: every value shows the home grid. The key stays in `project.json` and is ignored.
- Firmware rules from `CLAUDE.md`: pure modules tested on CPython, hardware only in `display.py`, no `typing`/`dataclasses`/`copy`/`asyncio`, nothing blocking in the main loop, memos capped at 48 entries.
- App rules from `CLAUDE.md`: real `<button>`/`<input>`/`<label>`, visible focus, 4.5:1 text contrast, 44 px touch targets. No pixel font outside the OLED picture. Keep `onExport` returning `string | null` and the `ack`/`project` handling in `app.tsx`.
- UI copy for students: plain words, sentences under 25 words, no company names. No em or en dashes anywhere.
- Hardware modules stay "untested on the P5 board" in every summary until Task 8 runs on the box.
- The control map (`docs/box-ux.md` section A) does not change here. The Coding workshop session owns `controls.py`, `keymodel.py`, `sequencer.py`, `engine.py` actions, `api.py`, `hooks.py`, `settings.py`, `sound.py`, `hw.py`, `pickup.py`, `moves.py`, `project.py`, `validate.py` and `box-ux.md` section A. This plan touches `engine.py` only in `_view_state` and only after messaging that session (Task 7).

## Review Focus

Inputs the spec implies but no task exercises by default. Each has a test in the owning task.

1. All 16 pads loaded and all 16 steps hit at once: a step tick cannot fit 12 ms. Expected: the playhead and row cells still go out first, pad fades drop first (Task 4).
2. A knob turn while a mode is latched, then the mode key tapped during the takeover: the takeover ends and the mode grid shows, never a stale label (Task 3).
3. An error toast arriving while a takeover for a knob is up: the error replaces it and is inverted, and the knob takeover does not come back after (Task 3).
4. A sound name longer than 6 characters, with underscores, in the note line: cut to 6 and upper-cased, never wrapped (Task 3).
5. An old `project.json` with `play_view: "bpm"` or `"message"`: loads without error and shows the home grid (Task 7).
6. The SOUND + PATTERN and STEP + MUTE chords (soft SHIFT and LIVE, no shoulder switches on the first box): the SHIFT toast and LIVE toast stay off the OLED, so the S mark and the inverted `LIVE` label must change on the very next refresh after the chord and read at arm's length. The person who pressed STEP + MUTE could not tell anything happened before the toasts existed (Task 7).

---

### Task 1: Write the screen spec and the shared View contract

**Files:**
- Modify: `docs/box-ux.md` (sections B, B10, C, D only), `docs/project-format.md`, `docs/spec.md` (link to the new design doc)

**Interfaces:**
- Produces: the View contract every later task builds against. It lives in `docs/box-ux.md` section B and must say exactly:

```
View = {
  "label":  [text, style],        # left strip. text <= 6 chars, "" on home. style "plain" | "inv"
  "note":   text,                 # <= 6 chars, "" when none
  "marks":  {"shift": bool, "hook": bool},
  "grid":   16-char string, pad 1 first. Codes: B blank, D dot, O outline, S solid, M dot+outline,
            H solid with 4x4 hole, C solid with 4x4 centre dot, X muted, P plus
  "row":    16 ints, flags ON=1 (pattern has a hit on this step), HEAD=4 (playhead)
  "take":   None | {"label": text, "value": text, "arrow": "" | "<" | ">",
                    "style": "plain" | "inv", "bar": float | None, "glitch": bool}
}
```

- Grid code `S` on a HOME/LIVE/DEMO grid means "this pad hit on this step". The renderer, not the View, fades it (Bayer 4, 8, 12 over the step). The View stays a pure function of the state, so the sim and the app draw the same dict.
- STEP mode: `H` is an on step under the playhead, `C` an off step under the playhead (these replace today's `H`/`M` meaning).
- PATTERN mode: chained pads are `S`, other existing patterns `O`, the next free pad `P`, the current pattern `H` when a chain is on. A queued pattern blinks `S`.
- The engine's `_view_state` input keys are listed in the doc too (Task 7 fills them in).

- [ ] **Step 1: Rewrite section B (layout, grid per mode, labels, takeover, note line, boot hand-off) and B10 (state list)** from the spec's Box design section. Replace the 22 old states with the new set: HOME stopped, HOME playing, hit fade, each of SOUND/PATTERN/TEMPO/STEP/MUTE latched and held, LIVE, REC, DEMO, MIC, SHIFT, hook paused, knob takeover (plain and uncaught `<`), note line, error takeover (inverted), SAVED glitch, save hold bar, team text, boot hand-off.
- [ ] **Step 2: Rewrite section C (cost)** with the spec's cost table and the 12 ms rule. Mark every number "estimate, benched in Task 8".
- [ ] **Step 3: Update section D (Keys copy):** "the pads on the screen show what the pads do", and the full SHIFT list from the dropped help sheet (PLAY=SAVE, LIVE=UNDO, STEP=CLEAR, PATTERN=COPY, MUTE=ALL ON, SOUND and TEMPO=RESET, knobs PITCH LEVEL VOL).
- [ ] **Step 4: Edit `docs/project-format.md`:** `play_view` is kept for old projects and ignored. Link the design doc from `docs/spec.md`.
- [ ] **Step 5: Check** `grep -nP "\x{2014}|\x{2013}" docs/box-ux.md docs/project-format.md docs/spec.md` prints nothing, and `git diff --stat` shows no change in section A.
- [ ] **Step 6: Commit** `docs: rewrite the box screen spec for the minimal design`

---

### Task 2: The mock (sign-off gate)

**Files:**
- Create (by cherry-pick from branch `docs/box-screens-design`, PR #3): `docs/design/box-screens/` with `Box Screens.dc.html`, `box-render.js`, `box-states.js`, `smoke.js`, `shots.js`, `dump-mock.js`, `compare.py`, `README.md`
- Modify: `box-render.js` (new tile drawing), `box-states.js` (new states), `README.md`
- Create: `docs/design/box-screens/shots/` (new PNG sheets, replacing the old 12)

**Interfaces:**
- Consumes: the View contract from Task 1, the old renderer exports `BOX.R = {W,H,GL,PLAY,STOP,REC,px,xr,rect,rectO,t57,t57b,drawView,animD,bootFrame,drawCard,dither}` and the draw logic in `beat-template.html` (`drawB`, `fade()`, `dither()`, `stepRow()`).
- Produces: a mock whose `dump-mock.js` output has one frame per state in the Task 1 list, as the pixel reference Task 5 compares against. The owner signs off here.

- [ ] **Step 1: Cherry-pick PR #3's commits** into `docs/minimal-ui` (`git cherry-pick <first>^..42aa8f4`). Run `node docs/design/box-screens/smoke.js`. Expected: it passes on the old states.
- [ ] **Step 2: Replace `BOX.R.drawView`** with `drawViewV2(fb, view, tMs)`: grid tiles, step row, label, note, marks, takeover, and the hit fade from `tMs` since the step began.
- [ ] **Step 3: Replace the 68 old tiles in `box-states.js`** with one tile per Task 1 state, each a View plus a time. Each tile animates at 120 BPM.
- [ ] **Step 4: Run `node docs/design/box-screens/shots.js`** and check the sheets by eye in the browser pane at 3x. Fix any state that is cramped.
- [ ] **Step 5: Commit** `docs: mock every state of the minimal box screens`, push `docs/minimal-ui`, open the PR with a prose title and the sheets embedded.
- [ ] **Step 6: Gate.** Owner signs off, or sends notes that change Task 1 first. Tasks 5, 6, 9 and 10 (drawing code) do not start before this. Tasks 3, 4, 7, 11 and 12 may start once Task 1 is merged.

---

## Firmware track

### Task 3: New `view.py`: `build()` for the new View

**Files:**
- Modify: `firmware/CIRCUITPY/lib/box/view.py`, `firmware/CIRCUITPY/lib/box/toast.py`
- Test: `firmware/tests/test_view.py`, `firmware/tests/test_toast.py`

**Interfaces:**
- Consumes: the View contract (Task 1). Existing state keys from `engine._view_state`: `pads`, `sel`, `muted`, `mode`, `held`, `live`, `playing`, `locked`, `mic`, `shift`, `hook_paused`, `steps`, `head`, `flash`, `fired`, `pattern`, `pattern_count`, `queued`, `blink`, `beat_count`, `tempo`, `save_bar`, `glitch`, `knobs`, `toast`. Plus `chain` (list of 1-based pattern numbers, added by the Coding workshop session).
- Produces: `build(s) -> View` returning the Task 1 shape; `label_for(s) -> [text, style]`; `grid_for(s) -> str`; `row_for(s) -> list[int]`; `take_for(s) -> dict | None`; `note_for(s) -> str`. `toast.Toasts` gains `kind` on each post: `"take"` (default) or `"note"`. `toast.Toasts.current(now)` returns `(text, priority, kind)` or None. `view.NOTE_COLS = 6`. The old `chip_for`, `status_text`, `lines_for`, `transport_for`, `HINTS`, `SHEET`, `kline`, `CHIPS`, `STRIP_KEYS` are deleted.

- [ ] **Step 1: Write failing tests** in `test_view.py` (rewrite the file; keep its `BoxTestCase`-free pure style):
  - `test_home_grid_dot_outline_and_muted`: pads `["kick","snare",None,...]`, sel 0, muted `("snare",)` gives `grid[0] == "M"`, `grid[1] == "X"`, `grid[2] == "B"`.
  - `test_hit_is_solid`: `fired=(0,)` gives `grid[0] == "S"`.
  - `test_label_per_mode`: SOUND latched `["SOUND","inv"]`, held `["SOUND","plain"]`, PATTERN pattern 2 `["PAT 2","inv"]`, TEMPO 120 `["120BPM","inv"]`, `locked` `["DEMO","plain"]`, `mic` `["MIC","inv"]`, `live` and `playing` `["REC","inv"]`, `live` stopped `["LIVE","plain"]`, no mode `["", "plain"]`.
  - `test_pattern_grid`: count 3, current 2, `chain=[1,3]`: `grid[:5] == "SHSPB"`. Count 3, no chain: `grid[:5] == "OSOPB"`. Queued 3 with `blink` true: `grid[2] == "S"`.
  - `test_tempo_grid_counter`: `beat_count=2` gives `grid[:4] == "SSOO"` and `grid[4:] == "B" * 12`.
  - `test_step_mode_playhead_hole_and_centre`: on step under head `"H"`, off step under head `"C"`.
  - `test_row_flags`: `steps` with hits on 0 and 4, head 4, playing gives `row[0] == 1`, `row[4] == 1 | 4`, and stopped gives no HEAD bit.
  - `test_take_knob_with_arrow`: `knobs=(("TONE","2400",">"), (), ())` and no toast gives `take == {"label":"TONE","value":"2400","arrow":">","style":"plain","bar":None,"glitch":False}`.
  - `test_take_error_inverted_replaces_knob`: toast `("ERR L12", 3, "take")` plus a knob gives `take["style"] == "inv"` and `take["value"] == "ERR L12"`.
  - `test_note_cut_to_six`: toast `("SNARE_DRUM", 1, "note")` gives `note == "SNARE_"` upper-cased with underscores as spaces, i.e. `"SNARE "`; assert `len(note) <= 6`.
  - `test_take_save_bar`: `save_bar=0.5` gives `take["label"] == "SAVE"`, `take["bar"] == 0.5`.
  - `test_play_view_ignored`: `resting="120 BPM"` style input does not appear anywhere in the View.
  - `test_build_is_json_safe`: `json.dumps(build(s))` works for a full state.
- [ ] **Step 2: Run** `python3 -m unittest firmware.tests.test_view -v` (from the repo root: `python3 -m unittest discover -s firmware/tests -p "test_view.py" -v`). Expected: FAIL.
- [ ] **Step 3: Rewrite `view.py` build and helpers** to pass. A takeover is chosen in this order: error toast, save bar, other take toast, knob in the last 1000 ms (the engine passes `knobs` only while recent), else None. The mode-grid logic from today's `map_for` carries over with the code changes in the contract. Keep `fit()` only if still used.
- [ ] **Step 4: Update `toast.py`:** add the `kind` argument to `post`, `confirm`, `event`, `error`; add `Toasts.note(text, now)` (event priority, kind `"note"`, 1000 ms). The note slot is separate from the take slot, so a note never replaces a takeover. Drop `resting()` and the big-line column limit; keep `display_name`. Tests in `test_toast.py`: `test_note_does_not_replace_takeover`, `test_error_replaces_knob_takeover`.
- [ ] **Step 4a: Review Focus tests:** `test_mode_tap_during_takeover_ends_takeover` (state with `mode` set and no recent knobs gives `take is None`), plus the error and note-length tests above.
- [ ] **Step 5: Run** the two test files. Expected: PASS. The other firmware tests that import old `view` names (`test_display_stub.py`, `test_screen_timing.py`, `test_sim_*`) fail until Tasks 4 to 7. Note them in the commit body; do not edit them here.
- [ ] **Step 6: Commit** `feat(firmware): build the minimal View from engine state`

### Task 4: `view.py`: areas, plan, merge for the new View

**Files:**
- Modify: `firmware/CIRCUITPY/lib/box/view.py`
- Test: `firmware/tests/test_view.py`

**Interfaces:**
- Consumes: Task 3's View.
- Produces: `blank() -> View`; `areas(old, new) -> list[(priority, key, ms)]` with keys `label`, `note`, `marks`, `grid.<n>`, `row.<n>`, `take`; `plan(old, new, budget=REFRESH_BUDGET_MS) -> (now, later)`; `merge(old, target, sent) -> View`; `cost(width_px, pages) -> float`. Priorities: row cells and `marks` 0, `label` and `note` 1, grid tiles 2, grid hit fades last (priority 5, droppable), `take` 3. `take` entering or leaving while the beat plays is split into 4 band areas `take.0` to `take.3` (top-down, 2 pages each, `y0-55`), sent one per refresh. `plan` always sends at least the first area.

- [ ] **Step 1: Write failing tests:**
  - `test_step_tick_fits_budget`: home View to the next step with 4 pad tiles changing and 2 row cells: `sum(ms for _, _, ms in plan(a, b)[0]) <= 12` and `plan(a, b)[1] == []`.
  - `test_all_pads_hitting_drops_fades_first` (Review Focus 1): all 16 pads solid: row cells are in `now`, and any dropped area is a `grid.n`.
  - `test_takeover_in_while_playing_is_four_bands`: `old` home playing, `new` with a takeover: `areas` returns `take.0` to `take.3`, each cost under 12.
  - `test_takeover_in_while_stopped_is_one_area`: the same with no HEAD in the row: a single `take` area.
  - `test_merge_round_trip`: `merge(old, new, areas(old, new))` equals `new` for 20 random state pairs from a seeded `random.Random(3)`.
  - `test_cost_matches_spec`: `cost(12, 2)` equals 0.2 + 0.042 * 24.
- [ ] **Step 2: Run** `python3 -m unittest discover -s firmware/tests -p "test_view.py" -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the functions above. Keep `REFRESH_BUDGET_MS = 12` and the 48-entry memo cap on anything memoised.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(firmware): plan screen writes for the minimal View`

### Task 5: `softscreen.py`: the reference renderer

**Files:**
- Modify: `firmware/CIRCUITPY/lib/box/softscreen.py`, `firmware/tools/dump_oled_frames.py`
- Test: `firmware/tests/test_softscreen.py` (create), `firmware/tests/test_pixfont_ts.py` (existing, checks `app/test/fixtures/oled-frames.json`)
- Regenerate: `app/test/fixtures/oled-frames.json`

**Interfaces:**
- Consumes: Task 3's View, the signed-off mock (Task 2). `docs/design/box-screens/compare.py` is the pixel check against the mock.
- Produces: `render(view, fade=0) -> frame` (1024 bytes, MSB-first like `new_frame()`), where `fade` is 0 to 3 and applies Bayer levels 0/4/8/12 to every `S` tile on a HOME-type grid. `map_xy(n) -> (x, y)` keeps its name (pad origin per the layout). `dump_oled_frames.py` writes one frame per Task 1 state, and `oled-frames.json` carries `{name, view, fade, bytes}` entries. The app track (Task 9) reads this file.

- [ ] **Step 1: Write failing tests** in `test_softscreen.py`: `test_pad_positions` (pad 0 at x37 y42, pad 3 at x79 y42, pad 12 at x37 y0), `test_row_cells` (a 6x6 solid at x1 for a HEAD step, outline for ON, a 6x1 line at y63 for empty), `test_takeover_hides_grid_keeps_row` (no lit pixel in x0-127, y0-55 outside the takeover text, row intact), `test_inverted_error_band`, `test_fade_levels_monotonic` (lit pixel count of one `S` tile drops as `fade` goes 0 to 3).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Rewrite `render`.** Drop the chip, status, lines, transport and sheet code. Reuse `rect`, `rect_outline`, `text57`, `text57b`, the Bayer table already used for the splash.
- [ ] **Step 4: Run `python3 docs/design/box-screens/compare.py`** against the mock dump. Expected: every state matches. A mismatch means fix the renderer or the mock, whichever disagrees with Task 1.
- [ ] **Step 5: Regenerate fixtures:** `python3 firmware/tools/dump_oled_frames.py`, then run `python3 -m unittest discover -s firmware/tests -p "test_softscreen.py" -v` and `test_pixfont_ts.py`. Expected: PASS.
- [ ] **Step 6: Commit** `feat(firmware): draw the minimal View in the reference renderer`

### Task 6: `display.py`: the box renderer

**Files:**
- Modify: `firmware/CIRCUITPY/lib/box/display.py`
- Test: `firmware/tests/test_display_stub.py`, `firmware/tests/test_screen_timing.py`

**Interfaces:**
- Consumes: Task 4's `plan`/`merge`/`areas`, Task 5's `render` as the pixel reference.
- Produces: `Display.show(view)` and `Display._send(budget)` with unchanged signatures, and `Display.force()`, `refresh()`, `_send_boot()` unchanged. New private structure: 16 grid TileGrids (12x12), 16 row TileGrids, a label TextGrid, a note TextGrid, a marks TextGrid, a takeover group (label TextGrid, value TextGrid at scale 3, bar TileGrid) shown and hidden whole, and a band cover for the wipe. The hit fade is ticked by `refresh()` from the time since the tile turned `S`; fade frames are the first areas dropped.

- [ ] **Step 1: Write failing tests** using the existing displayio stub in `test_display_stub.py`: `test_home_draws_grid_and_row`, `test_takeover_hides_grid_group`, `test_wipe_takes_four_sends_while_playing`, `test_wipe_is_one_send_while_stopped`, and in `test_screen_timing.py` `test_step_tick_under_budget` and `test_nothing_dithers_while_playing` (rewrite the two old tests of the same names).
- [ ] **Step 2: Run** `python3 -m unittest discover -s firmware/tests -p "test_display_stub.py" -v` and `-p "test_screen_timing.py"`. Expected: FAIL.
- [ ] **Step 3: Rewrite `_build`, `show`, `_send`, `_apply`** for the new area keys. Page-align the grid only if Task 8's bench says it pays. Remove the chip sheet, the line TextGrids, the help-sheet wipe and the transport bitmap.
- [ ] **Step 4: Run** both test files. Expected: PASS.
- [ ] **Step 5: Commit** `feat(firmware): draw the minimal screen on the box display`. The summary says: "display.py untested on the P5 board until Task 8."

### Task 7: Engine wiring, boot hand-off, sim

**Files:**
- Modify: `firmware/CIRCUITPY/lib/box/engine.py` (`_view_state` and the toast calls only), `firmware/CIRCUITPY/lib/box/bootanim.py`, `firmware/sim/fake_display.py`, `firmware/CIRCUITPY/lib/box/project.py` only if `play_view` validation rejects old values
- Test: `firmware/tests/test_bootanim.py`, `test_engine_parts.py`, `test_sim_live.py`, `test_sim_serial.py`, `test_toast.py`, `test_bad_project_file.py`

**Interfaces:**
- Consumes: Tasks 3 to 6. State key `chain` from the Coding workshop session.
- Produces: `_view_state(now)` returns the Task 3 state keys plus `knobs` only while within 1000 ms of the last knob move; in-mode tap replies (SOUND pick, MUTE `OFF`/`ON`, TAP tempo count, PATTERN `NEW P4`/`NO P9`/`CHN 4`, `EMPTY`) call `toasts.note`, everything else keeps `toasts.confirm`/`event`/`error` as a takeover. `bootanim.frame_at` keeps frames 0 to 1450 ms; the hand-off from 1450 ms draws the step row at y58 and dithers the grid in (no chip glitch). `fake_display.py` snapshots the new View and keeps `splash`.
- **Before editing `engine.py`:** message session `local_2537e144-20b0-46c5-9e95-a3ede61a71cb` (Coding workshop) and wait for its OK, so `_view_state` is not edited by two sessions.

- [ ] **Step 1: Write failing tests:** `test_boot_handoff_has_row_and_no_chip` in `test_bootanim.py`; `test_tap_reply_is_note_not_takeover` and `test_knob_takeover_expires_after_1s` in `test_engine_parts.py`; `test_old_play_view_values_still_load` (Review Focus 5: `play_view` of `"bpm"`, `"message"`, `"sound"` each load, and `view.build` of the first frame shows `label == ["", "plain"]`) in `test_bad_project_file.py`; update `test_sim_live.py` and `test_sim_serial.py` to the new View keys. Review Focus 6: `test_soft_chord_shows_on_next_refresh` in `test_sim_live.py` presses SOUND + PATTERN, runs past the 100 ms key hold (see `softshoulders.py`), and checks the next View has `marks.shift` true; then STEP + MUTE and checks `label == ["LIVE", "inv"]`; then each chord again and checks both clear. Also checks the four toasts ("SHIFT ON", "SHIFT OFF", "LIVE ON", "LIVE OFF") are not in the View's `note` or `take`, and still appear in `engine.toasts` (`test_softshoulders.py` reads them there). Leave `engine._event` as it is.
- [ ] **Step 2: Run** `python3 -m unittest discover -s firmware/tests -v`. Expected: the new tests FAIL, the rest of the suite is red only where it reads old View keys.
- [ ] **Step 3: Implement.** In `engine.py`, change `_view_state` and the `_confirm`/`_event` call sites listed above; do not touch actions, tables or hooks. `play_view` stays in the project schema and is ignored by `view.build`.
- [ ] **Step 4: Run** `python3 -m unittest discover -s firmware/tests -v`. Expected: all pass. Then `python3 firmware/sim/serve.py` and watch the pretend box once in the app.
- [ ] **Step 5: Commit** `feat(firmware): wire the minimal screens into the engine and the pretend box`

### Task 8: Bench on the box

**Files:**
- Modify: `firmware/lessons/01_screen/probe_screen.py` (add the new tile sizes), `docs/box-ux.md` section C (replace the estimates with measured numbers)

**Interfaces:**
- Consumes: Tasks 6 and 7 copied to `/Volumes/CIRCUITPY`. Send the Coding workshop session a message first and ask it to leave the unit alone for the run.
- Produces: measured ms for a 12x12 tile, a 6x6 row cell, a 128x14 band, one F57B scale 3 digit; the verdict on the wipe at 120 and 180 BPM.

- [ ] **Step 1: Run `probe_screen.py`** on the box and record the four numbers. Compare with the spec table. If the band wipe exceeds 12 ms per band, switch to the spec's fallback (takeover over x37-90 only) in `display.py` and `box-ux.md`.
- [ ] **Step 2: Run the demo pattern at 180 BPM** with all 16 pads hitting; log the longest refresh. Expected: under 12 ms for every playing refresh.
- [ ] **Step 3: Check by eye** the splash to home hand-off, a knob turn, an error (`ERR`), SHIFT+PLAY save bar, DEMO.
- [ ] **Step 4: Commit** `docs: bench the minimal screens on the box`. Only now may a summary say the screens run on the P5 board.

---

## App track

### Task 9: `oledView.ts` and `oledRender.ts`: render the new View

**Files:**
- Modify: `app/src/ui/oledView.ts`, `app/src/ui/oledRender.ts`, `app/src/ui/Oled.tsx` (only if its props change)
- Test: `app/test/oled.test.ts`

**Interfaces:**
- Consumes: `app/test/fixtures/oled-frames.json` from Task 5 (`{name, view, fade, bytes}`).
- Produces: `interface View` as in Task 1; `asView(x: unknown): View | null` (rejects any old-shape View, including one with `chip`, so an old box falls back to `idleScreen`); `idleScreen(project: Project): View`; `renderFrame(view: View, fade?: number): Uint8Array` with the same byte layout as `softscreen.render`; `displayName` unchanged.

- [ ] **Step 1: Write failing tests** in `oled.test.ts`: `test_every_fixture_matches_firmware` (for each fixture entry, `renderFrame(asView(view)!, fade)` equals `bytes`), `test_asView_rejects_old_shape`, `test_asView_rejects_short_grid`, `test_idle_screen_is_home_grid` (pads with sounds are `D`, pad 0 `M`, row from the first pattern).
- [ ] **Step 2: Run** `cd app && npx vitest run test/oled.test.ts`. Expected: FAIL.
- [ ] **Step 3: Rewrite the two files** against the contract. The app's fade: `Oled.tsx` ages an `S` tile with `requestAnimationFrame` since the view arrived, over 125 ms.
- [ ] **Step 4: Run** `cd app && npm test && npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): draw the minimal box screen in the OLED picture`

### Task 10: Quiet restyle: tokens, nav and Controls page

**Files:**
- Modify: `app/src/styles.css`, `app/src/ui/PanelView.tsx`, `app/src/app.tsx`, `app/src/ui/Screen.tsx` (remove the `play_view` picker), `app/src/missions/missions.ts` (hint text only)
- Create: `app/src/ui/Controls.tsx`
- Test: `app/test/missions.test.ts`, new `app/test/nav.test.ts`

**Interfaces:**
- Consumes: nothing from the firmware track.
- Produces: `type Panel = 'play' | 'sounds' | 'beat' | 'controls' | 'code' | 'box'`; `PANELS: [Panel, string][]` with those six, in that order; `Controls` component with props `{project, onChange, onPlay, pluggedAddons, connected}` and an in-page switcher `type Section = 'pads'|'knobs'|'keys'|'moves'|'hand'|'effects'|'screen'|'midi'|'addons'`, each a labelled button, one `aria-pressed` at a time, default `pads`. `PanelViewProps` keeps every existing prop.

- [ ] **Step 1: Write failing tests** in `nav.test.ts`: `PANELS` has 6 entries and the exact ids above; `Controls` renders 9 section buttons and switching shows that section's heading (render with `preact-render-to-string` or the harness `app/test/helpers.ts` already uses). Update `missions.test.ts` for any changed hint text: missions 1 and 6 still say Box, and the Screen hints now say "Controls, then Screen".
- [ ] **Step 2: Run** `cd app && npx vitest run test/nav.test.ts test/missions.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Move the nine panels behind `Controls`; keep each panel's own component unchanged. In `styles.css` remove filled cards and `--blue`, use hairlines on `--ink`, amber only for the current page, primary buttons and live state, `--good` only on the connection dot, `--bad` only on errors; headings smaller. Keep focus rings and 44 px targets. `app.tsx` default panel stays `play`; the missions rail stays.
- [ ] **Step 4: Run** `cd app && npm test && npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): six-item nav, a Controls page and the quiet colours`

### Task 11: Box picture, meters, Keys copy

**Files:**
- Modify: `app/src/ui/BoxModel.tsx`, `app/src/ui/LiveBox.tsx`, `app/src/ui/Keys.tsx`, `app/src/ui/Knobs.tsx` and any meter markup in `Sounds.tsx`/`Beat.tsx`, `app/src/styles.css`
- Test: `app/test/boxLayout.test.ts`, new `app/test/keys.test.ts`

**Interfaces:**
- Consumes: Task 9's `renderFrame`, Task 1's section D copy.
- Produces: `BoxModel` draws outlines only (`fill="none"`, 1.5 px strokes, cream on ink) with the OLED inside; meters are a 2 px line plus a text value; `Keys` renders the section D copy.

- [ ] **Step 1: Write failing tests:** `keys.test.ts` asserts the page text contains "the pads on the screen show what the pads do" and each of PLAY, LIVE, STEP, PATTERN, MUTE, SOUND, TEMPO with their SHIFT jobs; `boxLayout.test.ts` still passes unchanged (pad 0 bottom left, `PADS[4].y < PADS[0].y`).
- [ ] **Step 2: Run** `cd app && npx vitest run test/keys.test.ts test/boxLayout.test.ts`. Expected: keys test FAILS.
- [ ] **Step 3: Implement** the outline box, thin meters and the copy. No pixel font outside the OLED canvas: `grep -n "pixel\|JetBrains" app/src/styles.css` shows no pixel face on UI text.
- [ ] **Step 4: Run** `cd app && npm test && npm run build`. Expected: PASS.
- [ ] **Step 5: Look at it:** `cd app && npm run dev`, open http://localhost:5173 in the browser pane, check Play, Controls and Box at 1280 and 768 px wide, and dark OLED legibility. Take a screenshot of each for the PR.
- [ ] **Step 6: Commit** `feat(app): line-drawn box, thin meters and the new Keys copy`

---

### Task 12: Join, check and ship

**Files:**
- Modify: `docs/build-plan.md` (status), `CLAUDE.md` (Architecture bullets: OLED files, View shape, nav)

- [ ] **Step 1: Merge** the firmware and app branches into one PR branch, or open two PRs if the owner prefers.
- [ ] **Step 2: Run both suites:** `python3 -m unittest discover -s firmware/tests -v` and `cd app && npm test && npm run build`. Expected: all green.
- [ ] **Step 3: Rerun** `python3 docs/design/box-screens/compare.py` and `python3 -m unittest discover -s firmware/tests -p "test_pixfont_ts.py" -v`. Expected: match.
- [ ] **Step 4: Update `CLAUDE.md` and `docs/build-plan.md`**, then commit `docs: record the minimal screens in CLAUDE.md and the build plan`.
- [ ] **Step 5: Open the PR(s)** with a prose title and a description that says what changed, why, how it was verified and that `display.py` ran on the board only as far as Task 8 recorded.
