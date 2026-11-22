# Research plan: a C engine under the Python

A research and teaching track for the 313 Box. The goal is to understand how the box makes sound, measure where it
falls short, then move the time-critical parts into C while teams keep writing Python.

This track is separate from the D-Hack build plan (`docs/build-plan.md`). Event boxes run stock CircuitPython.
Research firmware goes on a bench box only.

**Status, 2026-11-21.** Phases 0, 1 and 2 are done: `docs/research-phase1.md`, `docs/research-phase2.md`, issue #23.
Phase 3a is half done (`docs/research-phase3a.md`): a bigger work list for the collector stops a long list from
doubling the collection. The lessons in `docs/lessons.md` teach what all of this found.

This page is written for mentors and curious students. "Words used here", at the end, explains the terms.

## What the first three phases found

| Measured on the first box | Value |
|---|---|
| The whole audio chain (synth, drive, lo-fi, echo, send, mixer) | about 5% of one core |
| Second core | not used (from the source, not measured) |
| One garbage collection, starter project | 13.3 to 14 ms |
| One garbage collection when team code keeps one 200-item list | 26.5 to 27 ms |
| Collections while the beat plays | 161 a minute |
| Step sent late by Python, 95th percentile | 8 to 10 ms |
| Screen refresh, worst | 17 to 18 ms in the bench, up to 63 ms seen |
| Room before a dropout: one mixer block | 46 ms (4096 bytes, on `main`). Was 11.6 ms (1024 bytes) |
| Note start rounded to the next block | up to 46 ms |
| Pad to sound | not measured. From the code: 46 to 93 ms plus one loop pass |

Four things stand out.

1. **The sound is cheap, and already made in C.** The processor is not short of time.
2. **A dropout is a garbage collection that outlasts one block of sound.** The refill of the audio buffer only runs
   between Python steps, and a collection is one long step. Screen refreshes take longer and never caused a
   dropout: the display code lets the refill run.
3. **A collection takes 14 ms, or twice that.** The collector keeps a work list of 128 blocks. One object that holds
   more than that (a 200-item list) overflows it, and the collector then traces everything a second time. So the
   box needs blocks longer than 27 ms, which is why `main` uses 46 ms blocks.
4. **A note pressed from Python starts at the next block.** So the long blocks that stop the dropouts make the beat
   uneven. A blind listening test heard a steady tick as "very off" with 46 ms blocks and "even" when the notes
   were placed on their exact samples.

So the box on `main` is clean but loose. The rest of this plan is about getting both.

## A reference design: DSPi

DSPi is open audio firmware for the same RP2350 chip, written in plain C. It is an audio processor (a USB sound card
with EQ and crossovers), not an instrument, and it has no Python. It shows what the chip can do and how others
arrange the work.

| | DSPi on the RP2350 | 313 Box today |
|---|---|---|
| Channels | 8 in, 9 out | 1 out |
| Sample rate | up to 96 kHz | 22 kHz |
| Processing | 170 EQ bands, crossovers, limiter and more | 2 distortion stages, echo |
| Latency | output 0.67 to 8 ms, 4 ms by default | pad to sound 46 to 93 ms (from the code) |

Ideas to study, each tied to a phase below:

- **Core split.** One core takes USB, control, the early processing and two of the outputs. The other runs the
  extra outputs or the 1-bit modulator. (Phase 4)
- **Output that never waits on software.** Output plays through PIO from free-running DMA rings, with no interrupts
  in the output path. A late producer makes a ring replay old sound, so this moves the glitch and does not remove
  it. (Phase 4)
- **A proper 1-bit output.** A delta-sigma modulator at 256 times oversampling, on the second core, into a simple
  RC filter. (Phase 5)
- **A clock picked for audio.** It runs the chip at 307.2 MHz, about twice the stock speed, so the audio clock
  dividers are whole numbers. Phase 2 found the box is 78 parts per million flat at the stock clock, too small to
  hear, so the box does not need this.
- **USB sound card.** It shows up as an audio device with no driver. (Phase 5)

Two cautions. DSPi is GPL-3.0: read it to learn, but do not copy its code into the box firmware, which builds on
MIT-licensed CircuitPython. And these details come from its README, not from reading the source: confirm them there
before relying on them.

## Questions

