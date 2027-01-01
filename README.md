<p align="center">
  <img src="docs/media/banner.webp" width="100%" alt="313 Studio. Design sounds, build beats and write Python for the 313 Box, from Chrome. Beside the words, a render of the 313 Box: three knobs, a small screen, six round keys and 16 pads.">
</p>

The 313 Box is a handheld beat machine. 313 Studio is the web app that programs it. Plug the box into a Chromebook, open
the app in Chrome, and change sounds, beats, knobs and code while the box plays. This repo holds the app, the firmware
that runs on the box, and the files to build one. It was made for D-Hack 2026, a high school hackathon in Detroit.

**[Open 313 Studio](https://bom.best/313-studio/)** in Chrome. No box? Choose **Use the virtual box**. It runs the real
engine in the page.

| | |
| --- | --- |
| **Try it** | [The app](https://bom.best/313-studio/) and [the lessons](https://bom.best/313-studio/lessons/index.html) |
| **Write code for the box** | [The box API](docs/box-api.md) and [starting points](firmware/examples) |
| **Put the firmware on a box** | [Flashing runbook](docs/flashing.md) |
| **Build a box** | [Board](hardware/pcb/README.md), [case](hardware/enclosure/README.md), [assembly notes](hardware/assembly.md) |
| **Everything else** | [Docs index](docs/README.md) |

## The app

<img src="docs/media/app-play.png" width="100%" alt="The Play page: a line drawing of the box with pad 1 just pressed, the three knob levels on the right, and the list of seven missions on the left.">

There are six pages.

- **Play** shows the box live. Press a pad and it lights up here.
- **Sounds** changes how each pad sounds: wave, pitch, length, tone, effects.
- **Beat** is a 16-step grid with tempo and swing.
- **Controls** sets what the knobs, keys, sensors and screen do.
- **Code** edits `my_box.py`, runs it on the box, and points at the line when something breaks.
- **Box** holds the project itself: name, save, export, import, starting points.

Seven missions walk a new team from plugging in to pitching a product.

<table>
  <tr>
    <td width="50%"><img src="docs/media/app-beat.png" alt="The Beat page: a 16-step grid with kick, snare and closed hat steps filled in."></td>
    <td width="50%"><img src="docs/media/app-code.png" alt="The Code page: a Python editor beside a panel that copies a prompt for the team's AI chat."></td>
  </tr>
</table>

The app has no student accounts and no analytics, and it makes no AI calls. For AI help it builds a prompt that the team
copies into its own AI chat. The team pastes the answer back and sees every change before accepting it.

## The box

<img src="docs/media/box.webp" width="100%" alt="The 313 Box from above with its parts labelled: SHIFT and LIVE shoulder keys, three knobs, the screen, the SOUND, PATTERN, TEMPO, STEP, MUTE and PLAY keys, and 16 pads counted from the bottom left.">

Inside is an RP2350 (a Raspberry Pi Pico 2 or Pico 2 W) running CircuitPython 10.3.2, with an I2S audio converter, a
speaker and a headphone jack. The board is a two-layer KiCad design, 130.1 by 106.1 mm. The case is 3D printed.
What every key does, with SHIFT and without, is in [the box UX spec](docs/box-ux.md).

## Code on the box

The engine already plays the pads, the beat and the knobs. `my_box.py` adds to it:

```python
import box

@box.on_pad                  # runs when a pad is hit
def hit(n):                  # n = 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()

@box.every(0.05)             # runs 20 times a second
def bend():
    box.sounds["kick"].pitch = 49 + box.knobs.one * 40
```

If this code crashes, the beat keeps playing. Only the broken part stops, and the app names the line.

## How it fits together

```mermaid
flowchart LR
  subgraph chrome["Chrome on a laptop or Chromebook"]
    app["313 Studio<br>app/"]
    virtual["Virtual box<br>the same engine, run with Pyodide"]
    app <--> virtual
  end
  subgraph box["313 Box"]
    engine["313 engine<br>firmware/CIRCUITPY/lib/box/"]
    files["project.json: sounds, beats, controls<br>my_box.py: the team's code"]
    hw["Pads, keys, knobs, screen, sound"]
    files --> engine
    engine <--> hw
  end
  app <-->|"USB-C: live messages and saved files"| engine
```

The two halves talk over one USB serial port. [The live-link protocol](docs/live-link.md) lists every message, and
[the project format](docs/project-format.md) describes `project.json`.

## Run it yourself

You need Python 3, Node and Chrome.

```sh
# firmware logic tests, no box needed
python3 -m unittest discover -s firmware/tests

# the app, at http://localhost:5173
cd app
npm install
npm test
npm run dev
```

`npm run build` writes a static site to `app/dist`. Web Serial and offline use need HTTPS or localhost.

Every push to `main` deploys the live app, so send changes as a pull request.

## What is in the repo

| Folder | What it holds |
| --- | --- |
| [`app/`](app) | The web app: Vite, TypeScript, Preact, CodeMirror. Talks to the box over Web Serial |
| [`app/public/lessons/`](app/public/lessons) | The D-Hack lessons, slides and instructor pages, served with the app |
| [`firmware/CIRCUITPY/`](firmware/CIRCUITPY) | The 313 engine and the starter project, copied onto each box |
| [`firmware/examples/`](firmware/examples) | Complete starting points: a pocket synth, a MIDI controller, a rhythm game and more |
| [`firmware/sim/`](firmware/sim) | The pretend box, for working on the app without hardware |
| [`firmware/tests/`](firmware/tests) | Tests for the engine logic, run with plain Python |
| [`firmware/tools/`](firmware/tools) | Flashing, checking and measuring boxes, and the drum sound renderer |
| [`hardware/`](hardware) | Board files, printed case and assembly notes |
| [`cloudflare/`](cloudflare) | The small Worker that serves the app at `bom.best/313-studio` |
| [`docs/`](docs/README.md) | Specs, runbooks, lesson plan and research notes |
| [`CLAUDE.md`](CLAUDE.md) | Rules for working in this code, written for Claude Code and useful to people too |

## Lessons

The D-Hack lessons are part of the app, so they work beside it and offline.
[The lesson plan](docs/lessons.md) has the day's schedule, the decks and what each one covers. Lesson plans for other
programs are kept outside this repo.

## Hardware status

The tests and the virtual box cover the engine's logic, not its sound, timing or wiring. Some parts still need a check on
a finished box. [`firmware/README.md`](firmware/README.md) lists the bring-up order, and a pull request should always say
whether it ran on real hardware.

## License

No license has been chosen yet, so all rights are reserved for now. `firmware/tools/drumlab` includes code ported from
Mutable Instruments under the MIT license. Its notices are in [`CREDITS`](firmware/tools/drumlab/CREDITS).
