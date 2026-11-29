# Build plan to D-Hack (Sat Dec 5, 2026)

Built in the order the day uses it: connect and play first, AI by copy and paste last. Each week ends with a gate a mentor can
test on a real box with a real A4K Chromebook.

## Week 1: Nov 9-15, engine v0 + app shell
- [x] Flash CircuitPython 10.x (`waveshare_rp2350_plus`) on the first board; confirm `audiodelays`, `audiofilters`, `synthio`, `ulab` (10.3.2, all four present, Nov 14)
- [ ] Engine bring-up: audio, pads, keys, knobs, screen (`.claude/commands/bringup.md`)
- [ ] Live link end to end: hello, pad events, `set`, `play`
- [ ] Raw-REPL save of `project.json` and `my_box.py` from the app
- [ ] **Gate (Nov 15):** on one A4K Chromebook: connect, see pads light, change a sound live, save, power-cycle, still there

## Week 2: Nov 16-22, panels + code editor
- [ ] Pads, Knobs, Keys, Moves, Hand, Screen, Effects panels (each with Show the code)
- [x] Minimal UI (PRs 17, 21 and the one after): pad-grid box screens benched on the first board, six-page menu with
  a Controls page, quiet look, line-drawn box (Nov 19). Not yet looked at by eye on the OLED glass.
- [ ] Recording: Chromebook mic -> trim -> WAV to `/sounds/`; box mic (`pocket_mic.py` path)
- [ ] Editor: `box.` autocomplete, error-line marker, run history + Back to last working (IndexedDB)
- [ ] Missions rail with self-checks over the live link
- [ ] **Gate (Nov 22):** missions 1-5 run end to end

## Week 3: Nov 23-29, AI copy and paste + polish (Thanksgiving Nov 26)
- [ ] Describe a sound (JSON recipe paste), AI log export for judges
- [ ] Starting points: pocket synth, MIDI controller, rhythm game projects + example my_box.py files
- [ ] Screen panel pixel-logo editor, demo lock, project export/import file
- [ ] App hosted at its event address (Vercel static site). Copy a Code and a Sounds prompt into a team AI chat account
  from the organizers, paste real answers back, accept them; tighten the cheat sheet where it goes wrong.

## Box batch hardware (status Nov 28)
- [x] Headers on all 20 PAM8302A amp modules and all 20 PCM5102A DAC modules. Every DAC has the pad 3 to pad 5
  (XSMT) wire (`hardware/assembly.md`). Nov 28.
- [x] SHIFT and LIVE shoulder switches soldered on top of the boards (the case's default layout). Nov 28.
- [x] All boards assembled except the MCU: amp, DAC and switches on, 313-001 included. Nov 28.
- [ ] MCU boards: Amazon order due Nov 29 (not confirmed).
- [ ] Cases: printing from the PR 84 files (bottom shell with lip, color top shell, knobs). Not yet test-fitted on a
  real box: fit the first one, including SHIFT and LIVE through the case tabs, before printing the rest.
- [ ] Ship the first batch Mon Nov 30, so Mohammad can pick up the rest of the Pis from Micro Center.

## Dry run + freeze: Nov 30-Dec 3
- [ ] 2-3 teens or mentors run the missions cold; fix what they trip on
- [ ] Code freeze Dec 3; make the event firmware release from the freeze commit (`firmware/cpfork/release.sh`) and
  flash its UF2 on 15 boxes plus 1 spare (`docs/flashing.md`); set A4K Chromebook policies; install the PWA

## Cut order if a week slips
Add-ons panel -> MIDI -> Describe a sound -> virtual box. Mentors cover each in code on the day.
