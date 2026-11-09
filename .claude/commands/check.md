---
description: Run every check (engine tests, CircuitPython syntax, app typecheck, tests, build)
---
Run these from the repo root and report pass/fail for each, with the first error if any failed:

1. `python3 -m unittest discover -s firmware/tests -v`
2. `python3 -m py_compile firmware/CIRCUITPY/*.py firmware/CIRCUITPY/lib/box/*.py`
3. `cd app && npm run typecheck`
4. `cd app && npm test`
5. `cd app && npm run build`

Then check the single sources of truth still line up and flag anything that drifted:
- every hook and object in `firmware/CIRCUITPY/lib/box/api.py` / `hooks.py` appears in `docs/box-api.md`
- the names in `app/src/errors/friendly.ts` `KNOWN` match `api.py` and `sequencer.py`
- fields in `app/src/project/types.ts` match `lib/box/project.py` and `docs/project-format.md`