1. What makes the click? **Answered:** a garbage collection that outlasts one mixer block (Phase 2, #28).
2. How much room does the refill have? **Answered:** one mixer block, a quarter of `buffer_size` in samples.
3. Can a collection be made short enough for small blocks again? (Phase 3a)
4. Can steps start on their exact sample while teams still write plain Python hooks? (Phase 3b)
5. Can audio run on the second core, so a long call on the first core cannot starve it? (Phase 4)
6. With that headroom, what can the box do that a board this size is not expected to do? (Phase 5)

## Rules for this track

- Teams still write Python in `my_box.py`. Nothing in `docs/box-api.md` may get harder to use.
- Measure first, change second, measure again. Every phase ends with numbers.
- Each phase leaves something that teaches: a short write-up, and a lesson in `app/public/lessons/` when it fits.
- The pure Python modules and their CPython tests stay. C replaces only what has to be on time.
- A way back always exists: keep the stock firmware file and the stock engine ready to flash.
- Try to break each fix before trusting it. The 23 ms buffer passed every test with the starter project and failed
  as soon as team code kept a long list.

## Phases

### Phase 0: diagnosis (done)

- Cause: a late audio refill. One collection longer than one mixer block stops the output.
- Shipped on `main`: a 4096-byte mixer buffer; the engine times each collection, waits for a gap that long, and logs
  if one is too long even for this buffer; the sequencer makes no garbage on passes with no step due.
- Cost: notes start on a 46 ms grid.

### Phase 1: build the firmware ourselves (done)

CircuitPython 10.3.2 builds from source in under two minutes and measures the same as the download.
`firmware/tools/bench_audio.py` compares runs. `firmware/cpfork/build.sh` builds the research firmware.

### Phase 2: map the audio path and count dropouts (done)

`audiobusio.I2SOut.dma_refill_recoveries` counts the times both audio blocks ran dry. The write-up traces a note
from `synth.press()` to the pin. Limits to remember: a flash write pauses the audio with interrupts off and is not
counted, and the counter is on the research firmware only.

### Phase 3a: make the collection short

The cheapest way to a tighter beat, and it needs no change to how notes are played.

- Raise the collector's work list (`MICROPY_ALLOC_GC_STACK_SIZE`, 128 today) in the research firmware, and see
  whether the 200-item list still doubles the collection.
- Freeze the box's Python modules into the firmware, so their code is not in the memory the collector has to trace.
  Measure the collection again.
- Done when: with a 200-item list and a 1,000-item list in team code, the longest collection in five minutes of beat
  is under 10 ms, and a 2048-byte buffer counts zero recoveries. Or: a write-up of why that cannot be reached.

### Phase 3b: a step clock in C

- Idea: C holds the playing pattern as a step table and starts its notes on the exact sample, the way
  `synthio.MidiTrack` does. Python edits the table. An edit takes effect on the next step that has not been
  rendered yet.
- The Python engine keeps the pattern data, the modes, the screen and the hooks.
- Live pad hits still go through Python: one loop pass plus one to two mixer blocks. Measure it.
- Team hooks (`on_pad`, `every`) run as today. `box.beat.step` reads the step C last started.
- Two limits found in `MidiTrack`: its remaining-samples counter is 16 bits, so a gap of 2.97 s or more wraps; and
  the synth advances its LFOs by a fixed 256 samples per render call, so splitting a render at an event makes them
  run fast. Both need handling.
- A long collection still pauses the refill, and the step clock with it. Phase 3a or Phase 4 deals with that.
- Done when: over five minutes of the starter beat at 120 and 180 BPM, a counter in C shows zero events that
  arrived after their sample, and a blind listener hears a 16th-note tick as even with the 4096-byte buffer. Both
  must still hold with a `time.sleep(0.2)` in an `@box.every` hook.

### Phase 4: audio on the second core

- Idea: the second core does nothing but make sound, so a long call on the first core cannot starve it.
- Hazards, checked in CircuitPython 10.3.2:
  - `synthio` reads Python objects while it renders (each note, its waveform, its envelope), and CircuitPython has
    no thread support, so nothing locks the memory. The second core needs a renderer that reads only plain C data,
    or this phase does not keep `synthio`.
  - Code on the second core must live in RAM. A flash write makes flash unreadable for both cores, and the audio
    code is in flash today. USB host (`common-hal/usb_host/Port.c`) is the model, and the build already checks it.
  - A flash write turns interrupts off and pauses every audio channel. Saving a project stops the sound until that
    changes too.
  - USB host also wants the second core: turn it off in our build.
  - Data crosses by a small queue that needs no lock.
- Done when: with the mixer back at 1024 bytes, a dropout counter in the new output path stays at 0 through nine
  frozen calls each of 50, 100 and 200 ms on the first core. Report a project save separately.

### Phase 5: showpieces

Pick one or two after Phases 3 and 4, based on what the numbers allow:

- **Four ways to make sound** (the lesson exists as an animation; this makes it real on a bench box):

  | Step | Who sets each sample | What it teaches | Model to study |
  |---|---|---|---|
  | 1 | A Python loop, tuned by ear | Why software timing drifts | antirez's post |
  | 2 | An interrupt on every PWM cycle, in C | An interrupt cuts in ahead of the main loop, so a busy loop cannot make it late | `pico-pwm-audio` (MIT, about 70 lines) |
  | 3 | PIO and DMA, with noise shaping | How a 1-bit output gets many levels from two | DSPi's 1-bit output |
  | 4 | A DAC over I2S, fed from buffers | Real quality, and why buffers can run dry | The box itself |

  Step 2 also shows why a DAC exists. The switching rate times the number of levels equals the counter clock. At
  the chip's 150 MHz, 10 bits gives 146,000 switches a second (what CircuitPython's own PWM output uses), 12 bits
  gives 37,000, and 16 bits gives 2,300, which is heard as a whine. Step 1 runs on the box's PWM pin
  (`AUDIO_OUT = "pwm"` in `pins.py`, bench only, one jumper). Step 2 needs a small C program flashed in place of
  CircuitPython; flash the stock file to go back.
