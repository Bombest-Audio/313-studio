# 313 Studio

Software that lets high school teams at D-Hack 2026 program the 313 Box (a handheld beat machine) from Chromebooks.
Two halves in one repo:

- `app/`: a web app / PWA (Vite + TypeScript + Preact + CodeMirror 6) that talks to the box over Web Serial.
- `firmware/CIRCUITPY/`: the "313 engine", CircuitPython code that runs on the box (Waveshare RP2350-Plus).

Read `docs/spec.md` first. The full spec doc and the design canvas are linked from there.

## Commands

```sh
# firmware logic tests (CPython, no hardware)
python3 -m unittest discover -s firmware/tests -v
# pretend box (no hardware): see firmware/sim/README.md
python3 firmware/sim/serve.py

# app
cd app && npm install
npm run dev          # http://localhost:5173 (Chrome only: Web Serial)
npm test             # vitest
npm run build        # typecheck + production build to app/dist
npm run e2e          # real Chrome, no box, Wi-Fi off: all seven missions (after a build)
node e2e/handover.mjs  # stuck code, and work carried from the virtual box to a real one
```

Run both test suites before calling any change done. `.claude/commands/check.md` does all of it.

## Architecture (see docs/)

- On-box controls, screens and the boot animation follow `docs/box-ux.md`. Pads count from the bottom-left (pad 1 is
  `n = 0`). Change that page first, then the code.
- The box screen is one small View (`lib/box/view.py`: label, note, marks, a 16-character pad grid, the step row, an
  optional takeover). `display.py` draws it within a 12 ms send budget, cut into page bands; costs are measured with
  `firmware/tools/bench_screen.py` (`docs/box-ux.md` C). Rerun it after touching `view.py`, `display.py` or `textgrid.py`.
- One USB serial port carries console text, live-link lines (`@313 {json}`) and raw-REPL file saves.
  Protocol: `docs/live-link.md`. Both sides implement it: `lib/box/link.py`, `app/src/serial/link.ts`.
- Simple mode only edits data: `project.json` (`docs/project-format.md`). Advanced mode edits `my_box.py`.
- The box API students use is `lib/box/api.py` + `lib/box/hooks.py`, documented in `docs/box-api.md`. That page
  is also pasted into every AI prompt pack (`app/src/ai/promptPack.ts` imports it), so it must stay short
  and exact. `app/src/errors/friendly.ts` keeps a list of known API names for "Did you mean ...?" hints.
- The virtual box runs the real engine in the page: `firmware/sim/web.py` in Pyodide, in a worker (`app/src/sim/`), behind the
  same `Wire` as a serial port. The build reads its files from `firmware/`. Pyodide is served from our own address.
- Single sources of truth: the app imports the starter `project.json` and `my_box.py` straight from
  `firmware/CIRCUITPY/`, and the cheat sheet from `docs/box-api.md`. Never copy them into `app/`.
- Pins: `firmware/CIRCUITPY/lib/box/pins.py` is a copy of `pins_pocket.py` in the `313-box-breadboard` repo, which is
  checked against the PCB netlist there. Change pins in that repo first, then copy.

## Firmware rules (CircuitPython, not CPython)

- Keep hardware-free logic in pure modules (`project`, `sequencer`, `controls`, `keymodel`, `hooks`, `mapping`, `link`,
  `api`, `view`, `toast`, `bootanim`, `settings`, `pickup`, `moves`, `undo`, `validate`, `rolloff`,
  `audiobudget`, `gcplan`, `loudness`) and test it on CPython. Hardware lives
  only in `hw.py`, `display.py`, `sound.py`, `engine.py`.
- `engine.py` is the main loop and the wiring. A new job gets its own pure module that the engine calls: `settings`
  (read and write a setting by path), `pickup` (knobs), `moves` (tilt, hand distance), `undo`, `bootanim.Player`.
  Key, gesture and app-command handling go through the engine's tables (`_action_table`, `_gesture_table`,
  `_command_table`), one small method each.
