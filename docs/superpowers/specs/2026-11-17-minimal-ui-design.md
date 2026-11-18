# Minimal UI for the 313 Box and 313 Studio

Date: 2026-11-17. Status: approved. The owner handed the remaining calls to Claude on Nov 17 ("you make sensible
decisions to finish this"); those calls are marked "(Claude's call.)".

## Intent

The owner loves the boot splash and nothing else on the box. The other screens are informative but too busy and
cramped for a 128x64 1-bit OLED. Today's play screen packs eight regions into the screen: mode chip, status, flags,
transport icon, big line, 4x4 pad map, four text lines and a 16-step strip.

This redesign carries the splash's language into every box screen and into the web app. The splash shows one idea at
a time, with a few big shapes, lots of black, and motion doing the talking.

**What a student must read at a glance (owner's words):** "the beat: which step is playing and what's hitting."
Everything else is secondary. It appears only while a student touches the control that changes it, or leaves the
screen.

## Goals

- The box's home screen shows the beat and nothing else: which step is playing and which pads are hitting.
- One shape, the 4x4 pad grid, is the hero of every box screen. Only its meaning changes from mode to mode.
- Exact values (knob settings, BPM, messages, errors) appear briefly as a full-screen takeover, then fade back to the
  grid.
- The splash's parts are reused everywhere: its step row (outlined, solid, flat line) and its Bayer dither.
- The web app gets the same calm look ("quiet" direction): fewer nav items, hairlines instead of cards, one accent,
  a line-drawn box picture.

## Non-goals

- The control map (`docs/box-ux.md` section A) does not change. Every key, SHIFT job, hold-or-tap rule, the knob
  layers and the demo-lock table stay as they are. This is a screen and look redesign, not a controls redesign.
- The boot animation from 0 to 2000 ms does not change.
- No new box features, sounds or DSP.
- The app's structure stays (the same pages' content, the same box messages). Pages are merged and restyled, not
  rewritten.

## Anti-goals (a failure even if it works)

- Any text that stays on the home screen while the beat plays.
- A screen update that blows the 12 ms refresh budget while the beat plays, so the beat stutters.
- A student who can't tell which mode the box is in.
- An app that still reads as a dashboard of 14 panels.

## Constraints

- **Freeze Dec 3** (16 days from today), event Dec 5. Hardware time on the box must be left before the freeze.
- **Screen cost** (`docs/box-ux.md` section C): about 0.2 ms per TileGrid area plus 0.042 ms per page-column
  (8-row page by 1 column). A full screen is about 45 ms. While playing, each refresh must stay under 12 ms
  (`REFRESH_BUDGET_MS`). A step at 180 BPM is 83 ms.
- **SH1106 pages:** 8-row pages, so shapes that straddle pages cost more.
- **CircuitPython rules** in `CLAUDE.md`: pure, CPython-tested logic in `view.py` and friends; hardware only in
  `display.py`; nothing blocking in the main loop.
- **App rules** in `CLAUDE.md`: Chrome on ChromeOS, real buttons and labels, visible focus, 4.5:1 text contrast,
  44 px touch targets. Single sources of truth stay single (`docs/box-api.md`, starter `project.json`, `my_box.py`).
- **Students are 14 to 18.** Plain words, no company names in D-Hack-facing material.
- **The screen path after the clean-architecture merge (b94d25c):** engine `_view_state` goes to `view.build`, then
  to `display.show` / `_send`, with a separate `_send_boot()` path for the splash frames. New screens go through
  `view.py`, never around it. On the app side, `Box.tsx` and `PanelView.tsx` carry the export flow (`onExport`
  returns `string | null`, and Box shows an export note), and `app.tsx` handles `ack` and `project` messages. The
  restyle must keep these working.
- The current screens are built, merged and tested (`view.py`, `display.py`, `softscreen.py`, `toast.py`,
  `app/src/ui/oledView.ts`, `oledRender.ts`). This replaces them.

## Approaches

Three decisions were made with the owner, each from options shown as live 128x64 mockups.

**Beat screen.** Options were:
- A, "word and steps": the loudest hit as one big word, the splash rule and step row.
- B, "pad mirror": the 16 pads laid out like the real ones. Hits flash and dither out, with the step row below and
  no words.
- C, "lanes": a drum-machine grid with an inverted playhead column.

**Picked: B.** What's hitting maps straight to the student's fingers, with nothing to read. A reads one sound at a
time. C is the busiest and caps at about 4 lanes.

**Scope.** Options were box screens only (app picture follows for free, app look after the freeze) or box plus a full
app restyle now. **Picked: box plus app restyle now**, at the owner's call, accepting about double the work before
the freeze.

**App look.** Options were:
- A, "quiet": today's layout cleaned up, nav cut to 5, hairlines, a line-drawn box, thin meters.
- B, "box on a stage": screen and pads as the page, a bottom tab bar, meters removed.
- C, "screen is the app": pixel-font labels and a 1-bit look everywhere.

**Picked: A**, the owner's call over my B recommendation. It is the smallest change for students and the lowest
freeze risk.

**How to build.** Options were:
1. Spec and mock first, then two parallel build tracks.
2. Build straight away, box then app, no mock.
3. Keep today's View data and only change the drawing.

**Picked: 1.** Option 2 designs the hard states (errors, save, demo lock) in code, which is how the current screens
got cramped, and nothing runs in parallel. Option 3 can't hold the takeover or side labels without changing the View
anyway.

## Box design

### Layout (128x64)

```
x: 0          37                  91          127
   +-----------+------------------+-----------+   y0
   |           |  []  []  []  []  |           |
   |   left    |  []  []  []  []  |   right   |
   |   strip   |  []  []  []  []  |   strip   |
   |           |  []  []  []  []  |           |
   +-----------+------------------+-----------+   y53
   |  []_[]_[]_[]_ ...   step row  ...        |   y58-63
   +------------------------------------------+
```

- **Pad grid:** 16 tiles of 12x12 at a 14 px pitch, top-left at x37, y0. Pad 1 (`n = 0`) is bottom left, as on the
  box: pad n at x = 37 + 14(n % 4), y = 14(3 - n // 4).
- **Step row:** 16 cells at x = 1 + 8k, y58, the splash's step art:
  - The playhead is a solid 6x6.
  - A step where any sound in the current pattern plays is a 6x6 outline.
  - An empty step is a 6x1 line at y63.
  - The row shows all sounds in the current pattern, in every mode.
  - While stopped, there is no solid playhead.
- **Left strip** (x0 to 36): the mode label, F57, at most 6 characters. Empty on the home screen.
- **Right strip** (x92 to 127): small state marks only, see "Marks" below. Empty most of the time.
- **Dropped from today's screen:** the chip, the status line (pattern and BPM), the transport icon, the big line,
  lines A to D and the rule.
  - Playing is shown by the moving playhead.
  - Pattern and BPM appear in PATTERN and TEMPO and as takeovers.

### The grid in each mode

Each tile is 12x12. "Dot" is a 2x2 dot in the centre, "outline" is a 1 px outline, "solid" is filled.

| Mode | Grid |
|---|---|
| HOME (and LIVE, DEMO) | Dot = pad has a sound. Nothing = empty pad. Outline around the dot = the selected sound. Small 5x5 X = muted. A pad whose sound fires is solid for its step, then dithers out (see Motion). |
| SOUND | Solid = selected. Outline = other pads with a sound. Nothing = empty. |
| PATTERN | Solid = current pattern. Outline = other patterns. Plus = next free (new pattern). Nothing = beyond. A queued pattern blinks until the bar ends. |
| TEMPO | Bottom row = quarter-note counter (solid = current beat while playing, or taps so far while stopped). Upper 12 tiles: nothing. |
| STEP | The 16 steps of the selected sound. Solid = on, outline = off. Playhead: an on step gets a 4x4 hole, an off step gets a 4x4 centre. |
| MUTE | X = muted. Outline = on. Nothing = empty. |

### Labels and marks

- **Left strip, mode label:**
  - A latched mode is an inverted label (white tile, black text).
  - A held mode is plain text.
  - The labels are `SOUND`, `PAT 2`, `120BPM`, `STEP`, `MUTE`. TEMPO's label is the current BPM, so the BPM is
    always visible in TEMPO mode, the way PATTERN's label carries the pattern number. (Claude's call.)
- **Left strip, other states:**
  - `LIVE` while LIVE is held and stopped.
  - `REC` (inverted) while LIVE records.
  - `DEMO` while locked.
  - `MIC` while the mic records.
- **Right strip, marks** (F57, stacked from y0):
  - An inverted `S` while SHIFT is held.
  - `!` while a team hook is paused after an error.
  - Nothing else.

### Takeover (replaces the big line, the info lines and all toasts)

A takeover replaces the grid and side strips with one message. The step row stays, so the beat is still visible.

```
          T O N E            <- label, F57, centred, y8
         2 4 0 0             <- value, F57B scale 3, centred, y20
                             <- (arrow < or > beside the value until a knob catches)
 []_[]_[]_[]_ ... step row
```

- **Shown for:**
  - Knob turns: label plus value, until 1000 ms after the last move.
  - Every toast in `docs/box-ux.md` B7 except the in-mode tap replies (see the note line below), keeping its
    priority, time and replace rules. For example `SAVED`, `UNDO`, `RESET KICK`, `LOCKED`, `ERR L12`.
  - Team text from `box.screen.text` and `box.screen.number`, with no label line.
  - Save hold: the label `SAVE` and a fill bar growing under it for 500 ms.
- **Styles:**
  - Errors (priority 3) are inverted: a white band with black text.
  - `SAVED` keeps its glitch frame.
- **Exit:** when a takeover ends, the grid comes back. While stopped it dithers out; while playing it wipes out in bands (see Cost).
- **Uncaught knob:** the takeover shows the current value with `<` or `>` beside it until the knob catches. This
  replaces the arrows on lines B to D.
- **Owner's call:** losing the grid for about a second during a knob turn is fine. The pads keep sounding, and the
  step row keeps moving.

### Motion

- **Pad hits:**
  - A pad that fires is solid on its step.
  - It then fades through Bayer levels 4, 8 and 12 within the step, or as many of those frames as the budget allows.
  - Fade frames are the first thing dropped under budget. A hit with no fade frames is a one-step flash, which is
    fine.
- **Takeover in and out:**
  - While stopped, it comes in as a hard cut and leaves with a dither out.
  - While playing, it comes in and leaves as a top-down band wipe over a few refreshes (see Cost).
- **Other changes:** mode changes and grid meaning changes are hard cuts.

### SHIFT

- SHIFT shows the `S` mark.
- SHIFT knob turns show takeovers labelled `PITCH`, `LEVEL` and `VOL`.
- **The on-box help sheet is dropped.** It is five lines of text, and it was first on the freeze cut list. Its job
  moves to the app's Keys section, which already lists every SHIFT job.

### Boot and hand-off

- **Unchanged:**
  - 0 to 2000 ms (the approved animation).
  - The team card (2200 to 3600 ms).
- **Changed:**
  - The rule drop now lands as the splash step row at y58, and the grid dithers in above it.
  - The chip glitch-in is gone, because there is no chip.

### `play_view` (project setting)

- Every value shows the home grid. The key stays in `project.json` so old projects load unchanged.
- The app's picker for it is removed. `docs/project-format.md` says the key is kept for old projects and ignored.
- (Claude's call: `bpm` and `message` would keep text on the home screen, which is an anti-goal.)

### Replies to pad taps inside a mode (the "note" line)

- Replies caused by a pad tap inside a mode do not take over. They show for 1000 ms in the left strip, on a second
  line under the mode label (F57, at most 6 characters), and the grid stays visible.
- These are: the sound name on a SOUND pick or SHIFT+pad (`SNARE`, cut to 6), `OFF` / `ON` in MUTE, `TAP 2`
  and the like in TEMPO (the label already shows the BPM), `NEW P4` / `NO P9` / `CHAIN` in PATTERN, and `EMPTY` for an
  empty pad.
- Everything else in the old toast table (knobs, save, errors, undo, resets, gestures, `LOCKED`, `+6 HITS`, mic,
  team text) is a takeover.
- (Claude's call: a takeover after every tap would hide the grid being edited.)

### Cost (estimates from the section C model, to be benched on day 1)

| Event | Writes | Estimate |
|---|---|---|
| Step tick, home | up to 4 pad tiles (a 12x12 tile spans 2 or 3 pages: about 1.7 ms each) + 2 row cells (0.45 each) | 1-8 ms |
| Pad fade frame | the tiles that are fading, in a refresh between steps | up to 7 ms |
| Mode change | label (about 2 ms) + up to 16 grid tiles (about 27 ms) | 3 refreshes, about 10 ms each |
| Takeover in or out | the area x0-127, y0-55 (7 pages x 128 columns, about 38 ms) | while playing: a top-down band wipe over 4 refreshes; while stopped: at once |
| Takeover value change (knob turn) | only the changed digits (F57B scale 3, 18 x 21 px each, about 2.5 ms per digit) | 3-8 ms |
| Takeover dither out | the full area per Bayer level | while stopped only; while playing the band wipe replaces it |

- The takeover is the expensive case. It is the same size of job as today's help sheet (3 bands of about 11 ms),
  which was already accepted.
- If the day-1 bench shows the wipe is too slow at 120 BPM (4 steps is 500 ms), the fallback is to keep the side
  strips and grid outside the takeover and draw the value over the grid area only (x37-90). That costs about 16 ms, so
  2 refreshes.
- The grid's 14 px pitch is not page-aligned. If page alignment saves real time on the bench, the builder may move the
  grid to page-aligned rows, as long as pad 1 stays bottom left and the step row stays at y58.

## App design (direction A, "quiet")

- **Nav goes from 14 items to 6:** Play, Sounds, Beat, Controls, Code, Box.
  - Controls holds today's Pads, Knobs, Keys, Moves, Hand, Effects, Screen, MIDI and Add-ons panels as sections on one
    page, with an in-page switcher.
  - Box stays because mission 6's hint points to it.
  - The missions rail stays at the bottom of the nav.
- **Surfaces:** no filled cards. Sections are separated by hairlines (`--line`). Panels sit on `--ink`.
- **Colour:**
  - Ink, cream and one accent, amber, for the current page, primary buttons and live state.
  - `--good` survives only as the connection dot.
  - `--bad` survives only for errors, for contrast and meaning.
  - `--blue` goes.
- **Box picture (`BoxModel.tsx`):** line-drawn, with outline strokes and no fills. The OLED inside it renders the new
  View.
- **Meters:** thin 2 px lines with the value in text beside them.
- **Type:**
  - Oswald headings, smaller than today.
  - Public Sans body.
  - JetBrains Mono for code.
  - No pixel font in the app outside the OLED picture.
- **Copy:** the Keys section (spec D) is updated for the new screen. "The screen always says what the pads do"
  becomes "the pads on the screen show what the pads do". The SHIFT help text gains the full SHIFT list from the
  dropped help sheet.
- **Accessibility rules are unchanged** (44 px targets, focus rings, 4.5:1 contrast).

## Process

1. **Spec.** Rewrite `docs/box-ux.md` section B (screens), B10 (states) and C (cost) to this design. Update section D
   (Keys copy).
2. **Mock.** `docs/design/box-screens/` (renderer, `compare.py`, `shots.js`) exists only on the unmerged
   `docs/box-screens-design` branch (PR #3). Bring those commits into `docs/minimal-ui` by cherry-pick, keeping
   their history, then replace the tiles with every box state of the new design. PR #3 is closed or merged by the
   owner. Rerun `compare.py` against the new firmware later. The owner signs off. Target: mock signed off by
   Nov 20. (Claude's call.)
3. **Build, two parallel tracks** with disjoint files:
   - **Firmware:** `view.py` (new View), `display.py`, `softscreen.py`, `toast.py` (takeover in place of the big line),
     `bootanim.py` (hand-off end state), `sim/fake_display.py`, and the screen tests.
   - **App:** `styles.css`, `PanelView.tsx` and the nav, the Controls page, `BoxModel.tsx`, `oledView.ts` and
     `oledRender.ts` (new View), Keys copy, and app tests.
   - **Shared contract:** the View shape is fixed in step 1, before either track starts.
   - Each track runs as its own Claude session, so the tracks really run in parallel. Work that doesn't depend on
     the mock's look (the View shape in `view.py`, the app's nav merge into Controls) may start once this doc is
     approved. Drawing code waits for the mock sign-off. (Claude's call.)
4. **Box.** Bench the costs on day 1 with `lessons/01_screen/probe_screen.py`. Copy to the box and check
   refresh times at 180 BPM.

## Left to the builder

- The exact View dict keys and tile codes. The shape is: mode label and its style, marks, 16 grid codes, 16 row flags,
  and the takeover (label, value, arrow, style, bar) or none.
- The TileGrid structure in `display.py`: page-aligned groups, the takeover layer, and how the dither overlay is reused.
- Exact fade timing within a step, and how `plan()` orders writes under the budget.
- Pixel nudges inside the layout above, as long as the grid and step row positions hold.
- Test names and coverage, mirroring today's `test_view`, `test_toast` and screen timing tests.
