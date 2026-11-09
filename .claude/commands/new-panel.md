---
description: Add or extend a simple-mode panel end to end (box data, engine, app, docs, tests)
argument-hint: <panel name and what it should let students change>
---
Add the simple-mode panel described here: $ARGUMENTS

Work through every layer so the panel works on the box, in the virtual box and in "Show the code":

1. **Data**: add the fields to `firmware/CIRCUITPY/project.json` (starter values), defaults and range checks in
   `lib/box/project.py` (`DEFAULT_SECTIONS` / `normalize`), and `docs/project-format.md`.
2. **Engine**: apply the setting in `engine.py` (and `mapping.py` if it is a knob/sensor target or action). Live
   edits arrive as `{"set": path, "v": value}`; make sure `project.set_path` accepts the path.
3. **App types**: `app/src/project/types.ts`.
4. **UI**: a component in `app/src/ui/`, added to the nav in `app/src/app.tsx`. Real form controls with labels,
   44 px targets, copy written for 14-18 year olds. Include the "Show the code" view of what it writes.
   Match the design canvas "313 Studio screens" and the tokens in `styles.css`.
5. **Virtual box**: if it changes sound, mirror it in `app/src/audio/virtualBox.ts` (`planVoices`).
6. **Box API**: if teams should reach it from `my_box.py`, add it to `api.py`, `docs/box-api.md` and the `KNOWN`
   list in `app/src/errors/friendly.ts`.
7. **Tests**: CPython tests in `firmware/tests/` for the data and logic, vitest in `app/test/` for pure helpers.
8. Run `/check`.
