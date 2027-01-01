# 313 Studio docs

Start with the [main README](../README.md) for what this is and how to run it. This page indexes the main specifications, runbooks and research notes.

## Use the box

| Page | Read it for |
| --- | --- |
| [The box API](box-api.md) | Every hook, object and sound preset `my_box.py` can use. The app shows this page too |
| [On-device UX](box-ux.md) | What each key, knob and screen does. Section D has the short version for teams |
| [Sound words](sound-words.md) | What "warmer" or "punchier" means in sound settings |

## Set up boxes and Chromebooks

| Page | Read it for |
| --- | --- |
| [Flashing the event boards](flashing.md) | Putting the event firmware on a Pico 2 or Pico 2 W, from Chrome, a Mac or by hand |
| [Firmware README](../firmware/README.md) | The engine's modules, and putting stock CircuitPython on a bench box |
| [Chromebook setup](chromebook-setup.md) | Admin settings for managed Chromebooks, and the test to run before an event |
| [Board](../hardware/pcb/README.md) | PCB files, parts and connectors |
| [Case](../hardware/enclosure/README.md) | 3D print files |
| [Assembly notes](../hardware/assembly.md) | The DAC jumper wire and the shoulder switches |

## Teach with it

| Page | Read it for |
| --- | --- |
| [D-Hack lesson plan](lessons.md) | The day's schedule, each deck and page, and the optional audio lab |
| [Day-of lessons plan](day-lessons-plan.md) | How the slides and pages were designed, and the rules they follow |
| [Community card](community-card.md) | The one-page card each team fills in at kickoff |
| [Clip scripts](clip-scripts.md) | Short backup videos for when a demo goes wrong |
| [Firmware lessons](../firmware/lessons/README.md) | Small first programs for the board |
| [Audio loop notes](workshop-audio-loop-notes.md) | Raw notes for an advanced audio workshop |

## Work on the code

| Page | Read it for |
| --- | --- |
| [Spec summary](spec.md) | What the product has to do |
| [Live link](live-link.md) | Every message between the app and the box |
| [Project format](project-format.md) | `project.json`, field by field |
| [Pretend box](../firmware/sim/README.md) | Running the engine on a computer with fake hardware |
| [CLAUDE.md](../CLAUDE.md) | Commands, architecture and the rules for app, firmware and student writing |
| [Cloudflare Worker](../cloudflare/README.md) | How `bom.best/313-studio` reaches the app |

## Plans and history

These were written while the project was being built. Check the code before relying on a status in them.

- [Build plan](build-plan.md) to the December 5, 2026 event
- [Firmware plan](firmware-plan.md), from November 17, 2026
- [Design specs](superpowers/specs) and [implementation plans](superpowers/plans)
- [Box screen designs](design/box-screens/README.md)

## Sound and firmware research

- [C engine research plan](research-c-engine.md)
- [Phase 1: building the firmware](research-phase1.md)
- [Phase 2: from Python to the speaker](research-phase2.md)
- [Phase 3a: shorter garbage collection](research-phase3a.md)
- [Sound and garbage collection on the RP2350](circuitpython-internals.md)
- [Drum synthesis](research-drum-synthesis.md)
