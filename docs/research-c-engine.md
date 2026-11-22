# Research plan: a C engine under the Python

A research and teaching track for the 313 Box. The goal is to understand how the box makes sound, measure where it
falls short, then move the time-critical parts into C while teams keep writing Python.

This track is separate from the D-Hack build plan (`docs/build-plan.md`). Nothing here goes on an event box before
the Dec 3 freeze, except Phase 0.

## Why

The beat clicks and stutters on the first box (issue 23). Chasing that showed how the box really spends its time:

| Measured on the first box, 2026-11-21 | Value |
|---|---|
| One audio buffer (512 samples at 22,050 Hz) | 23 ms |
| Whole audio chain (synth, drive, lo-fi, echo, send, mixer) | about 8% of one core |
| Second core | idle |
| One pass of the Python main loop | 3.4 ms on average |
| Step played late, typical | about 1 ms |
| Step played late, 95th percentile | 10 to 13 ms |
| Step played late, worst | 100 to 200 ms |
| Garbage collection, one call | 13 to 14 ms |
| Screen send, typical | about 13 ms |
| Screen send, worst | 47 to 64 ms |

Two things stand out. The sound itself is cheap and already made in C. The trouble is the control layer: Python
decides when each hit fires, and one long Python-side call can hold up everything, including the audio refill.

## A reference design: DSPi

DSPi is open audio firmware for the same RP2350 chip, written in plain C. It is an audio processor (a USB sound card
with EQ and crossovers), not an instrument, and it has no Python. It shows what the chip can do and how others
arrange the work.

| | DSPi on the RP2350 | 313 Box today |
|---|---|---|
| Channels | 8 in, 9 out | 1 out |
| Sample rate | up to 96 kHz | 22 kHz |
| Processing | 170 EQ bands, crossovers, limiter and more | 2 distortion stages, echo |
| Output latency | 0.67 to 8 ms, 4 ms by default | 23 ms per buffer |

Ideas to study, each tied to a phase below:

- **Core split.** One core takes USB, control and the early processing. The other is a dedicated audio worker.
  (Phase 4)
- **Output that never waits on software.** Output plays from free-running DMA rings fed by PIO, with no interrupts
  in the output path. (Phases 2 and 4)
- **A proper 1-bit output.** A delta-sigma modulator at 256 times oversampling, on the second core, into a simple
  RC filter. (Phase 5)
- **A clock picked for audio.** It runs the chip at 307.2 MHz so the audio clock dividers are whole numbers.
  (Phase 2)
- **USB sound card.** It shows up as an audio device with no driver. (Phase 5)

Two cautions. DSPi is GPL-3.0: read it to learn, but do not copy its code into the box firmware, which builds on
MIT-licensed CircuitPython. And the core split and DMA details above come from its README, not from reading the
source: confirm them there before relying on them.

## Questions to answer

1. What exactly makes the click: a late buffer refill, a late step, or something else? (Phase 0)
2. How much slack does the audio refill really have on this chip and this CircuitPython version? (Phase 2)
3. Can steps fire on the exact sample while teams still write plain Python hooks? (Phase 3)
4. Can audio run on the second core, so nothing on the first core can interrupt it? (Phase 4)
5. With that headroom, what can the box do that a Pico-class board is not expected to do? (Phase 5)

## Rules for this track

- Teams still write Python in `my_box.py`. Nothing in `docs/box-api.md` may get harder to use.
- Measure first, change second, measure again. Every phase ends with numbers, not an impression.
- Each phase leaves something that teaches: a short write-up or a lesson in `firmware/lessons/`.
- The pure Python modules and their CPython tests stay. C replaces only what has to be on time.
- A way back always exists: keep the stock firmware file and the stock engine ready to flash.

## Phases

### Phase 0: finish the diagnosis (stock firmware, now)

- Run the stall test: a steady tone with loop stalls of 4 to 44 ms. Note the first stall length that clicks.
- Try a bigger mixer buffer (2048, then 4096). Common practice for CircuitPython synth projects is 2048; the box
  uses 1024. Measure the click count and the extra pad-to-sound delay.
- Shorten the long calls: find which screen sends blow the 12 ms budget, and split work so no single call is long.
- Done when: issue 23 has a confirmed cause, a fix is merged, and five minutes of beat play clean on the box.

### Phase 1: build the firmware ourselves

- Build stock CircuitPython for the `waveshare_rp2350_plus` board from source and flash it. Change nothing yet.
- Confirm the box behaves the same as with the downloaded build (`box_check.py` passes, same timing numbers).
- Write `firmware/tools/bench_audio.py`: one script that prints the table above, so every later change is compared
  the same way.
- Done when: a home-built firmware runs the engine, and the bench numbers match the stock ones.

### Phase 2: read and map the audio path

- Read the audio code in the CircuitPython source: the DMA output, the background callbacks, the mixer, `synthio`.
  Write down, with file names, who fills which buffer, when, and what happens when a refill is late.
