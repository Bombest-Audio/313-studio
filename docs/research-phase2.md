# Phase 2: how a note gets from Python to the speaker

Part of the C engine research plan (`docs/research-c-engine.md`). Goal: read the audio path in the CircuitPython
source, explain the dropouts in issue #23 from the code, and make dropouts countable without anyone listening. Done
on the first box on 2026-11-21, with CircuitPython 10.3.2 built from source (Phase 1).

## The path

File names are inside the CircuitPython source tree.

1. **Python asks for a note.** The engine calls `hw.play_notes()`, which calls `synthio.Synthesizer.press()`. That
   only adds the note to the synth's list. No sound is made yet.
2. **The DMA plays blocks, two channels taking turns.** `ports/raspberrypi/audio_dma.c` claims two DMA channels and
   chains them: when one finishes, the other starts. Each one copies one block of samples into the I2S state
   machine's input queue, as fast as the I2S clock asks for them.
3. **A finished block raises an interrupt.** `audio_dma_irq_handler` (in RAM, runs at once) marks the channel as
   empty, turns that channel off so it cannot replay stale data, and queues a background task.
4. **The refill is a background task.** `dma_callback_fun` calls `audio_dma_load_next_block`, which asks the mixer
   for a new block (`audiomixer_mixer_get_buffer` in `shared-module/audiomixer/Mixer.c`). The mixer pulls the whole
   block through the chain at once: echo, the two distortion stages, then the synth, which renders in pieces of up to
   256 samples (`synthio_synth_synthesize`, `SYNTHIO_MAX_DUR`). The block is copied into the empty DMA buffer and the
   channel is turned back on.
5. **Background tasks run between Python bytecodes.** `RUN_BACKGROUND_TASKS` is the VM's loop hook
   (`py/circuitpy_mpconfig.h`). It does not run inside a long C call: a garbage collection (`py/gc.c`), a screen send
   over I2C, or any single built-in that takes a while. That is why a plain Python busy loop never caused a dropout in
   the tests, but one 13 ms call did.
6. **If the refill is late, the output holds still.** The I2S program (`common-hal/audiobusio/I2SOut.c`) starts each
   frame with `pull noblock`: with nothing new in its queue it sends the last sample again. The sound flatlines until
   the refill lands and the DMA is restarted. The jump back to real audio is the click.

## Findings

### The slack is one mixer block, which is half the buffer

`audiomixer.Mixer` splits `buffer_size` into two blocks (`self->len = buffer_size / 2`). The DMA plays one block while
the other waits to be refilled, so one block is all the time a refill can be late. For 16-bit mono at 22,050 Hz:

