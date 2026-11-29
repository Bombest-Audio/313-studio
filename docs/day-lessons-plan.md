# Day-of lessons: plan

These slides and animations support the [facilitator schedule](lessons.md) for D-Hack 2026 on December 5.
The day uses a 9:30 to 9:45 kickoff. The MC hands to Mohammad for the theme and day plan. Thomas and Jeff give a box introduction of about six minutes. Teams pick their leads and start the paper community card in the room.

At 11:30 the leads split into three tracks. Only each matching lead attends. Thomas and Jeff teach Programming. The other instructors bring their own material. Programming uses the virtual box from 11:30 to 11:55. Sound basics runs 11:55 to 12:15. Hardware and code runs 12:15 to 12:40. Questions take 12:40 to 1:00. Lunch starts at 1:00. Leads teach their team after lunch.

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

## Decks

| # | Deck | Slot | Core slides | Core path |
|---|---|---|---|---|
| 0 | Kickoff | 9:30 to 9:45, 15 min | 3 | MC to Mohammad, box introduction, choose leads, start the card |
| 1 | Workshop 1: virtual box | 11:30 to 11:55, 25 min | 5 | Button tour, drums and synths, sound, beat |
| 2 | Sound basics | 11:55 to 12:15, 20 min | 7 | Tone, pitch, length, step, pattern, tempo, swing, signal chain, knob mapping |
| 3 | Hardware and code | 12:15 to 12:40, 25 min | 7 | Connect, save, ask, read, run and test |
| 4 | Sprint | 2:00 to 2:10, 10 min | 5 | Choose a feature, owner and tester |
| 5 | Brand and pitch | 5:15 to 5:30, 15 min | 6 | Rehearse, export and freeze |

Every core slide keeps TIME, SAY, DO, EXPECT, IF NOT and CUT notes. Deck timers match these slots.

## New animation pages (`app/public/lessons/`, same rules as `docs/lessons.md`)

- `beat-grid.html`: a 16-step grid with a playhead; tempo and swing sliders change the timing you see and hear;
  click cells to toggle; shows step length in ms (60000 / BPM / 4).
- `mapping.html` (not opened by the decks, since half of it shows moves the event boxes cannot make): a knob and a sound setting; min and max handles; the mapping line; turning the knob
  moves the setting; plays the sound as it changes. Mirrors `box.knobs.*` and the Controls page mappings.
- `hooks.html`: the main loop as a circle (inputs, beat, timers, screen); events drop in ("pad 5 pressed"); the
  matching hook lights and runs your code; a crash pauses only that hook (`hooks.safe_call`), the beat keeps going.

## Images (risograph style above; saved to `app/public/lessons/img/`, webp, under 200 KB each)

Kickoff hero (hands holding the real 313 Box, city skyline silhouette), the box (the real 313 Box, from the replica
model), community (a block party in silhouette, young dancers in the middle), workshop 1 (a sound wave becoming a drum), workshop 2
(a grid of lit steps like windows), workshop 3 (a loop of arrows and a spark), sprint (many small products on a
table), pitch (a microphone and a small stage), advanced (two buckets passing water). Any picture of the box
starts from the replica model, so its layout is right (`app/public/lessons/img/README.md`). Pictures beside words are
4:5, the shape of that area.

## Where things live

- Decks: `app/public/lessons/decks/` is the copy to edit, and the PWA serves it offline on the day. The first versions predate these track changes.
- `docs/lessons.md` lists every deck and page. `app/test/lessons.test.ts` checks the writing rules on all of them.