- Add a counter for late refills to our build and expose it to Python. This is the key tool: it makes clicks
  countable without anyone listening.
- Check first: does `synthio.MidiTrack` already play events on exact samples? If so, it is the model for Phase 3.
- Measure the real sample rate at the DAC pins. 22,050 Hz may not divide evenly from the chip's clock, so the box
  may play slightly sharp or flat. DSPi picks its system clock to avoid this.
- Compare our output path with DSPi's free-running DMA rings: what would have to change for the output to keep
  going while Python is busy?
- Done when: a write-up explains the path from `synth.press()` to the DAC pin, and the counter reports zero on a
  quiet box and a known number under a forced stall.

### Phase 3: a step clock in C

- Idea: Python no longer fires hits itself. It hands C a short list ahead of time: play these notes at this sample
  time. C fires them inside the audio code, on the exact sample.
- The Python engine keeps the pattern data, the modes, the screen and the hooks. It tops up the list every pass.
- Live pad hits still go through Python (one loop pass of delay). Measure that delay; do not guess it.
- Team hooks (`on_step`, `on_pad`) are called after the fact, as today.
- Done when: step lateness at the 95th percentile is under 1 ms, and a `time.sleep(0.2)` in team code no longer
  moves the beat.

### Phase 4: audio on the second core

- Idea: the second core does nothing but make sound. Garbage collection and screen sends on the first core can no
  longer starve it.
- Check first: how other CircuitPython C modules use the second core on this chip family, and what they had to
  avoid. Read how DSPi splits its two cores and hands audio between them.
- Known hazards: the second core must never touch Python objects (the memory manager is not safe across cores);
  data crosses by a small lock-free queue; flash writes pause the other core, so saving a project may still click.
- Done when: the late-refill counter stays at zero through forced 100 ms stalls on the first core.

### Phase 5: showpieces

Pick one or two after Phases 3 and 4, based on what the numbers allow:

- **Four ways to make sound** (lesson): students hear each step up and learn why it is better.

  | Step | Who sets each sample | What it teaches | Model to study |
  |---|---|---|---|
  | 1 | A Python loop, tuned by ear | Why software timing drifts | antirez's post |
  | 2 | An interrupt on every PWM wrap, in C | An interrupt cuts in ahead of the main loop, so nothing starves it. But about 8 bits at 11 kHz is the limit | `pico-pwm-audio` (MIT, about 70 lines) |
  | 3 | PIO and DMA, with noise shaping | How a 1-bit output beats that limit | DSPi's 1-bit output |
  | 4 | A DAC over I2S, fed from buffers | Real quality, and why buffers can run dry | The box itself |

  Step 2 also shows why a DAC exists. The carrier rate times the number of levels equals the counter clock: 88 kHz
  times 251 is 22 MHz. 12-bit sound would pull the carrier down to about 5 kHz, which is heard as a whine. The box
  already has a PWM path for boards with no DAC (`AUDIO_OUT = "pwm"` in `pins.py`), so steps 1 and 2 can run on it.
- **The box as a USB sound card**: plug it into a laptop and record it straight into a music program, no cable.
  Check first whether CircuitPython can do this or it needs our own firmware.
- **New voices with the FPU**: plucked-string and drum models, FM voices. Others reach 10 FM voices at 44.1 kHz on
  this chip.
- **Beatbox to pattern**: tap or beatbox into the mic, the box writes the pattern. Needs the mic working first (it
  reads zeros on the first board).
- **Live scope**: the box streams its real output waveform to the app.

## Decision point after Phase 1

Three ways to carry C, to be compared with real build experience:

| Path | For | Against |
|---|---|---|
| Custom CircuitPython build with our own C module | Keeps `synthio`, the USB drive, the app's save flow and all engine code | We maintain a fork and a firmware file per board |
| MicroPython with C modules | Threads on the second core, native code emitters | No `synthio`; the engine's audio and the app's save flow need rework |
| Plain C firmware with a small Python-like hook layer | Fastest, full control | Teams lose real Python; most of the engine is rewritten |

The first path is the default unless Phase 1 shows a blocker.

## How we will know it worked

| Measure | Today | Target |
|---|---|---|
| Late refills in 5 minutes of play | not countable yet | 0 |
| Step lateness, 95th percentile | 10 to 13 ms | under 1 ms |
| Step lateness, worst | 100 to 200 ms | under 5 ms |
| Pad to sound | not measured | measured, then 15 ms or less |
| Team code sleeps 200 ms | beat stalls | beat does not move |

## Risks

- **Fork upkeep.** A custom firmware must be rebuilt for each CircuitPython release we move to.
- **Hardware not yet proven.** The speaker path, the mic and the sensors are still untested on the first board.
- **Scope.** Phases 3 and 4 are real firmware work. They must not delay the event build.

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
