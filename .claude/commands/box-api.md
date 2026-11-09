---
description: Change the box API that teams use in my_box.py (keeps code, docs, Gemini cheat sheet and errors in step)
argument-hint: <what to add or change>
---
Change the box API: $ARGUMENTS

The API is what students and Gemini write code against, so every change touches four places together:

1. Code: `firmware/CIRCUITPY/lib/box/api.py`, `hooks.py` or `sequencer.py` (exports in `lib/box/__init__.py`).
   Works without an engine bound (tests import `my_box.py` with no hardware). CircuitPython-safe: properties, not
   `__setattr__`.
2. `docs/box-api.md`: the student page and Gemini cheat sheet. Keep it one page; exact names, units and ranges.
3. `app/src/errors/friendly.ts`: add names to `KNOWN` so typos get "Did you mean ...?".
4. Tests: `firmware/tests/` (behaviour) and `app/test/` if the pack or error text changes.

Then run `/check`. Don't rename or remove anything students may already use without asking me first.
