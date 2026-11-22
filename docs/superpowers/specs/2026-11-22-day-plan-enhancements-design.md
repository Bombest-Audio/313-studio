# D-Hack day plan: four enhancements to the original plan

Date: 2026-11-22. Status: design, approved direction ("stick with the original plan, enhance it with the new ideas").

## Intent

D-Hack 2026 (Sat Dec 5, theme M.I.C.: Music Impact Community) gives teams of 3 or 4 high schoolers, ages 14 to 18, a
313 Box and a Chromebook. The day has to be fun and engaging for a wide range of students: some have never written
code, some will want to go deep. Thomas considered presenting the box as a blank slate that teams design, build,
brand and market as a product, using AI at each step. After weighing it, the decision is:

- Keep the original plan (`docs/spec.md`): the box ships as a beat machine, seven missions, the same day blocks.
  It gives every team a sound in the first minute, guaranteed early wins, room to go deep, and a demo floor.
- Add four things from the blank-slate idea that make the product, community, brand and AI parts stronger without
  taking away the first-minute fun.

The box stays a music box. Every idea and example is a music product.

## Goals

1. The community (the "Impact Community" in M.I.C.) is in the day from the start, not only at the 2:00 sprint.
2. Teams see more kinds of music product than a drum machine, so demos differ.
3. The brand step includes a short pitch, and AI helps with brand and pitch, not only with code.
4. A team that wants to build from nothing can, without forcing that on anyone.

## Non-goals

- No change to what the box does at power-on. It stays the beat machine.
- No new day blocks and no change to the number of missions (still seven).
- No screen drawing API, no video games, no non-music products.
- No new templates per idea. Ideas are sparks, not starting code.

## Anti-goals (failure even if it works)

- A quiet first minute. Any change that delays a team's first sound is wrong.
- Every demo looking the same because the app nudges one product.
- AI writing the pitch for them. The helper drafts and asks questions; the team's words go on stage.
- Breaking the AI helper's sandbox: a team code must still only buy help with this box and its product.
- Company names in anything students see (repo rule).

## Constraints

- Code freeze Dec 3, boxes flashed after. 11 days from this doc.
- Chrome on ChromeOS only. Accessibility rules: real buttons and labels, visible focus, 4.5:1 contrast, 44 px targets.
- Student copy: plain words, sentences under 25 words, says what to do next (CLAUDE.md "Writing for students").
- `docs/box-api.md` is pasted into every AI prompt, so it must stay short. Nothing here adds to it.
- The AI helper (`app/api/_ask.ts`, `app/src/ai/packText.ts`) builds every prompt on the server from plain fields.
  New ask kinds follow the same pattern: fixed kind, server-side rules, output gate, token cap, same team-code limits.

- Each team gets a dedicated AI chat account on the day, set up by the organizers (email from the organizers,
  Nov 20; 15 teams). Student copy never names the product: it says "your team's AI chat".

## Approaches considered

1. **Blank slate.** Box powers on in a toolkit mode and teams build the product from nothing; missions become open
   checkpoints. Most ownership, but a quiet first minute and a slow start for beginners. Rejected as the default.
2. **Original plan unchanged.** Fun first minute and safe demo floor, but the community arrives late, brand is thin,
   AI only helps with code, and most demos will be drum machines.
3. **Original plan plus four enhancements (picked).** Keeps everything that makes the day work for a wide range of
   students and adds the community, idea range, pitch and a build-from-nothing option.

## The design

### 1. Community card at kickoff

At kickoff, before workshop 1 (about 10 minutes, no code), each team fills in a card:

- **Who it's for:** one real community they care about (a block, a church choir, a little cousin's class, a team).
- **One person in it:** a short description, not a real name ("my little cousin, 7, loves loud sounds"), so the
  product has a face without naming a real person.
- **What they need:** one sentence.

The same three fields are in the app, on the Box page under a heading "Who it's for", saved in the project so they
travel with export and reach the AI helper as facts (see 3). Mentors also hand out a paper copy for teams that would
rather write. The 2:00 sprint starts with each team rereading its card.

Project format: a new optional `brief` object in `project.json`:
`{"community": "", "person": "", "need": "", "picked": false, "pitch": {"who": "", "problem": "", "sound": ""}}`.
`picked` turns true when the team clicks any starting point card, including the beat machine it already has. All strings,
each capped (builder picks caps that fit the screen and the prompt; suggest 80 characters). The firmware must load
a project with or without `brief` and ignore it (it is app data). `docs/project-format.md` gets a row.

### 2. Idea sparks at the 2:00 sprint

Twelve music product ideas, shown on the Box page next to the existing starting points, under "Idea sparks". Each
spark has: a name, who might use it, which box parts it uses, and one first ask for the AI helper (a sentence the
team can send as is or change). They are inspiration: picking one does not change the project.

The twelve (builder may adjust wording; every one must work with today's `docs/box-api.md`, and must say when it
needs a setting changed first, same rule as `make-it-yours.html`):

| Spark | Box parts |
|---|---|
| Drum box for a crew | pads, beat, knobs |
| Bass or melody synth | pads as notes, knobs for tone and decay |
| Rhythm game: hit the pad on the beat | pads, beat, screen text for score |
| Controller for a laptop music app | MIDI notes and CC from pads and knobs |
| Looper or sampler with sounds you record | box mic recording, pads |
| DJ effects box: tilt to filter, shake for a drop | motion, effects |
| Air instrument: your hand sets the pitch | hand distance |
| Practice tool: metronome or call and answer | beat, screen, pads |
| Music toy for little kids | pads, big simple sounds, screen words |
| Hype box for a team or an event | pads, shake, screen |
| Neighborhood soundscape: sounds recorded around you | recording, pads, beat |
| Beat battle: two players take turns | pads, beat, screen score |