- **The box as a USB sound card.** CircuitPython 10.3.2 has `usb_audio`. Check that it fits beside USB MIDI and
  serial, and whether the mixer can feed it and the DAC together.
- **New voices with the FPU.** Plucked-string and drum models, FM voices. FM synth ports exist for this chip family
  (see Background reading); measure how many voices fit here.
- **Beatbox to pattern.** Tap or beatbox into the mic, the box writes the pattern. Needs the mic working first.
- **Live scope.** The box streams its real output waveform to the app.

## The firmware path

Decided after Phase 1: a custom CircuitPython build with our own patches (`firmware/cpfork/`). It keeps `synthio`,
the USB drive, the app's save flow and all engine code. The cost is one fork and one firmware file to keep up.
MicroPython with C modules, or plain C with a small hook layer, would each mean rewriting the engine or losing real
Python for teams.

## How we will know it worked

| Measure | Today | Target |
|---|---|---|
| Recoveries in 5 minutes of beat, starter project | 0 at 4096 bytes | 0 at 1024 bytes |
| Longest collection with a 200-item list in team code | 27 ms | under 10 ms (Phase 3a) |
| Note start against its due sample | up to 46 ms late | 0 samples (Phase 3b) |
| Events that reach C after their sample, 5 minutes | not countable yet | 0 |
| Pad to sound | not measured | measured; then a target, with its phase |
| A 200 ms sleep in team code | the beat stalls | the beat does not move |

## Risks

- **Fork upkeep.** The research firmware must be rebuilt for each CircuitPython release we move to.
- **Hardware not yet proven.** On the first board the speaker is silent, the mic reads zeros, and no motion or hand
  sensor is fitted.
- **Scope.** This track must not take time the event build needs. Before the Dec 3 freeze, only changes that are
  measured safe on a real box go onto `main`.

## Words used here

- **Block**: a short run of sound samples made in one go. The box plays one while the next is made.
- **Garbage collection**: Python stopping to clear out things nobody uses any more.
- **DMA**: a part of the chip that copies data to a device by itself, so the processor does not have to.
- **PIO**: a tiny programmable part of this chip that can switch pins with exact timing.
- **I2S**: three wires that carry sound as numbers from the chip to the DAC.
- **DAC**: the chip that turns numbers into a voltage for the amplifier.
- **Interrupt**: a signal that makes the processor drop what it is doing for a moment.
- **FPU**: a part of the processor that does decimal maths fast.
- **95th percentile**: the value that 95 of 100 measurements stay under.

## Background reading

- antirez, "Playing audio files in a Pi Pico without a DAC" (PWM audio timed by a MicroPython loop):
  https://antirez.com/news/143
- `pico-pwm-audio`, PWM audio in C timed by the PWM wrap interrupt (MIT): https://github.com/rgrosset/pico-pwm-audio
- picodexed and Pico2Dexed (FM synth ports for the Pico and Pico 2)
- zeptocore (`schollz/_core`), a sample player for the Pico written in C
- DSPi, an audio processor that uses fixed-point math on the RP2040 and float on the RP2350 (GPL-3.0):
  https://github.com/WeebLabs/DSPi
- todbot's `circuitpython-synthio-tricks` (mixer buffer advice)
- "Extending CircuitPython" (how to add a C module)
