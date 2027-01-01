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
   for a new block from the loud stage, a `Distortion` that boosts and soft clips (see "Gain staging" below). That
   asks the mixer (`audiomixer_mixer_get_buffer` in `shared-module/audiomixer/Mixer.c`). The mixer pulls the whole
   block through the chain at once: echo, the two distortion stages, then the synth, which renders in pieces of up to
   256 samples (`synthio_synth_synthesize`, `SYNTHIO_MAX_DUR`). The block is copied into the empty DMA buffer and the
   channel is turned back on.
5. **The VM services background tasks at loop branches and function returns.** `RUN_BACKGROUND_TASKS` is a VM hook.
   A native call can also service tasks explicitly. When a call holds the VM without servicing them, DMA
   continues to play the queued samples while the refill waits. The Python busy loop kept servicing the
   refill in these tests. A 13 ms stall did not. [VM hook](https://github.com/adafruit/circuitpython/blob/10.3.2/py/circuitpy_mpconfig.h#L466-L470)
6. **If the I2S queue empties, the output repeats the last frame.** The PIO program starts each frame with
   `pull noblock`. If the FIFO is empty, it reuses the previous frame. A gap followed by a jump back to the
   waveform can produce a click. [I2S program](https://github.com/adafruit/circuitpython/blob/10.3.2/ports/raspberrypi/common-hal/audiobusio/I2SOut.c#L21-L44)

## Findings

### Gain staging: a lot of room above the old full volume

One synth note at full volume peaks at about half of full scale: the wave tables reach 32000, and the note's
loudness halves them. Before the loud stage, the volume was the mixer's voice level, 1.0 at most. The starter kick
(recipe volume 0.65) at the boot volume (0.6) then peaked about 15 dB under full scale, and on batteries the box takes
another 6 dB off (`pins.BATTERY_VOLUME_CAP`).

The box now ends `mixer -> loud -> I2S`. The mixer gives each voice one third of full scale (`loudness.MIX_HEADROOM`). That lets the synth with echo,
one recorded clip, and the effects send add up without clipping in the mixer. Up to four clips can ring at once, and
four at their loudest at the same moment can hard clip in the mixer, before the loud stage. At zero volume the mixer mutes every voice.
The loud stage is
one `audiofilters.Distortion` in WAVESHAPE mode with drive 0 (it passes the sound as it is), `soft_clip=True` and the
volume as its `pre_gain`. Knob 3 is linear: half the knob is half the level, and the whole knob is 4 times
(`loudness.MAX_GAIN`, +12 dB) the old full volume. The soft clip is `1 - e^-x`, so a single note at full knob comes
out at about 0.86 of full scale and a busy beat rounds off instead of hard clipping. A quarter turn of the knob is the
old full volume. The build has no compressor or limiter module, so the soft clip is the limiter.

### One mixer block sets the refill budget

`audiomixer.Mixer` splits `buffer_size` into two blocks (`self->len = buffer_size / 2`). The DMA plays one block while
the other waits to be refilled. That gives the background task roughly one block of time before DMA runs
out of blocks. The I2S FIFO can still hold a few frames after DMA stops. For 16-bit mono at 22,050 Hz:

| `buffer_size` | One block | Quiet, 3 s | Original DMA restart counts per 9 stalls, by stall length |
|---|---|---|---|
| 1024 bytes (the original setting) | 11.6 ms | 0 | 4, 7, 10 ms: 0. 13 ms: 5. 17 ms and up: 9 |
| 2048 bytes | 23.2 ms | 0 | up to 22 ms: 0. 29 ms: 3. 44 ms: 9 |
| 4096 bytes (#25) | 46.4 ms | 0 | none, up to 44 ms |

The original counter counted every time the driver entered its refill restart branch. In these runs I used a
steady tone and stalled the VM with a native call. Restarts appeared at 13 ms with 1024 bytes and at 29 ms
with 2048 bytes. I saw none through 44 ms with 4096 bytes. The measured thresholds fit the block lengths.
The discrepancy with the earlier 2048-byte listening runs remains unresolved.

A stall only stops the output when it covers the end of two blocks in a row, so between one and two block
lengths the chance rises with the stall length. That is why 29 ms at 2048 bytes gave 3 of 9, not 9 of 9.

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

### Garbage collection is the call that starves the refill

To find which call holds the VM too long, each engine part was timed and the counter read straight after it, for
30 s of the starter beat at 1024 bytes (original counter, engine from `main` on 2026-11-21):

| Engine part | Calls over 10 ms | Longest | Restarts right after it |
|---|---|---|---|
| Screen refresh (`display.refresh`) | 158 | 63 ms | 0 |
| Garbage collection in the gap between steps | 80 | 17 ms | 36 |
| Drawing (`_draw`) | 1 | 23 ms | 1 |
| Everything else | 0 | 8 ms | 0 |

A screen refresh takes far longer than a block and never caused a restart, so the display code must service
background tasks while it sends. A collection is one native call of 13.7 to 14 ms, 146 to 184 times a minute, and it is
longer than the 11.6 ms block. So the buffer only has to outlast one collection.

Recoveries in 60 s of the starter beat, counted with the revised counter (below) on the engine from #28:

| `buffer_size` | One block | Recoveries in 60 s | Collections |
|---|---|---|---|
| 1024 bytes | 11.6 ms | 59 | 146 |
| 2048 bytes | 23.2 ms | 0 | 156 |

With the original counter the same engine gave 51 at 1024 bytes and 0 at 1536, 2048 and 2560 bytes, and 0 in a
five minute run at 2048 bytes (818 collections, the longest 15.9 ms). #28 moves the engine to 2048 bytes.

### A collection can take twice as long

`bench_audio.py` reports 29 ms for one collection where a plain engine takes 13.7 ms, with only 17 KB more memory
in use (272 KB against 255 KB). The collector keeps a work list of 128 blocks still to trace
(`MICROPY_ALLOC_GC_STACK_SIZE` in `ports/raspberrypi/mpconfigport.h`). When the list overflows, it starts again and
traces every marked block a second time (`gc_deal_with_stack_overflow` in `py/gc.c`), which doubles the time.
The engine object alone has about a hundred attributes, so the box sits near that limit, and a slightly bigger
program tips it over. At 2048 bytes the bench then counts 12 to 16 recoveries in 15 s, where the plain engine
counts none. So a collection is either about 14 ms or about 29 ms, and a fixed buffer has to allow for the long one
or the engine has to notice it (#28).

### In the engine the effects set the timing grid at 1024 bytes

`hw.py` builds the echo and both distortion stages with `buffer_size=1024`, and each effect hands back its whole
buffer per call: 512 samples, 23.2 ms. A 1024-byte mixer block is 256 samples, so every other mixer block is
the second half of an effect buffer made earlier. Through the engine's chain, note starts were therefore on a
23.2 ms grid even with the original 1024-byte mixer. At 2048 bytes the mixer block and the effect buffer are the
same length, and the grid is still 23.2 ms. The blind test below played the synth straight into a mixer with
no effects, so its "11.6 ms" row is a real 11.6 ms grid.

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
| Python `press()`, 11.6 ms blocks (1024 bytes, the original setting) | a little off |
| Python `press()`, 46 ms blocks (4096 bytes, #25) | very off |

So the 4096-byte buffer that removed the dropouts made the beat's timing clearly worse, and exact timing with big
blocks is possible once notes are scheduled by sample in C.

### `synthio.MidiTrack` schedules events at sample positions

`shared-module/synthio/MidiTrack.c` turns each event's delay into a sample count and renders exactly that many samples
before applying the event. It uses integer math, which can round each event delay down by less than a
sample. The relevant model for Phase 3 is splitting the render at the next event inside a buffer.
Two limits to carry into Phase 3: the remaining-samples counter is 16 bits, so a gap of 65,536 samples
(2.97 s at 22,050 Hz) or more wraps without warning; and the synth advances its LFOs by a fixed 256 samples
per render call, so splitting a render at an event makes LFOs and other block inputs run fast.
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
the DAC repeated a sample or that anyone heard a click. The first two tables above used the earlier restart
counter, which also counted a restart when only one channel was late.

The check for "has samples ready" reads the count just loaded into the channel. That value is the reload
value, which reads back at `DBG_TCR`. The first version of the narrower check read `TRANS_COUNT`, which is 0
on an idle channel, so it never counted: 0 of 9 even for 100 ms stalls. The patch now reads `DBG_TCR`. Checked
on the box with a steady tone and the VM stalled in one native call, 9 stalls per cell:

| `buffer_size` | Quiet, 2 s | Recoveries per 9 stalls, by stall length |
|---|---|---|
| 1024 bytes | 0 | 7, 13 ms: 0. 17 ms: 8. 29, 44, 100 ms: 9 |
| 2048 bytes | 0 | 7, 13, 17 ms: 0. 29 ms: 3. 44, 100 ms: 9 |

Zero recoveries is not zero dropouts. A flash write (saving a project) turns interrupts off and pauses every
audio DMA channel (`supervisor_flash_pre_write` in `ports/raspberrypi/supervisor/internal_flash.c`). The output
holds its last frame for the whole write and no restart is counted. The bench does not save, so its count
never covers that case.

From reading the driver, not measured: after both channels drain, the callback loads buffer 0, then buffer 1,
and restarts the channel for buffer 1. The blocks then play in the order n+1, n, n+2. A candidate for a
second patch.

`firmware/tools/bench_audio.py` reports the change in the counter during the beat and shows `-1` when it
is unavailable. Older JSON runs of the same timing workload still compare, with their recovery count
marked unavailable. Build the patched image with `firmware/cpfork/build.sh` and flash a bench box using
the Phase 1 steps.

## Next

- Phase 3: a step clock in C that starts notes on their exact sample, like `MidiTrack`. That can improve relative
  step timing while the large buffer still contributes output latency.
- The long loop passes turned out not to matter: only garbage collection starves the refill. A smaller live
  heap would shorten it (freezing the box's Python modules into the firmware is one way) and allow a smaller
  buffer still.
