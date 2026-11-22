# Day plan enhancements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the community card, idea sparks, brand-and-pitch mission with a copied pitch prompt, outside-AI log
entries and a "Start from nothing" toolkit to 313 Studio, keeping the original day plan.

**Architecture:** A new optional `brief` object in `project.json` holds the card and pitch lines (app data; the
firmware already keeps unknown keys). The Box page gets the card, sparks, pitch and log-entry sections. Missions 6
and 7 read `brief`, and earned missions stay earned. The toolkit is a project file plus a `my_box.py` in
`firmware/examples/`, using today's box API only, so the engine does not change.

**Tech Stack:** Preact + TypeScript (vitest), CircuitPython engine tested on CPython (unittest).

**Spec:** `docs/superpowers/specs/2026-11-22-day-plan-enhancements-design.md`

## Global Constraints

- Student copy: plain words, sentences under 25 words, says what to do next. No company or product names (the
  lessons test bans e.g. Gemini, Google, Claude). No em or en dashes. The team's AI account is "your team's AI chat".
- Accessibility: real `<button>`/`<input>`/`<label>`, visible focus, 4.5:1 contrast, 44 px targets.
- Guard every storage call (CLAUDE.md).
- No change to `/api/ask`, `app/api/*`, or `docs/box-api.md`. The helper keeps kinds `code | explain | sound | fix`.
- The "one person" field is never put in any prompt.
- Brief text fields capped at 80 characters each.
- Single source of truth: the app imports toolkit files from `firmware/examples/`, never copies them.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. PRs open as drafts; mark ready only
  when all tasks pass (Codex reviews and merges ready PRs).
- Run both suites before calling a task done: `python3 -m unittest discover -s firmware/tests -v` and
  `cd app && npm test && npx tsc --noEmit`.

## Review Focus

1. An old project or imported file with no `brief` (or a damaged one: numbers, nulls, 5,000-character strings)
   must load, show empty fields, and not crash missions or the Box page. Pinned in Task 1.
2. Loading the toolkit after missions 1 to 5 must not turn done missions back to undone. Pinned in Task 2.
3. The pitch prompt must never contain the "one person" field, whatever the other fields hold. (Text a team types
   into the request box is theirs to send.) Pinned in Task 5.
4. Clipboard blocked (permission denied): the prompt is still shown selectable with "Select the text and press
   Ctrl+C". Task 5.
5. Outside-AI entries in an AI log exported by an older app version, or kinds the exporter does not know, must still
   export a readable line. Task 6.

---

### Task 1: The `brief` in the project

**Files:**
- Create: `app/src/project/brief.ts`
- Modify: `app/src/project/types.ts` (add `brief?: Brief`; personality union gains `'toolkit'`)
- Modify: `app/src/project/upgrade.ts` (`upgradeProject` sets `brief: readBrief(project.brief)`)
- Modify: `docs/project-format.md` (row for `brief`; `toolkit` in the personality list)
- Test: `app/test/brief.test.ts`, `firmware/tests/test_project_brief.py`

**Interfaces:**
- Produces: `export interface Brief { community: string; person: string; need: string; picked: boolean;
  pitch: { who: string; problem: string; sound: string } }`, `export const BRIEF_MAX = 80`,
  `export function emptyBrief(): Brief`, `export function readBrief(raw: unknown): Brief` (strings only, trimmed to
  `BRIEF_MAX`, anything else becomes `''`/`false`), `export function briefOf(p: Project): Brief` (returns
  `readBrief(p.brief)`).

- [ ] **Step 1: Write failing tests** in `app/test/brief.test.ts`: `readBrief(undefined)` equals `emptyBrief()`;
  `readBrief({ community: 'x'.repeat(5000), need: 7, picked: 'yes', pitch: null })` gives community length 80,
  need `''`, picked `false`, pitch all `''`; `upgradeProject(starter())` has `brief` equal to `emptyBrief()`.
  In `firmware/tests/test_project_brief.py`: `project.load` of the starter with a full `brief` and
  `personality: "toolkit"` returns no errors, keeps `brief` unchanged and keeps `personality == "toolkit"`.