The same list goes into the lessons (`make-it-yours.html` already has 20 asks; the builder either links the sparks
there or adds them as a section) so they work offline and before the sprint.

### 3. Mission 7 becomes "Brand and pitch", with help from the team's AI chat

Mission 6 "Your product": done when the team has picked a starting point (`brief.picked`, so staying on the beat
machine counts once they click it; today's rule, "personality differs from the starter", would never let a drum box
team finish) **and** the "Who it's for" fields are filled. Hint names whichever is missing.

Mission 7 "Brand and pitch": done when, as today, the boot name differs from the starter, the pixel logo is not blank,
the demo lock is on and the project is saved, **and** the three pitch lines are filled:

- **Who it's for** (prefilled from the card, editable)
- **The problem** it helps with
- **What it sounds like**

These sit on the Box page under "Your pitch", with a note that they are a 60 second pitch in three lines.

Help with the name and pitch comes from the team's AI chat account, not the built-in helper. On the Box page, a "Get
help with our name and pitch" panel builds a prompt in the app and copies it (same pattern as "Copy prompt" today).
The prompt holds:

- what the team wants help with (names, the problem line, tightening the pitch), typed by the team,
- the community, need and pitch fields, the starting point and boot name,
- the rules: help a high school team name and pitch a music product made with the 313 Box for the community they
  named; up to five name ideas or one tightened draft, in plain words; ask one question back that would make it more
  theirs; no names of real companies or products; only claim what the box can do (the prompt includes
  `docs/box-api.md`, as the existing prompt pack does).

No server change: the built-in helper keeps its four kinds. The "one person" field is never put in the prompt.

Privacy: the community, need and pitch fields only leave the Chromebook when a team copies the pitch prompt into its
AI chat. Nothing new goes to `/api/ask`. The field hints say "no real names".

### AI log entries for outside AI

The AI log records built-in helper asks only, and judging gives 15% to use of AI. The AI log gets an "Add an entry"
form: what the team asked their AI chat, and what they kept or changed. Entries are marked as outside AI and export
with the rest. The pitch panel offers to add an entry after copying.


### 4. "Start from nothing" (toolkit) as a starting point

A sixth card under "Starting point": **Start from nothing**. The card appears once missions 1 to 5 are done (no clock
check: Chromebook clocks are not reliable). Before that, a line says it opens after mission 5, so a team does not
wipe the starter the workshops teach with. Picking it (with a confirm, since it replaces the
project and code on this Chromebook; "Back to last working" and export still apply) loads:

- A toolkit `project.json`: every pad plays the same short, plain sound at a different pitch (a scale), no beat
  steps on, effects off, sensors not mapped to anything, boot text blank. Personality `toolkit`.
- A toolkit `my_box.py`, short and readable, written with today's API only: when a pad, key, knob or sensor is used,
  the screen shows what it was and its value (for example `PAD 5`, `TONE 42`, `TILT -0.3`). It is the team's code
  from the first line, so they build from there.

Both files live in `firmware/` (same single-source rule as the starter: the app imports them, never copies). This
needs no engine change. `personality: "toolkit"` must be accepted by the firmware validator and by
`app/src/project/types.ts`.

Mission checks with toolkit: missions 2 to 4 compare against the shipped starter; the builder checks they still make
sense when the starting project is the toolkit (for example "Your beat" counts any pattern with 8 steps, since the
toolkit has none).

## Teams and codes

15 teams (organizers' count). Make 15 helper team codes plus 1 spare, and keep a 16th box as a spare. Update the
build plan's "16 team codes" and "flash all 16 boxes" lines.

## Day timeline (blocks unchanged)

| When | What | New here |
|---|---|---|
| Kickoff | Teams form | Community card (10 min) |
| 11:00 workshop 1 | Missions 1, 2 | |
| Workshop 2 | Missions 3, 4 | |
| Workshop 3 | Mission 5 | |
| 2:00 sprint | Mission 6 | Reread the card, idea sparks, "Start from nothing" (shown once missions 1 to 5 are done) |
| 3:30 | Add-on sensors open | |
| Before 5:30 freeze | Mission 7 | Pitch lines, pitch prompt for the team's AI chat |

Exact kickoff time and pitch format on stage are the organizers' call.

## Cut order if time runs short

4 (toolkit) first, then the AI log entry form (teams note outside AI on paper), then the sparks in the app (keep them in the lessons), then the app fields for the card (keep the paper card).

## Testing

- App: mission checks for 6 and 7 with and without brief and pitch; packText builds a `pitch` prompt from fields only;
  server gate, token cap and refusal for `pitch`; sparks list only names things in `docs/box-api.md`; Box page
  controls have labels; the pitch prompt holds the fields and rules and never the "one person" field; AI log entries
  marked as outside AI export.
- Firmware: a project with `brief` loads and runs; `personality: "toolkit"` validates; the toolkit project and
  `my_box.py` run in the engine tests and the pretend box.
- On a real box before freeze: toolkit loaded from the app shows each part on the screen.

## Calls made in writing this (check these)

- `brief.picked` so choosing the beat machine counts for mission 6.
- The "one person" field is described, not named, and never sent to the AI service.
- Name and pitch help goes through the team's AI chat with a copied prompt, not a new server ask kind.
- An "Add an entry" form in the AI log so outside AI use counts for judging.
- 15 team codes plus 1 spare, and 15 boxes plus 1 spare (the build plan says 16 of each).
- "Start from nothing" unlocks after mission 5 instead of at a clock time.

## Left to the builder

Field caps, exact copy, spark wording, the order of sections on the Box page, the toolkit scale and sound recipe,
and whether sparks live in the lessons as a new section or a link.
