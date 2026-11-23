# The lessons (313 Box Lab)

Animated lessons for students, served by the app at `/lessons/` (files in `app/public/lessons/`). They follow a real
bug on the first box, the pops in the beat, from the pad to the speaker, and end with a menu of things to build with
the AI helper.

| Page | What it teaches | What moves |
|---|---|---|
| `index.html` | The story and the three layers: hardware, firmware, your code | A wave that sticks and pops, with the fix on or off |
| `path.html` | The seven stops between a pad hit and the speaker | A hit travelling the path; a kick drum recipe you can change and hear |
| `pops.html` | Why the beat popped: the sound ran dry during one long job | Two blocks of sound, one processor, in slow motion |
| `memory.html` | Garbage collection: how often, how long, and why one long list doubles it | Memory filling with trash and being cleaned, once or twice over |
| `timing.html` | Why big blocks make the beat uneven | Notes waiting for the next block; you can hear the result |
| `four-ways.html` | Four ways to turn numbers into sound | The same wave made four ways, each playable |
| `beat-grid.html` | A beat is a grid of 16 steps; tempo, step length and swing as the box times them (mission 3) | A playhead over a grid you can change, with drums you hear, and one bar on a time line |
| `mapping.html` | A mapping: this input moves that setting between two values (mission 4) | A knob and a tilt moving brightness or pitch along a line, with a short sound |
| `detective.html` | How the bug was found: two wrong guesses and a fix that did not survive | The measurement at each step, as bars |
| `hooks.html` | Hooks: the main loop runs your code when something happens, and a crash pauses only that hook (mission 5) | A dot going round the loop, events dropping in, the hook and its lines lighting up |
| `make-it-yours.html` | Working with an AI helper, and 20 project ideas (whole-product ideas are the twelve idea sparks on the Box page, `app/src/ideas/sparks.ts`) | The ask, read, run, break, keep loop; an ask builder |

## The slides for the day (`app/public/lessons/decks/`)

Slide decks Thomas teaches from on the day, planned in `docs/day-lessons-plan.md`. Each is one HTML page built on
`deck-stage.js` (1920 x 1080 slides that scale to any screen; arrow keys or taps to move; N shows the teacher's notes;
F for full screen; print gives one page per slide) and `deck.css` (the app's look). Images are in `img/`
(`img/README.md`). An editable copy lives in the Claude Design project "313 Studio day lessons".

| Deck | When | Missions | Opens |
|---|---|---|---|
| `kickoff.html` | Kickoff | | the community card |
| `workshop-1.html` | 11:00 | 1, 2 | `path.html`, `four-ways.html` |
| `workshop-2.html` | Workshop 2 | 3, 4 | `beat-grid.html`, `mapping.html` |
| `workshop-3.html` | Workshop 3 | 5 | `hooks.html`, `make-it-yours.html` |
| `sprint.html` | 2:00 | 6 | idea sparks, starting points |
| `pitch.html` | Before 5:30 | 7 | the pitch prompt, the AI log |
| `audio-loop.html` | Optional, one hour | | `pops.html`, `memory.html`, `timing.html`, `shorter-cleanup.html` |

Every slide has a label and teacher notes; `app/test/lessons.test.ts` checks that, the writing rules, the links to
animation pages and the images.

## Rules for these pages

- Every number comes from a measurement on the box (`docs/research-phase1.md`, `docs/research-phase2.md`, issue 23)
  or from the firmware (`beat-grid.html` follows `sequencer.py`, `mapping.html` follows `mapping.py`, `hooks.html`
  follows `hooks.py` and the order of `Engine.tick`). When the box changes, change the page.
- Each animation is a small model in plain JavaScript at the top of the page's script, with no page code in it, so it
  can be run and checked on its own.
- No build step and no libraries: one shared `lesson.css` and `lesson.js`. To add a page, add it to `LESSONS` in
  `lesson.js` and to the list in `app/test/lessons.test.ts`.
- Written for ages 14 to 18: plain words, short sentences, no company names, no em or en dashes. The test checks the
  last two.
- Every project idea in `make-it-yours.html` must only need what `docs/box-api.md` offers, and must say so when it needs a setting changed
  first (a new box already uses shake and swipes, and has one pattern).
- The pages describe the box and the app as they are on `main`. The box uses 46 ms audio blocks (`hw.py`); the Code page has an AI
  panel with "Explain the selected lines", "Accept changes" and "Back to last working".