- [ ] **Step 2: Run** `cd app && npx vitest run test/brief.test.ts` (FAIL: module missing) and
  `python3 -m unittest firmware/tests/test_project_brief.py` (expected PASS already: the firmware keeps unknown keys;
  the test pins it).
- [ ] **Step 3: Implement** `brief.ts` and the `upgradeProject` and type changes. Do not add `brief` to the starter
  `project.json`.
- [ ] **Step 4: Run** both suites. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): a brief in the project for the community card and pitch`.

### Task 2: Missions 6 and 7, and earned missions stay earned

**Files:**
- Modify: `app/src/missions/missions.ts`
- Modify: `app/src/app.tsx` (stored earned list, passed into the rail)
- Modify: `app/src/ui/MissionsRail.tsx` if it calls `doneIds` directly
- Test: `app/test/missions.test.ts`

**Interfaces:**
- Consumes: `briefOf`, `Brief` (Task 1).
- Produces: `export function earnedIds(s: MissionState, earned: number[]): number[]` (union of `doneIds(s)` and
  `earned`, sorted); `nextMission(s, earned?: number[])` skips earned ones. App stores earned ids with
  `useStored<number[]>('missions_earned', () => [])`.

- [ ] **Step 1: Write failing tests:**
  - 6 is not done with a picked starting point and an empty card; done with `picked: true` and community, person,
    need filled; done when the team stays on `beat_machine` (personality unchanged) once `picked` is true. Hint
    names what is missing ("Fill in who it's for on the Box page." / "Pick a starting point on the Box page.").
  - 7 needs everything it needs today **and** `pitch.who`, `pitch.problem`, `pitch.sound` non-empty; hint for missing
    pitch: "Write your three pitch lines on the Box page."
  - `earnedIds(stateWhereOnly1Done, [3, 4])` equals `[1, 3, 4]`; `nextMission(s, [1, 2, 3])` skips to the first
    mission not done and not earned.
- [ ] **Step 2: Run** `npx vitest run test/missions.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Mission 6 title stays "Your product", goal "Fill in who it's for and pick a starting
  point." Mission 7 title "Brand and pitch", goal "Name, pixel logo, three pitch lines and demo lock are set, and
  saved." In `app.tsx`, after computing done ids, add any new ones to the stored earned list.
- [ ] **Step 4: Run** the app suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): missions 6 and 7 read the brief, and earned missions stay earned`.

### Task 3: "Who it's for" and "Your pitch" on the Box page

**Files:**
- Create: `app/src/ui/BriefFields.tsx`
- Modify: `app/src/ui/Box.tsx` (render `BriefFields` above "Starting point"; clicking any starting point card also
  sets `brief.picked = true`)
- Test: `app/test/briefFields.test.ts`

**Interfaces:**
- Consumes: `Brief`, `briefOf`, `BRIEF_MAX` (Task 1).
- Produces: `BriefFields(props: { brief: Brief; onBrief: (b: Brief) => void })`. Box writes with
  `props.onChange('brief', next)` (whole object, since `setPath` needs parents to exist).

- [ ] **Step 1: Write failing test** (render with preact `render` into a div, as `liveBox.test.ts` does): six labeled
  inputs exist ("Who it's for", "One person in it", "What they need", "Who it's for (pitch)", "The problem",
  "What it sounds like"), each with `maxLength` 80; typing in "One person in it" calls `onBrief` with only `person`
  changed. The "One person" hint reads "Describe them. No real names."
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Pitch "who" prefills from `community` only while it is empty.
- [ ] **Step 4: Run** the app suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): the community card and pitch lines on the Box page`.

### Task 4: Idea sparks

**Files:**
- Create: `app/src/ideas/sparks.ts`, `app/src/ui/Sparks.tsx`
- Modify: `app/src/ui/Box.tsx` (render `Sparks` under "Starting point"), `app/public/lessons/make-it-yours.html`
  (one sentence pointing to "Idea sparks on the Box page")
