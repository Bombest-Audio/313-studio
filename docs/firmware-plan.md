# Finishing the box firmware

Written Nov 17, 2026, after the engine was split into small modules and the bad-value fixes merged. This page says
what the box already does, what is still dead or missing, and the order I am fixing it in. Each item below is one
small pull request with its tests. The control rules live in `docs/box-ux.md` section A. That page changes first,
then the code.

## What I want the box to be

- **Simple.** One rule covers the five mode keys: tap to stay, or hold, use the pads and let go. PLAY always plays.
  SHIFT is always "the second job". A student should never need a manual to make a beat.
- **Welcoming.** Nothing a student presses, turns or types can stop the box. A mistake gets a plain message.
- **A real tool.** Hits land on time, patterns chain into a song, a hat can roll, the knobs can drive a synth
  over MIDI, and every setting the app shows does something.

## What already works (and is tested)

| Control | Job |
| --- | --- |
| 16 pads | Play a sound. Inside a mode they pick a sound, a pattern, a step or a mute, or tap the tempo. |
| SOUND, PATTERN, TEMPO, STEP, MUTE | The five modes, hold-or-tap. |
| PLAY | Start and stop. |
| LIVE (held) | Hits are recorded on the nearest step. Tilt moves work while it is held. |
| SHIFT (held) | Second jobs: clear, copy, un-mute all, reset sound, reset tempo, undo, save, quiet pick. |
| TONE, DECAY, FX | Three layers: the project's mapping, tempo and swing in TEMPO mode, pitch, level and volume with SHIFT. |
| Demo lock | Pads and PLAY only. |

Every key has a plain job and a SHIFT job, so there are no empty keys. The gaps are elsewhere.

## What I found on the first board (Nov 17)

I asked the board itself, through the REPL.

| Part | Result |
| --- | --- |
| Screen | Answers at 0x3C. Works. |
| Motion and gesture sensors | Not on the I2C bus. The box logs it and carries on, as designed. |
| Microphone | Reads all zeros. A record answers "NO SOUND", as designed. |
| USB power pin (`board.VBUS_SENSE`) | Reads False while the box runs from USB. The engine thinks it is on batteries and caps the volume at half. **Bug.** |
| Battery gauge (`board.VOLTAGE_MONITOR`) | Reads about 0 V. Not usable on this board. Nothing reads it yet. |
| Knobs | All three read cleanly at their end stops. |
| USB MIDI | Two ports present, so MIDI out can be checked from a computer. |

Tilt, shake, swipe, hand distance, colour and the mic cannot be checked until those parts are fitted. I am not
changing their code blind.

## What is dead or missing

| # | Problem | Why it matters | Fix |
| --- | --- | --- | --- |
| 1 | USB power reads False on this board | Half volume, always | Also trust "a computer is talking over USB". See the limit below. |
| 2 | Team code can store a wrong kind of value: `box.sounds["kick"].pitch = "high"` | The box stops later, far from the line that caused it | Check the value where it is set. A wrong kind raises a plain error on the student's line. A number out of range is pulled into range. |
| 3 | The first hit of a sound waits about an eighth of a second | The sound module loads on the first note | Load it during the boot |
| 4 | `midi.knob_cc` is in the project and the app, but the knobs never send it | The MIDI controller starting point needs team code for something the panel promises | Send a controller message when a knob moves and MIDI is on. The starter drops its own sender in the same PR. |
| 5 | A pattern chain can only be made in the app | A chain is how a beat becomes a song | Hold PATTERN and tap the patterns in order |
| 6 | No way to repeat a hit | Hat rolls and fills are half the fun of a drum machine | With LIVE held, a pad that stays down repeats on every step |
| 7 | The "Effect send" setting of a sound does nothing | A slider that does nothing teaches the wrong lesson | Give the echo its own synth, and send each sound to it by its setting |

**The limit of fix 1.** With the sense pin dead, the box can only tell it is on USB when a computer is talking to it.
On a phone charger or a power-only cable it still looks like batteries, so the volume stays capped at half. That is
the safe side to be wrong on, and at D-Hack the boxes hang off Chromebooks. The real fix is a sense pin that works,
which is a pin-map question for the `313-box-breadboard` repo, not something the engine can guess.

