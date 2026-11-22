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
- **AI helper**: built in, no student accounts. The app sends a prompt pack to `/api/ask` (Claude, key held on the
  server, team code from a mentor card) and diffs the answer. "Copy prompt" is the fallback for any AI chat.
  An AI log records what was asked, accepted and changed (judging gives 15% to use of AI).
- **Virtual box**: the same sounds through the Chromebook speaker, so teammates work without the hardware.

## Missions (the app walks teams through these)

| # | Mission | Done when | Day block |
| --- | --- | --- | --- |
| 1 | Plug in and play | All 16 pads seen over the live link | 11:00 workshop 1 |
| 2 | Your sound | A pad holds a team-made sound, saved to the box | Workshop 1 |
| 3 | Your beat | A pattern with 8+ steps plays on the box | Workshop 2 |
| 4 | Make it move | A knob and a sensor change a sound | Workshop 2 |
| 5 | Build with AI | Their hook runs; AI log has an entry | Workshop 3 |
| 6 | Your product | Starting point chosen; core works at 3:30 | 2:00 sprint |
| 7 | Demo ready | Brand name + pixel logo on boot screen, demo lock, export | 5:30 freeze |

Starting points: beat machine (ships on the box), pocket synth, MIDI controller, rhythm game, add-on mods (sensor
library opens 3:30). No Wi-Fi jam: the Waveshare RP2350-Plus has no Wi-Fi.

## Simple-mode panels

Sounds (design or record), Pads, Beat (16 steps x 16 patterns, tempo, swing, chain), Knobs, Keys (fixed meanings in
beat machine), Moves (tilt, shake, tap), Hand (swipes, distance, colour, light), Effects (echo, lo-fi, drive),
Screen (boot text + 32x32 logo, play view), MIDI, Add-ons (auto-detected), Box (volume, demo lock).

## Status of this repo (starter, Nov 8)

| Area | Done | Next |
| --- | --- | --- |
| Engine pure logic | project load/validate (fx, screen, logo, midi, demo lock), sequencer, controls, hooks, mapping, link framing, 4 starting-point `my_box.py` examples in `firmware/examples/`, tests | |
| Engine hardware | written, untested on P5. Barebones (Nov 13): every pad, key and knob has a job with only the Pico and the OLED plugged in; knob readings are smoothed; SHIFT + key and TEMPO/SHIFT knob layers; hold-or-tap mode keys, catch pickup for knobs, undo, queued pattern switches and the demo lock (Nov 15, `docs/box-ux.md`; logic tested on CPython, not yet on the board); the screen shows knob values and mode state (muted pads, patterns); LIVE lands on the nearest step; boots with no DAC, VBUS sense or sensors; optional PWM audio (`AUDIO_OUT` in pins.py). Logo draw, drive and lo-fi stage and box-mic recording added (falls back to clean audio if `audiofilters.Distortion` is missing or refuses) | Bring-up on the first board (`.claude/commands/bringup.md`); box mic (`record` command, `mic.py`, `Hardware.record_samples`) |
| App | connect, live mirror, every simple-mode panel (Sounds with record and describe, Pads, Beat, Knobs, Keys, Moves, Hand, Effects, Screen with pixel logo, MIDI, Add-ons, Box), Code with `box.` autocomplete, error-line marker, AI helper (with copy-prompt fallback), run history in IndexedDB, AI log export, project export/import, missions rail, friendly errors, raw-REPL save, virtual box, PWA | Real-box Web Serial test on a fleet Chromebook |
