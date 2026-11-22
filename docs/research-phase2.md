# Phase 2: how a note gets from Python to the speaker

Part of the [C engine research plan](https://github.com/Bombest-Audio/313-studio/pull/24). I traced the
CircuitPython audio path and looked for a signal that could explain the clicks in #23. The measurements below
came from the first box on 2026-11-21, using CircuitPython 10.3.2 built from source.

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
5. **The VM services background tasks between bytecodes.** `RUN_BACKGROUND_TASKS` is a VM loop hook.
   A native call can also service tasks explicitly. When a call holds the VM without servicing them, DMA
   continues to play the queued samples while the refill waits. The Python busy loop kept servicing the
   refill in these tests. A 13 ms stall did not. [VM hook](https://github.com/adafruit/circuitpython/blob/10.3.2/py/circuitpy_mpconfig.h#L466-L470)
6. **If the I2S queue empties, the output repeats the last frame.** The PIO program starts each frame with
   `pull noblock`. If the FIFO is empty, it reuses the previous frame. A gap followed by a jump back to the
   waveform can produce a click. [I2S program](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/audiobusio/I2SOut.c#L21-L44)

## Findings

### One mixer block sets the refill budget

`audiomixer.Mixer` splits `buffer_size` into two blocks (`self->len = buffer_size / 2`). The DMA plays one block while
the other waits to be refilled. That gives the background task roughly one block of time before DMA runs
out of blocks. The I2S FIFO can still hold a few frames after DMA stops. For 16-bit mono at 22,050 Hz:

| `buffer_size` | One block | Quiet, 3 s | Original DMA restart counts per 9 stalls, by stall length |
|---|---|---|---|
| 1024 bytes (as shipped) | 11.6 ms | 0 | 4, 7, 10 ms: 0. 13 ms: 5. 17 ms and up: 9 |
| 2048 bytes | 23.2 ms | 0 | up to 22 ms: 0. 29 ms: 3. 44 ms: 9 |
| 4096 bytes (#25) | 46.4 ms | 0 | none, up to 44 ms |

The original counter counted every time the driver entered its refill restart branch. In these runs I used a
steady tone and stalled the VM with a native call. Restarts appeared at 13 ms with 1024 bytes and at 29 ms
with 2048 bytes. I saw none through 44 ms with 4096 bytes. The measured thresholds fit the block lengths.
The discrepancy with the earlier 2048-byte listening runs remains unresolved.

### The larger buffer reduced refill restarts

Original DMA restart counts with the real engine playing the starter beat for 30 s:

| `buffer_size` | Original DMA restarts in 30 s | Worst loop pass |
|---|---|---|
| 1024 bytes | 76 | 57 ms |
| 2048 bytes | 18, 19 (two runs) | 56 to 59 ms |
| 4096 bytes | 0, 0 (two runs) | 57 to 61 ms |

The engine has loop passes of up to about 60 ms (screen sends, drawing and garbage collection landing together).
4096 bytes gave zero recorded restarts in those two runs. A loop pass can contain several native calls,
with time for a refill between them. Its total length alone cannot predict a dropout.

### The bigger buffer costs delay and timing precision

The blind listening test below found a timing difference. The following estimates come from the output path:

- **Pad delay.** The press can only change samples the synth has yet to render. With one DMA block playing and
  the next queued, waiting for already-rendered audio can contribute roughly one to two blocks of delay.
  That is about 46 to 93 ms at 4096 bytes and 12 to 23 ms at 1024 bytes. The estimates exclude input polling,
  effects buffering and the rest of the output path. End-to-end pad delay remains unmeasured.
- **Note timing.** The mixer pulls new blocks from the synth and effects in bursts. A Python press can miss a
  refill and wait about one more block, which is about 46 ms at 4096 bytes. The synth and effects can buffer
  smaller spans internally, so the mixer block boundary alone does not determine the exact onset.

**Blind test.** A steady tick at 16th notes, 120 BPM, timed by an allocation-free Python loop (dispatch late by
0 ms at the 95th percentile, with no recorded DMA restarts), in three set-ups in hidden order:

| Set-up | Heard as |
|---|---|
| `synthio.MidiTrack`, events on exact samples, 46 ms blocks | even |
| Python `press()`, 11.6 ms blocks (1024 bytes, as shipped) | a little off |
| Python `press()`, 46 ms blocks (4096 bytes, #25) | very off |

So the 4096-byte buffer that removed the dropouts made the beat's timing clearly worse, and exact timing with big
blocks is possible once notes are scheduled by sample in C.

### `synthio.MidiTrack` schedules events at sample positions

`shared-module/synthio/MidiTrack.c` turns each event's delay into a sample count and renders exactly that many samples
before applying the event. It uses integer math, which can round each event delay down by less than a
sample. The relevant model for Phase 3 is splitting the render at the next event inside a buffer.
[MIDI track source](https://github.com/adafruit/circuitpython/blob/10.3.2/shared-module/synthio/MidiTrack.c#L30-L86)

### The real sample rate is 22,048.3 Hz

The I2S state machine runs at 6 clocks per bit, 32 bits per frame. At 150 MHz that needs a divider of 35.43, which the
PIO approximates as 35 + 111/256 (`common_hal_rp2pio_statemachine_set_frequency` rounds up). The result is 22,048.3 Hz,
about 78 parts per million below the target. This is calculated from the PIO divider at a 150 MHz system
clock. [I2S clock setup](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/audiobusio/I2SOut.c#L351-L372)
and [PIO divider](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/rp2pio/StateMachine.c#L916-L932).

### How DSPi avoids the problem

The research plan uses DSPi as a reference for separating audio from the Python workload. Phase 4 can use
that separation to remove Python's long calls from the refill path. The audio core still needs to meet its
own refill deadlines.

## The counter

The research patch adds the read-only `audiobusio.I2SOut.dma_refill_recoveries` property. It counts a
refill restart during active playback when both DMA channels are idle and the channel being restarted
has samples ready. The property is absent on stock CircuitPython and returns `None` on patched ports
without support. The count is cumulative per object and wraps at 32 bits.

DMA recovery is a software signal. The PIO FIFO can bridge a short gap, so a recovery does not prove that
the DAC repeated a sample or that anyone heard a click. The tables above used the earlier restart
counter. They predate the narrower recovery check.

`firmware/tools/bench_audio.py` reports the change in the counter during the beat and shows `-1` when it
is unavailable. Older JSON runs of the same timing workload still compare, with their recovery count
marked unavailable. Build the patched image with `firmware/cpfork/build.sh` and flash a bench box using
the Phase 1 steps.

## Next

- Phase 3: a step clock in C that starts notes on their exact sample, like `MidiTrack`. That can improve relative
  step timing while the large buffer still contributes output latency.
- Find the 30 to 60 ms loop passes and split them, so a smaller buffer becomes possible.