**One owner for MIDI (fix 4).** `firmware/examples/midi_controller.py` sends notes and knob messages from team code
today, whether MIDI is on or not. Once the engine sends the knobs, that starter would send everything twice, and on
different controller numbers (74, 75, 76 against the project's 74, 71, 91). So the same PR turns the starter into
"switch MIDI on in the project, the engine does the sending", and tests that one pad press is one note.

**Fix 7 is waiting for sound I can hear.** The per-sound "Effect send" needs a second synth and a change to how
the echo is wired in `hw.py`. This board has no DAC fitted, so I could not listen to the result, and I am not
rewiring the audio path blind for the same reason I am not touching the sensor code. There is also a question for
the owner in it: today the FX knob's echo works on every sound with no setup. With a real send, a sound only echoes
if its send is up, so either every sound's send starts at full, or the FX knob does nothing until a team raises a
send. Until that is settled the setting stays as it is, doing nothing.

Left alone on purpose:

- `moves.tap` and `hand.colour`. They need the sensors. They stay documented as not built.
- Recording from the box's own keys. The mic is not fitted on this board and a record stops the loop for two seconds.
- Longer patterns, per-step volume and copying a sound between pads. Each one adds a rule a student has to learn.

## New control rules (they go into `docs/box-ux.md` A with their PRs)

**Chain (PATTERN).** Hold PATTERN and tap two or more pattern pads. They play in that order, one bar each, round and
round. The screen says how many bars the chain has. Tapping one pattern on its own picks that pattern and turns the
chain off. Today a pad pressed while a chain runs does not stick, and the box only says "CHAIN ON". That goes away.

**Roll (LIVE).** Hold LIVE while the beat plays, and hold a pad down. It plays again on every step until the pad comes
up, and each hit is recorded. One take is still one undo.

**Knobs over MIDI.** When MIDI is on, each knob sends its controller number as it turns, 0 to 127, whatever layer
the knobs are in. A locked box still sends, like the pads do.

## Where it stands (Nov 18)

| # | Fix | State |
| --- | --- | --- |
| 1 | USB power | Merged (PR 6). On the board the hello message now says `usb_power` true on a laptop. The sense pin floats, so on this board it is not wired to USB power. |
| 2 | Team code values | Merged (PR 7). |
| 3 | First hit | Merged (PR 8). Measured on the board: loading the sound module takes about half a second, building a note 1 ms, and 206 KB is free with everything up. |
| 4 | Knobs over MIDI | Merged (PR 9). On the board, notes and controller messages from the box reach a computer. A knob still has to be turned by hand. |
| 5 | Chain | Merged (PR 10). On the board, a chain set over the live link plays its patterns in order. Holding PATTERN and tapping pads has only run on the pretend box. |
| 6 | Roll | Merged (PR 11). Only on the pretend box so far: it needs a thumb on a pad. |
| 7 | Effect send | Not started. See above. |

Two things came out of the reviews that are bigger than the fix they were found in:

- **MIDI that does not go out** (`lib/box/midiout.py`). On USB a failed write is not an error: it quietly sends too few bytes. Every MIDI message now goes through one sender that notices, keeps the note offs that were lost and sends them when MIDI is back. While the computer is not listening a note can still hold on the synth. It ends as soon as a write gets through again.
- **A late pass of the main loop** (`Engine.tick`). Pad and key events carry the time they happened, and a pass handles events, steps, timed jobs and app commands in the order they happened. Holds are timed by when the key really moved.

## What still needs hands on a box

Nothing below can be checked over the cable. Each is a minute with the box in your hands and the app open.

| Check | What you should see |
| --- | --- |
| Turn each knob with MIDI on, a synth or MIDI monitor listening | Controller 74, 71 and 91, values 0 to 127 |
| Hold PATTERN, tap two or three pattern pads, let go, press PLAY | The patterns play in that order, round and round. The screen says "CHN 3" |
| With a chain running, tap one pattern | It sticks. The screen says "NO CHN" |
| Hold LIVE with the beat playing, hold a pad down for a bar | The pad repeats on every step and the steps stay in the pattern |
| The same, but tap the pad quickly | One hit, not two. If taps double up, `HOLD_MS` in `lib/box/roll.py` wants raising from 200 |
| SHIFT + LIVE after a roll | The whole roll is gone in one undo |
| Tap a mode key, then hold one for half a second | The tap latches the mode, the hold goes back when you let go |
| Two neighbouring pads, one just after the other | Both sound (the roll-off rule now goes by when each was pressed) |
| With a DAC fitted: first pad press after power-on | It sounds at once |
| On a phone charger or power bank | Volume is capped at half. That is the known limit of fix 1 |

## Passed to the app

Two findings live in `app/`, which another session owns:

- Save to box writes the app's copy of the project and never asks the box for its beat first, so steps, recordings and chains made on the box are overwritten. The box sends a `beat` notice whenever its beat changes, and `docs/live-link.md` says the app's copy is stale after one until it sends `dump`.
- Picking the "MIDI controller" starting point loads the code but does not switch MIDI on. The MIDI panel still lets a knob be set to controller 120 to 127. The box refuses those and says why.

## How each change is built

1. Write the test first and watch it fail. Tests run the real engine on the pretend box (`firmware/sim`), so they
   press pads and keys the way a student does.
2. Make it pass with the smallest change, in a pure module where there is logic to test.
3. Run both suites.
4. Open a small pull request that says what changed and why.
5. An adversarial review reads it. I fix what it finds, then merge.
6. Copy the merged code to the board and check it starts clean.

The hardware modules (`hw.py`, `display.py`, `sound.py`) only run on the board. Where a fix touches them, the
decision moves into a pure function that is tested, and the pull request says what was and was not checked on the
board.
