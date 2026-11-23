# Day-of lessons: plan

What Thomas teaches at D-Hack 2026 (Sat Dec 5, theme M.I.C.: Music Impact Community), as slides plus animations.
The day follows `docs/spec.md` and `docs/superpowers/specs/2026-11-22-day-plan-enhancements-design.md`: seven
missions, the community card at kickoff, idea sparks and "Start from nothing" at the 2:00 sprint, brand and pitch
before the 5:30 freeze.

## Rules (all decks, pages and images)

- Readers are 14 to 18, many new to code. Plain words, sentences under 25 words, one idea per slide.
- No company or product names anywhere students see (no AI product, chip maker or app brand). The team's AI account
  is "your team's AI chat". The built-in one is "the helper".
- No em or en dashes. Original designs only.
- Every number on a slide comes from the box or the repo (`docs/research-*.md`, `docs/box-api.md`, `docs/box-ux.md`).
- Slide text at least 24 px at 1920 x 1080. One message per slide; the teacher talks, the slide shows.

## The look

Matches the app (`app/src/styles.css`): ink `#14171C` background, cream `#F2F0EA` text, amber `#F2A93B` as the one
accent. Oswald for headings (uppercase, tight), Public Sans for body, JetBrains Mono for code and box screen text.
Images: two-colour risograph prints, amber and ink on cream paper, grainy, slightly misregistered. Flat shapes, no
text in the image, no logos, no real people's faces (silhouettes or hands are fine). Detroit is a feeling, not a
landmark.

## Decks (Claude Design project "313 Studio day lessons", deck-stage, 1920 x 1080)

| # | Deck | When | Slides (about) | Animations it opens |
|---|---|---|---|---|
| 0 | Kickoff: Music Impact Community | Kickoff | 12 | `index.html` |
| 1 | Workshop 1: Plug in, make a sound | 11:00 | 14 | `path.html`, `four-ways.html` |
| 2 | Workshop 2: Your beat, make it move | after W1 | 14 | `beat-grid.html` (new), `mapping.html` (new) |
| 3 | Workshop 3: Build with AI | after W2 | 14 | `hooks.html` (new), `make-it-yours.html` |
| 4 | Sprint: your product | 2:00 | 10 | Box page sparks, toolkit |
| 5 | Brand and pitch | before 5:30 | 10 | |
| 6 | Advanced: the audio loop and buffers (1 hour, optional) | open slot | 16 | `pops.html`, `memory.html`, `timing.html`, `shorter-cleanup.html` |

### 0. Kickoff
1. Title: 313 Studio. Your box, your sound, your community.
2. The theme: Music Impact Community. You build a music product for people you care about.
3. Meet the box: 16 pads, 6 keys, 3 knobs, a screen, a speaker, a USB-C cable. (image: the box, risograph)
4. Meet the app: Chrome on your Chromebook talks to the box over the cable.
5. The day: kickoff, three workshops, 2:00 sprint, 3:30 add-ons, 5:30 freeze, demos. (timeline)
6. Seven missions, ticked off by the app itself. (list)
7. Teams: 3 or 4, every role touches the box.
8. The community card: who it's for, one person (described, no real names), what they need. 10 minutes. Now.
9. AI today: the helper in the app, and your team's AI chat. You stay in charge: ask, read, run, keep or change.
10. The AI log counts: judges give 15% to how you used AI. Log what you kept.
11. Rules of the room: no real names in prompts, be kind to the hardware, ask a mentor.
12. Go: open the app, plug in, press a pad.

### 1. Workshop 1 (missions 1 and 2)
Plug in (Connect, pick "313 Box"), press all 16 pads (mission 1, pad numbering from bottom-left), what a sound is
(a recipe: wave, pitch, drop, decay), the path from pad to speaker (`path.html`), make a sound on the Sounds page,
put it on a pad, Save to box (mission 2), record a sound with the Chromebook mic, four ways to make sound
(`four-ways.html`), check: mission 1 and 2 ticked.

### 2. Workshop 2 (missions 3 and 4)
A beat is a grid: 16 steps, one row per sound (`beat-grid.html`), tempo and swing, STEP mode on the box, patterns and
chains, mission 3 (8 or more steps in a pattern you changed), knobs and sensors change sounds: a mapping is
"this input moves that setting between these two values" (`mapping.html`), tilt and hand, mission 4.

### 3. Workshop 3 (mission 5)
Your code is `my_box.py`. Hooks: "when this happens, run my code" (`hooks.html`), the box API in one slide
(`docs/box-api.md`), the helper: ask, read the diff, run, keep or go back, errors say the line and the fix, the AI log,
mission 5 (your hook runs and you used an AI answer), menu of ideas (`make-it-yours.html`).

### 4. Sprint (mission 6)
Read your card again, idea sparks (twelve products), starting points (beat machine, pocket synth, MIDI controller,
rhythm game, add-ons, start from nothing after mission 5), plan in three steps, 3:30 add-on sensors, mission 6.

### 5. Brand and pitch (mission 7)
A name on the boot screen, a 32 x 32 pixel logo, demo lock, the three pitch lines (who, problem, sound), help from
your team's AI chat (the copied prompt), a 60 second pitch, demo tips, mission 7, judging.

### 6. Advanced: the audio loop and buffers
From `docs/workshop-audio-loop-notes.md`: hear it, the model (two blocks, one refill, one long job), measure it, the
traps (the stopwatch that makes garbage), decide (pick a block size and defend it). Uses the four animation pages.

## New animation pages (`app/public/lessons/`, same rules as `docs/lessons.md`)

- `beat-grid.html`: a 16-step grid with a playhead; tempo and swing sliders change the timing you see and hear;
  click cells to toggle; shows step length in ms (60000 / BPM / 4).
- `mapping.html`: a knob (or a tilt) and a sound setting; min and max handles; the mapping line; turning the knob
  moves the setting; plays the sound as it changes. Mirrors `box.knobs.*` and the Controls page mappings.
- `hooks.html`: the main loop as a circle (inputs, beat, timers, screen); events drop in ("pad 5 pressed"); the
  matching hook lights and runs your code; a crash pauses only that hook (`hooks.safe_call`), the beat keeps going.

## Images (Higgsfield, risograph style above; saved to `app/public/lessons/img/`, webp, under 200 KB each)

Kickoff hero (hands on a beat box, city skyline silhouette), the box (a handheld beat machine with 16 pads, 3 knobs,
a small screen), community (a block party in silhouette), workshop 1 (a sound wave becoming a drum), workshop 2
(a grid of lit steps like windows), workshop 3 (a loop of arrows and a spark), sprint (many small products on a
table), pitch (a microphone and a small stage), advanced (two buckets passing water). The box image must not copy any
real product.

## Where things live

- Decks: Claude Design project (editable), plus a copy in `app/public/lessons/decks/` so the PWA serves them offline
  on the day (the Claude Design tools stop on Dec 14, 2026).
- `docs/lessons.md` lists every deck and page. `app/test/lessons.test.ts` checks the writing rules on all of them.
