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
| `detective.html` | How the bug was found: two wrong guesses and a fix that did not survive | The measurement at each step, as bars |
| `make-it-yours.html` | Working with an AI helper, and 20 project ideas (whole-product ideas are the twelve idea sparks on the Box page, `app/src/ideas/sparks.ts`) | The ask, read, run, break, keep loop; an ask builder |

## Rules for these pages

- Every number comes from a measurement on the box (`docs/research-phase1.md`, `docs/research-phase2.md`, issue 23).
  When the box changes, change the page.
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