- Never name a module in `lib/box` after a `box.*` API object (`knobs`, `pads`, `sounds`, `beat`, `motion`, `hand`,
  `screen`, `midi`, `addons`, `effects`). Importing it would replace the object teams use. `tests/test_engine_parts.py` checks.
- No `typing`, `dataclasses`, `copy`, `asyncio`, `__setattr__` tricks or CPython-only stdlib. f-strings are fine.
- Nothing blocking in the main loop (no `time.sleep`, no long sensor reads). Rate-limit sensors and streaming.
- Team code never crashes the engine: everything from `my_box.py` goes through `hooks.safe_call`.
- Every optional part (sensors, screen, echo) is wrapped so the box still plays if it is missing.
- The hardware modules are untested on the P5 board until bring-up (`.claude/commands/bringup.md`). Say so in
  any summary rather than implying they work.

## App rules

- Chrome on ChromeOS is the only target. Web Serial needs a user click for the first `requestPort()`.
- No student accounts, no analytics, no network call besides loading the app (and its fonts). No server function, no
  API key. AI goes through each team's own AI chat account, set up by the organizers on the day, by copy and paste:
  the Code page ("Get help from your team's AI chat") and the Sounds page build a prompt, the team pastes it into its
  AI chat and pastes the answer back, and the app shows the code block as a diff to accept (or adds the sound
  recipe). `app/src/ai/packText.ts` builds the prompt: the rules, then the student data in fences the data cannot
  close (every project fact is a token from a closed list or a strict pattern), then `docs/box-api.md`.
  `app/src/ai/chatDraft.ts` reads the pasted answer. Copying a prompt adds an AI log entry; accepting marks it used.
  When the clipboard is blocked, the prompt shows in a read-only box to copy by hand.
- Store project settings in localStorage and keep recordings and run history in IndexedDB. Guard every storage call.
- Accessibility: real `<button>`/`<input>`/`<label>`, visible focus, 4.5:1 text contrast, 44 px touch targets.
- `app.tsx` holds the shell and the box messages. Stored state is `state/useStored.ts`, recorded clips are `state/useClips.ts` (logic in `state/clipStore.ts`), the boot animation is
  `state/useBootSplash.ts`, the picture of the box is `ui/live.ts` (plain data and pure functions). The OLED is three
  files: `ui/oledView.ts` (the data), `ui/oledRender.ts` (pixels), `ui/Oled.tsx` (the component).
- Six pages in the menu (`ui/PanelView.tsx`): Play, Sounds, Beat, Controls, Code, Box. Controls (`ui/Controls.tsx`)
  holds the nine parts of the box behind one switcher. Mission hints name pages as "on the Box page" and sections as
  "in Controls, then Screen"; `test/missions.test.ts` checks they exist.
- Look: quiet. Hairlines, not filled cards; amber only for the current page, the main button and what is live;
  `--good` only on the connection dot, `--bad` only on errors. The box picture is line-drawn (`ui/BoxModel.tsx`). Tokens
  are in `app/src/styles.css` (ink #14171C, cream #F2F0EA, amber #F2A93B, Oswald headings, Public Sans body,
  JetBrains Mono code). Design: `docs/superpowers/specs/2026-11-17-minimal-ui-design.md`.

## Writing for students (all UI copy, errors, docs/box-api.md)

- Readers are 14-18, many new to code. Plain words, sentences under 25 words, say what to do next.
- Error messages: what went wrong, on which line, and the likely fix. No stack-trace jargon in the main message.
- D-Hack-facing material never mentions Bombest or any company name. Original designs only.

## Status and plan

`docs/build-plan.md` has the weekly gates (Nov 15: works on a fleet Chromebook; Nov 22: missions 1-5 end to end;
freeze Dec 3; event Dec 5). Web address: `bom.best/313-studio` (`cloudflare/README.md`), which passes to the Vercel deploy; keep every address in `app/` relative. Chromebook admin policy must allow it. Settled: the organizers give each
team its own AI chat account on the day. Every AI prompt (code, sound, pitch) is copied by the team into it. Settled on the first board: the OLED is an SH1106 (`colstart=2`), and the RP2350-Plus
build has `audiodelays`, `audiofilters`, `synthio` and `ulab`.