| `buffer_size` | One block | Quiet, 3 s | Dropouts per 9 stalls, by stall length |
|---|---|---|---|
| 1024 bytes (as shipped) | 11.6 ms | 0 | 4, 7, 10 ms: 0. 13 ms: 5. 17 ms and up: 9 |
| 2048 bytes | 23.2 ms | 0 | up to 22 ms: 0. 29 ms: 3. 44 ms: 9 |
| 4096 bytes (#25) | 46.4 ms | 0 | none, up to 44 ms |

These counts come from the new counter (below), with a steady tone and the loop frozen in one C call. They match
what was heard: 1024 bytes dropped out from the 13 ms stalls, 4096 bytes never. The 2048 result looked strange by ear
earlier; the counter shows it behaves exactly as the block size predicts, and the odd run was most likely the loose
DAC wire.

### The engine needs the 4096-byte buffer

The real engine playing the starter beat for 30 s, dropouts counted:

| `buffer_size` | Dropouts in 30 s | Worst loop pass |
|---|---|---|
| 1024 bytes | 76 | 57 ms |
| 2048 bytes | 18, 19 (two runs) | 56 to 59 ms |
| 4096 bytes | 0, 0 (two runs) | 57 to 61 ms |

The engine has loop passes of up to about 60 ms (screen sends, drawing and garbage collection landing together).
Only a 46 ms block rides those out, mostly because a long pass is rarely one single C call. Shortening the longest
passes is what would let the box go back to a smaller buffer.

### The bigger buffer costs delay and timing precision

The timing cost was confirmed in a blind listening test (below). The delay is from the code, not measured:

- **Pad delay.** A press can only change blocks made after it. One block is playing and the next is already made, so
  a pad hit is heard 1 to 2 blocks later: 46 to 93 ms with 4096 bytes, 12 to 23 ms with 1024.
- **Note timing.** The synth has no idea when inside a block a press happened. Every note starts at the beginning of
  the next block it lands in, so steps are rounded to block boundaries: up to 46 ms off with 4096 bytes. At 120 BPM a
  16th note is 125 ms, so a steady hi-hat sounds uneven.

**Blind test.** A steady tick at 16th notes, 120 BPM, timed by an allocation-free Python loop (dispatch late by
0 ms at the 95th percentile, no dropouts), in three set-ups in hidden order:

| Set-up | Heard as |
|---|---|
| `synthio.MidiTrack`, events on exact samples, 46 ms blocks | even |
| Python `press()`, 11.6 ms blocks (1024 bytes, as shipped) | a little off |
| Python `press()`, 46 ms blocks (4096 bytes, #25) | very off |

So the 4096-byte buffer that removed the dropouts made the beat's timing clearly worse, and exact timing with big
blocks is possible once notes are scheduled by sample in C.

### `synthio.MidiTrack` already does sample-accurate timing

`shared-module/synthio/MidiTrack.c` turns each event's delay into a sample count and renders exactly that many samples
before applying the event. Its notes start on the right sample whatever the buffer size. It plays a fixed MIDI track,
so the engine cannot use it directly, but it is the model for Phase 3: a step clock that renders up to each step's
sample and starts its notes there.

### The real sample rate is 22,048.3 Hz

The I2S state machine runs at 6 clocks per bit, 32 bits per frame. At 150 MHz that needs a divider of 35.43, which the
PIO approximates as 35 + 111/256 (`common_hal_rp2pio_statemachine_set_frequency` rounds up). The result is 22,048.3 Hz,
77 ppm flat: far too small to hear. The fractional divider adds 6.7 ns of jitter to the bit clock, which the PCM5102A's
own clock recovery absorbs.

### How DSPi avoids the problem

DSPi (see the research plan) feeds its outputs from free-running DMA rings, with processing on a dedicated core. Its
output never waits on a background task that Python code can hold up. In CircuitPython the refill shares the core and
the queue with everything else, so any long call on that core can starve it. Phase 4 (audio on the second core) is the
same fix in this setup.

## The counter

`firmware/cpfork/patches/0001-i2sout-underrun-counter.patch` adds `audiobusio.I2SOut.underruns`. The refill code
already restarts the DMA whenever both blocks drained before it ran; the patch counts those restarts. Other ports
report 0. Build with `firmware/cpfork/build.sh`, flash as in Phase 1.

`firmware/tools/bench_audio.py` now reports dropouts during the beat on this firmware (-1 on stock). On the box with
the 4096-byte buffer it reports 0.

## Answers to the plan's first two questions

1. **What makes the click?** A late refill. One C call longer than one mixer block (11.6 ms as shipped) stops the
   output; the I2S repeats its last sample, and the jump back is the click. Step lateness is a separate, smaller issue
   that nobody heard once the dropouts were gone.
2. **How much slack does the refill have?** One mixer block: `buffer_size / 4` samples for 16-bit mono, so 11.6 ms at
   1024 bytes and 46.4 ms at 4096 bytes.

## Next

- Phase 3: a step clock in C that starts notes on their exact sample, like `MidiTrack`. That removes the timing cost
  of a big buffer; only live pad delay would remain tied to it.
- Find the 30 to 60 ms loop passes and split them, so a smaller buffer becomes possible.
