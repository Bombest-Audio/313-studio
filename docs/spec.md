# 313 Studio: spec summary

The full, living spec is the doc **313 Studio: software spec** (https://claude.ai/artifact/Qjz56V2mzkemq7GpoG5Cfw).
Screens: **313 Studio screens** design canvas (https://claude.ai/artifact/YRBy23ZXDV5HNWnDh5Jfd1). This page is
the summary Claude Code works from; if they disagree, the doc wins and this page gets updated.

On-box controls, screens and the boot animation are specified in `docs/box-ux.md`. The minimal screen and app look is designed in `docs/superpowers/specs/2026-11-17-minimal-ui-design.md`.

## What it is

A web app (installable PWA) in Chrome on the A4K Chromebooks that programs the 313 Box over its USB-C cable with
Web Serial (ChromeOS, Chrome 89+). Teams of 3-4 high schoolers at D-Hack 2026 (Sat Dec 5, Western International HS,
theme M.I.C.: Music Impact Community) build a music product for a community they care about.

- **Simple mode**: panels with pads, sliders and menus for every part of the box. Each panel has "Show the code".
- **Advanced mode**: a Python editor for `my_box.py` (hooks into the engine). Full-control level edits `code.py`.
- **AI by copy and paste**: the organizers give each team its own AI chat account on the day. The Code page builds a
  prompt (the box API page, the rules and the team's code and project facts), the team pastes it into its AI chat,
  pastes the answer back, and the app shows the changes to accept. The Sounds page does the same for a sound recipe.
  The app itself makes no AI call and holds no key. An AI log records what was asked, accepted and changed (judging
  gives 15% to use of AI).
- **Virtual box**: the box's own engine running in the page, with sound through the Chromebook. All seven missions work
  on it with no hardware. Work made there goes to the next real box with Save to box.

## Missions (the app walks teams through these)

| # | Mission | Done when | Day block |
| --- | --- | --- | --- |
| 1 | Plug in and play | All 16 pads seen over the live link (a real box or the virtual box) | 11:30 workshop 1 |
| 2 | Your sound | A pad holds a team-made sound, saved to the box | Workshop 1 |
| 3 | Your beat | A pattern with 8+ steps plays on the box | Virtual box workshop |
| 4 | Make it move | A knob and a sensor change a sound. A box that reports no built-in sensors: a knob turned, and a knob set to a new sound setting | Workshop 2 |
| 5 | Build with AI | Their hook runs; AI log has an entry | Workshop 3 |
| 6 | Your product | Community card filled in (who it's for, one person, what they need) and a starting point clicked, even the beat machine | 2:00 sprint |
| 7 | Brand and pitch | Brand name + pixel logo on boot screen, demo lock, three pitch lines, saved to the box | 5:15 pitch block, 5:30 freeze |

At this event the boxes have no mic, motion or hand parts, no plug-in extras and no power switch (USB turns the box on),
so mission 4 is the knob path. Workshops run from `docs/lessons.md` with no builder in the room.

A mission stays ticked once it is done on a Chromebook, even if a later change would make its check false.

The day plan additions (community card at kickoff, idea sparks, pitch prompt, outside-AI log entries, toolkit) are
designed in `docs/superpowers/specs/2026-11-22-day-plan-enhancements-design.md`. 15 teams.

- **Community card**: at kickoff each team starts a paper card (`docs/community-card.md`). At the sprint, put who it is for, one person in it
  (with no real name), and what they need on the Box page. Kept in `project.json` as `brief`.
- **Idea sparks**: twelve music product ideas on the Box page, each with a first ask. Inspiration only.
- **Pitch help**: the Box page copies a name and pitch prompt for the team's own AI chat (the organizers give each
  team an account). The one person field is never in the prompt.
- **AI log**: an "Add an entry" form records what a team asked its own AI chat and what it kept.

Teams pick one of four boxes: drum machine (ships on the box), melodic synth, effects processor and melody game (id `rhythm_game`).
Other starting points: pocket synth, MIDI controller, add-on mods (not
used at this event: no plug-in parts), and start from nothing (a toolkit that shows each part on the screen; opens after mission 5).
Changing starting points asks first, then loads the paired project and code. The team's name and card stay.
Picking the beat machine when it is already loaded keeps the team's edits. The beat machine uses the files shipped
with the box, and the other starting points use `firmware/examples/`.

## Simple-mode panels

Sounds (design or record), Pads, Beat (16 steps x 16 patterns, tempo, swing, chain), Knobs, Keys (fixed meanings in
beat machine), Moves (tilt, shake, tap), Hand (swipes, distance, colour, light), Effects (echo, lo-fi, drive),
Screen (boot text + 32x32 logo, play view), MIDI, Add-ons (auto-detected), Box (volume, demo lock).

## Status of this repo (starter, Nov 8)

| Area | Done | Next |
| --- | --- | --- |
| Engine pure logic | project load/validate (fx, screen, logo, midi, demo lock), sequencer, controls, hooks, mapping, link framing, 4 starting-point `my_box.py` examples in `firmware/examples/`, tests | |
| Engine hardware | written, untested on P5. Barebones (Nov 13): every pad, key and knob has a job with only the Pico and the OLED plugged in; knob readings are smoothed; SHIFT + key and TEMPO/SHIFT knob layers; hold-or-tap mode keys, catch pickup for knobs, undo, queued pattern switches and the demo lock (Nov 15, `docs/box-ux.md`; logic tested on CPython, not yet on the board); the screen shows knob values and mode state (muted pads, patterns); LIVE lands on the nearest step; boots with no DAC, VBUS sense or sensors; optional PWM audio (`AUDIO_OUT` in pins.py). Logo draw, drive and lo-fi stage and box-mic recording added (falls back to clean audio if `audiofilters.Distortion` is missing or refuses) | Bring-up on the first board (`.claude/commands/bringup.md`); box mic (`record` command, `mic.py`, `Hardware.record_samples`) |
| App | connect, live mirror, every simple-mode panel (Sounds with record and describe, Pads, Beat, Knobs, Keys, Moves, Hand, Effects, Screen with pixel logo, MIDI, Add-ons, Box), Code with `box.` autocomplete, error-line marker, help from the team's AI chat (copy the prompt, paste the answer, accept the diff), run history in IndexedDB, AI log export, project export/import, missions rail, friendly errors, raw-REPL save, virtual box, PWA | Real-box Web Serial test on a fleet Chromebook |
