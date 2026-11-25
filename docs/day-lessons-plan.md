# Day-of lessons: plan

These slides and animations support the [facilitator schedule](lessons.md) for D-Hack 2026 on December 5.
The day follows `docs/spec.md` and `docs/superpowers/specs/2026-11-22-day-plan-enhancements-design.md`: seven
missions, the community card at kickoff, idea sparks and "Start from nothing" at the 2:00 sprint, brand and pitch
at 5:15, freeze at 5:30.

The workshop lead may never have used the box, and the builder may not be there. So each deck has a short core path that
fits its slot, every core slide has a full script in its notes, and the rest sits after an Extra divider. The notes
format and the timer are described in [lessons.md](lessons.md). Event facts: no mic, motion or hand parts, no plug-in
extras, no power switch (USB turns the box on). There may be 0 to 16 real boxes, and every mission works on the
virtual box.

## Rules (all decks, pages and images)

- Readers are 14 to 18, many new to code. Plain words, sentences under 25 words, one idea per slide.
- No company or product names anywhere students see (no AI product, chip maker or app brand). The team's AI account
  is "your team's AI chat". The app has no AI of its own: it makes the prompt, the team copies it into its AI chat,
  pastes the answer back, sees the changes, and accepts them or not.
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

| # | Deck | Slot | Core slides | Core path |
|---|---|---|---|---|
| 0 | Kickoff: Music Impact Community | 9:30, 10 min | 4 | Welcome, four leads, community card, hear three boxes and circle one |
| 1 | Hardware: Connect and sound | 11:30, 25 min | 7 | Plug in or virtual box and 16 pads, pick your box, make a sound, put it on a pad, save, test |
| 2 | Hardware: Beat and knob | 11:55, 20 min | 7 | A beat is a grid, change it, a mapping, give knob 2 a new job, save |
| 3 | Hardware: Code | 12:15, 20 min | 8 | Read the starter code, a small ask, copy, paste back, accept and run, errors |
| 4 | Sprint: your product | 2:00, 10 min | 5 | Read and type the card, keep your box, one job, owner, tester |
| 5 | Brand and pitch | 5:15, 15 min | 6 | Name and logo, pitch lines, lock and save, rehearse, export and freeze |
| 6 | Advanced: audio lab (optional) | Proposed after the 3:30 check, 25 min | 16 in all | `pops.html`, `memory.html`, `timing.html`, `shorter-cleanup.html` |

### 0. Kickoff
Core: welcome and theme (1), pick four leads (2), community card (5), hear the three boxes, circle one and write the first thing it will do (2). Extra: the
theme, the box, the app, the day, seven missions, AI today, the AI log, room rules.

### 1. Hardware workshop, connect and sound (missions 1 and 2)
Core: welcome (1), plug in or open the virtual box and press all 16 pads (5), pick your box and save (4), make a sound on the Sounds page (7), put
it on pad 12 and save (4; the Beat page shows rows for the first 8 pads only, so pads 1 to 8 stay as they are), a teammate tests it (2), two ticks (2). Extra: pad counting, the sound recipe, sliders as code,
record with the Chromebook mic, describe a sound to your team's AI chat. Student page:
[team-sound](../app/public/lessons/team-sound.html).

### 2. Hardware workshop, beat and knob (missions 3 and 4)
Core: welcome (1), a beat is a grid (2), change the beat (5), mission 3 (2), what a mapping is (2), give knob 2 a new
job (5), four ticks and save (3). The knob demo uses "Pitch of the selected sound" because everyone can hear it. Turn the
knob all the way down, then all the way up: it must first reach its setting. Extra: `beat-grid.html`, tempo and swing, STEP mode, patterns,
the three knobs, a backwards knob.

### 3. Hardware workshop, code (mission 5)
Core: welcome (1), read the starter code (3), a small and exact ask (2), copy the prompt (3), paste it back and read (3),
accept and run (3), errors (2), five ticks and save (3). The shared demo is pad 16. Show an error by deleting a colon: a
load error comes up right after the run, before the app counts the code as working. Extra: hooks, the box API, rules,
the AI log, ideas.

### 4. Sprint (mission 6)
Core: welcome (1), read the card and type it in (3), keep your box (2), one job, owner and tester (3), mission 6
(1). Extra: eleven idea sparks that fit these boxes, starting points, start from nothing, the afternoon.

### 5. Brand and pitch (mission 7)
Core: stop and save (1), name and logo (4), three pitch lines (3), Demo lock and save (2), rehearse 60 seconds (3), export
and freeze (2). Extra: boot screen, logo and lock in detail, AI chat help, the AI log, demo tips, judging.

### 6. Advanced: the audio loop and buffers
Use the [guided lab](../app/public/lessons/advanced.html) for the 25-minute sequence. The rest of the deck is optional
reference material. The workshop schedule does not assign a time to the lab yet.

## New animation pages (`app/public/lessons/`, same rules as `docs/lessons.md`)

- `beat-grid.html`: a 16-step grid with a playhead; tempo and swing sliders change the timing you see and hear;
  click cells to toggle; shows step length in ms (60000 / BPM / 4).
- `mapping.html` (not opened by the decks, since half of it shows moves the event boxes cannot make): a knob and a sound setting; min and max handles; the mapping line; turning the knob
  moves the setting; plays the sound as it changes. Mirrors `box.knobs.*` and the Controls page mappings.
- `hooks.html`: the main loop as a circle (inputs, beat, timers, screen); events drop in ("pad 5 pressed"); the
  matching hook lights and runs your code; a crash pauses only that hook (`hooks.safe_call`), the beat keeps going.

## Images (Higgsfield, risograph style above; saved to `app/public/lessons/img/`, webp, under 200 KB each)

Kickoff hero (hands holding the real 313 Box, city skyline silhouette), the box (the real 313 Box, from the replica
model), community (a block party in silhouette, young dancers in the middle), workshop 1 (a sound wave becoming a drum), workshop 2
(a grid of lit steps like windows), workshop 3 (a loop of arrows and a spark), sprint (many small products on a
table), pitch (a microphone and a small stage), advanced (two buckets passing water). Any picture of the box
starts from the replica model, so its layout is right (`app/public/lessons/img/README.md`). Pictures beside words are
4:5, the shape of that area.

## Where things live

- Decks: `app/public/lessons/decks/` is the copy to edit, and the PWA serves it offline on the day. The Claude Design
  project holds the first versions, from before the core paths and scripts.
- `docs/lessons.md` lists every deck and page. `app/test/lessons.test.ts` checks the writing rules on all of them.