- Test: `app/test/sparks.test.ts`

**Interfaces:**
- Produces: `export interface Spark { name: string; who: string; parts: Part[]; ask: string }`,
  `export type Part = 'pads' | 'beat' | 'knobs' | 'keys' | 'screen' | 'motion' | 'hand' | 'midi' | 'mic' | 'effects'`,
  `export const SPARKS: Spark[]` (the twelve from the spec table, in that order).

- [ ] **Step 1: Write failing tests:** 12 sparks; names unique; every `ask` at most 1,000 characters, at most 3
  sentences, each under 25 words; text passes the same writing rules as `lessons.test.ts` (no dashes, no company names);
  every spark that needs a setting changed first says so in `ask` (shake and swipes are in use on a new box, one
  pattern only), checked for the DJ effects, hype box and beat battle sparks.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the data and a list of cards: name, who, parts as words, the ask with a "Copy this ask"
  button. Picking a spark changes nothing in the project.
- [ ] **Step 4: Run** the app suite (including `lessons.test.ts`). Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): twelve idea sparks on the Box page`.

### Task 5: Pitch prompt for the team's AI chat

**Files:**
- Create: `app/src/ai/pitchPrompt.ts`, `app/src/ui/PitchHelp.tsx`
- Modify: `app/src/ui/Box.tsx`
- Test: `app/test/pitchPrompt.test.ts`

**Interfaces:**
- Consumes: `Brief` (Task 1); `docs/box-api.md?raw` (as `promptPack.ts` imports it).
- Produces: `export function buildPitchPrompt(input: { request: string; brief: Brief; personality: string;
  bootName: string }): string`. `PitchHelp(props: { project: Project; onLog: (e: AiLogEntry) => void })`.

- [ ] **Step 1: Write failing tests:** the prompt contains the request, community, need, the three pitch lines,
  the personality and boot name, the rules text ("up to five name ideas or one tightened draft", "ask one
  question back", "no names of real companies or products"), and the box API page; it does **not** contain
  `brief.person` (use a unique marker string); request text is cut to 1,000 characters.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the builder and the panel: a textarea "What do you want help with?", a "Copy prompt for
  your team's AI chat" button (`navigator.clipboard.writeText`; on failure show the prompt in a read-only textarea
  with "Select the text and press Ctrl+C"), then "Add to the AI log" which opens Task 6's form prefilled with the
  request.
- [ ] **Step 4: Run** the app suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): copy a name and pitch prompt for the team's AI chat`.

### Task 6: AI log entries for outside AI

**Files:**
- Modify: `app/src/ai/promptPack.ts` (`AiLogEntry.kind` adds `'outside'`; optional `kept?: string`)
- Modify: `app/src/ai/aiLog.ts` (`KIND_WORDS.outside = 'Asked their team\'s AI chat'`; outcome line
  `Kept: <kept>` or "Kept nothing."; unknown kinds print "Asked an AI")
- Create: `app/src/ui/LogEntryForm.tsx`; Modify: `app/src/ui/Box.tsx`, `app/src/ui/PanelView.tsx` (pass `onLog` to Box)
- Test: `app/test/aiLog.test.ts` (create if missing)

**Interfaces:**
- Produces: `export function outsideEntry(request: string, kept: string, at?: Date): AiLogEntry` (`accepted` true
  when `kept` is non-empty, `added`/`removed` 0, both strings cut to 1,000).

- [ ] **Step 1: Write failing tests:** `outsideEntry('names?', 'Pulse')` exports a line with "Asked their team's AI
  chat", "Asked: names?", "Kept: Pulse"; it counts in `acceptedCount`; an entry with `kind: 'mystery'` exports
  "Asked an AI" without throwing; empty `kept` gives "Kept nothing." and `accepted` false.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the form on the Box page next to "Export AI log": two labeled fields ("What did you
  ask?", "What did you keep or change?") and an "Add to the AI log" button.
- [ ] **Step 4: Run** the app suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(app): log what teams ask their own AI chat`.

### Task 7: "Start from nothing" toolkit

**Files:**
- Create: `firmware/examples/toolkit.py`, `firmware/examples/toolkit_project.json`
- Modify: `app/src/project/starter.ts` (`STARTING_CODE.toolkit`, `toolkitProject(): Project`),
  `app/src/ui/Box.tsx` (sixth card), `app/src/app.tsx` (`startFromNothing()`), `app/src/ui/PanelView.tsx`
- Test: `firmware/tests/test_toolkit.py`, `app/test/toolkit.test.ts`

**Interfaces:**
- Consumes: `earnedIds` (Task 2) to show the card when 1 to 5 are earned.
- Produces: `toolkitProject(): Project` (clone of the imported JSON, run through `upgradeProject`);
  Box prop `onStartFromNothing: () => void`.

Toolkit project: personality `toolkit`, name "My box", boot text `""`, one sound `tone` (a short plain sine,
pitch 262 Hz) and pads 0 to 15 each a copy named `n1`..`n16` stepping up a major scale from C4, one pattern with all
steps off, fx at defaults with echo off, moves and hand mappings to nothing, demo lock false, logo null.

Toolkit `my_box.py`: short, commented for students, only `import box`: `on_pad` shows `PAD n` (1 to 16),
`on_key` shows the key name, `every(0.1)` shows a knob, tilt or hand value when it moved past a small step
(`TONE 42`, `TILT -0.3`, `HAND 0.7`), `on_shake`/`on_tap` show `SHAKE`/`TAP`.

- [ ] **Step 1: Write failing tests:** firmware: `project.load(toolkit_project.json)` gives no errors; running
  `toolkit.py` through the same harness `test_engine_logic.py` uses for examples (only imports `box`, hooks register,
  a pad hit puts `PAD 1` on the screen fake); app: `toolkitProject()` passes `looksLikeProject` (export it or test
  through `importProject` of an exported file); `STARTING_CODE.toolkit` equals the file; the card is hidden until
  missions 1 to 5 are earned and the text "Opens after mission 5." shows instead.
- [ ] **Step 2: Run** both suites. Expected: FAIL.
- [ ] **Step 3: Implement.** `startFromNothing` asks `confirm('This replaces your project and code on this
  Chromebook. Back to last working still has your code. Export your project first if you want to keep it.')`, then
  sets the project to `toolkitProject()` with `brief` kept and `picked: true`, and loads the toolkit code through the
  same path as "Load the my_box.py for this starting point".
- [ ] **Step 4: Run** both suites, then the pretend box (`python3 firmware/sim/serve.py`) with the toolkit loaded:
  pressing a pad shows `PAD n`.
- [ ] **Step 5: Commit** `feat: start from nothing, a toolkit project and my_box.py`.

### Task 8: Docs, codes and the paper card

**Files:**
- Modify: `docs/spec.md` (missions table rows 6 and 7, kickoff card, sparks, toolkit, 15 teams),
  `docs/build-plan.md` (15 team codes plus 1 spare, 15 boxes plus 1 spare), `app/scripts/team-codes.mjs`
  (default 16 stays: 15 plus a spare; update the comment), `CLAUDE.md` (open question about AI chat accounts is
  settled: the organizers give each team an account; the pitch prompt is copied by the team, nothing new goes to
  `/api/ask`), `docs/lessons.md` (sparks pointer)
- Create: `docs/community-card.md` (printable: the three card fields and the three pitch lines, with the hints)

- [ ] **Step 1:** Make the edits. Every sentence a student sees follows the Global Constraints.
- [ ] **Step 2: Run** both suites and `npm run build`. Expected: PASS, build clean.
- [ ] **Step 3: Commit** `docs: day plan, codes and the community card for the new missions`.
- [ ] **Step 4:** Push, open the PR as a draft, then `gh pr ready` once all eight tasks pass.
