# Sound and garbage collection on the RP2350

A source map for the [C engine research track](research-c-engine.md) and [Phase 3a measurements](research-phase3a.md).
Paths and line numbers refer to [CircuitPython 10.3.2 at the pinned revision](https://github.com/adafruit/circuitpython/tree/b443389ed800401ba01a96bfbe0eb623b28f5bfd)
with the [research patches](../firmware/cpfork/README.md) applied for `waveshare_rp2350_plus`. Patched files may have
different line numbers in the upstream tree. The ranked changes below are ideas to test.

The sound trace follows the I2S path and starts with a direct synth-to-mixer connection. On the box, the synth
usually reaches the mixer through drive, lo-fi, or echo stages. When those stages are unavailable, the engine
uses the dry path. The box also supports PWM output. See the [box audio setup](../firmware/CIRCUITPY/lib/box/hw.py).

## Sound path and refill timing

1. Python calls `Synthesizer.press()`. The binding enters `common_hal_synthio_synthesizer_press()`, which starts a
   `Note` and changes the synth's active-note span. This changes what the next render produces; it does not fill an
   I2S buffer at the press call. [`shared-bindings/synthio/Synthesizer.c:85-91`; `shared-module/synthio/Synthesizer.c:96-115`;
   `shared-module/synthio/Synthesizer.c:33-55`]

2. On the dry path, a mixer voice holds the synth as its sample. When the mixer needs more voice data, it calls
   `audiosample_get_buffer()` on that sample. An effect in between pulls from its own upstream source. The synth renders up to 256 frames into one of its own buffers, including
   active notes, filters, envelopes, and mixdown. [`shared-module/audiomixer/MixerVoice.c:66-83`;
   `shared-module/audiomixer/Mixer.c:205-230`; `shared-module/synthio/Synthesizer.c:33-55`;
   `shared-module/synthio/__init__.c:342-412`; `shared-module/synthio/__init__.h:9-11`]

3. The mixer owns two output buffers. Each has `buffer_size / 2` bytes, rounded down to a multiple of four.
   `audiomixer_mixer_get_buffer()` alternates them and mixes active voices when new data is due. For 16-bit mono at
   22,050 Hz, a 2,048-byte mixer buffer gives 1,024-byte blocks, about 23.2 ms each. A 4,096-byte buffer gives about
   46.4 ms per block. [`shared-module/audiomixer/Mixer.c:25-47`; `shared-module/audiomixer/Mixer.c:444-479`]

4. `I2SOut.play()` sets the PIO rate and passes the mixer, the PIO transmit FIFO address, and the PIO DMA request to
   `audio_dma_setup_playback()`. Audio DMA owns two conversion buffers and two channels that chain to each other. Setup
   fills the first two blocks before starting DMA. DMA then feeds the PIO transmit FIFO, and the I2S PIO program
   shifts the bits out. [`ports/raspberrypi/common-hal/audiobusio/I2SOut.c:348-396`; `ports/raspberrypi/audio_dma.c:125-151`;
   `ports/raspberrypi/audio_dma.c:193-206`; `ports/raspberrypi/audio_dma.c:243-305`; `ports/raspberrypi/audio_dma.c:315-325`;
   `ports/raspberrypi/audio_dma.c:345-352`; `ports/raspberrypi/common-hal/audiobusio/I2SOut.c:21-55`]

5. When a DMA channel completes, `DMA_IRQ_0` records that channel, disables it, and queues `dma_callback_fun()`. The
   IRQ does not call the mixer or synth. Later, `background_callback_run_all()` runs the queued function in the main
   execution context. That function asks the mixer for a block (which may ask synthio to render), converts the result
   into the DMA buffer, and arms the channel. [`ports/raspberrypi/audio_dma.c:509-535`; `ports/raspberrypi/audio_dma.c:553-577`;
   `ports/raspberrypi/audio_dma.c:125-176`; `supervisor/shared/background_callback.c:61-89`]

If both DMA channels finish before a refill is ready, the callback restarts a channel after filling it. Patch 0001
counts `dma_refill_recoveries` only when data is ready, both channels are idle, and the selected channel has a nonzero
reload count. Already queued FIFO data can bridge the gap, so a counted restart does not establish an audible drop.
If the FIFO empties, the PIO's `pull noblock` reuses the word saved in X. Repeating the previous frame holds the output
at its last value. The jump when fresh samples resume can sound like a click.
[`ports/raspberrypi/audio_dma.c:537-550`; `ports/raspberrypi/common-hal/audiobusio/I2SOut.c:28-47`;
`shared-bindings/audiobusio/I2SOut.c:262-267`]

## Where background work runs

`RUN_BACKGROUND_TASKS` calls `background_callback_run_all()`. The VM calls it at branch checks and at a bytecode
return. Some native routines call it themselves; the VM hooks do not interrupt an arbitrary C function.
[`py/circuitpy_mpconfig.h:465-470`; `py/vm.c:1175-1179`; `py/vm.c:1375-1380`;
`ports/raspberrypi/audio_dma.c:368-370`]

The callback queue detaches pending work, then runs each function outside its short interrupt-disabled section. It
prevents a nested run while that batch executes. An IRQ can add work, but it cannot make the current native call run
it. [`supervisor/shared/background_callback.c:29-46`; `supervisor/shared/background_callback.c:61-89`;
`ports/raspberrypi/audio_dma.c:553-577`]

`gc.collect()` enters the native collector. `gc.mem_alloc()` and `gc.mem_free()` each call `gc_info()`, which walks
every allocation-table block. Each walk took about 4.4 ms on the frozen build in [Phase 3a](research-phase3a.md#collecting-before-circuitpython-does).
These scans and the collector's mark and sweep loops have no built-in `RUN_BACKGROUND_TASKS` call on this target.
A collection may invoke finalisers, so that describes the collector's normal scan loops. The synth render and mixer
fill also contain long loops without a direct background-task call. [`py/modgc.c:33-42`; `py/modgc.c:63-82`;
`py/mpconfig.h:802-803`; `py/gc.c:721-821`; `py/gc.c:845-915`; `shared-module/synthio/__init__.c:342-412`;
`shared-module/audiomixer/Mixer.c:205-245`]

## Collection and allocation

CircuitPython enables GC, finalisers, selective collection, and automatic split heaps here. The allocation threshold
is off. `gc_alloc()` searches the area allocation tables for a run of free blocks. If that fails and automatic
collection is enabled for the request, it collects, retries, and may then add a heap area. A request on this path
can trigger a collection inside the allocating call. [`py/circuitpy_mpconfig.h:77-93`; `py/gc.c:925-959`;
`py/gc.c:961-1017`]

`gc.collect()` traces VM and Python-stack roots, CPU registers and the C stack, mounted storage, port roots, and queued
callback data. The mark phase follows reachable pointers through objects. The sweep runs eligible `__del__` methods and
scans used blocks to free unmarked objects. So a collection's length depends on the roots, the reachable objects, the
heap areas and blocks scanned, and finaliser work. [`main.c:1163-1174`; `main.c:1200-1201`; `py/gc.c:531-585`;
`py/gc.c:589-677`; `py/gc.c:685-697`; `py/gc.c:721-760`; `py/gc.c:763-821`]

Marking uses a fixed work list. If it fills, GC sets an overflow flag and scans the allocation tables again for marked
blocks whose children still need tracing. Patch 0002 sets the RP2350 work list to 1,024 entries. That makes the extra
scan less likely but does not bound a collection. [`py/gc.c:651-662`; `py/gc.c:700-719`;
`ports/raspberrypi/mpconfigport.h:18-21`]

After a collection, `gc_try_add_heap()` can request another area, aiming to grow by about the current total heap size,
at least large enough for the failed request and capped by the largest free system block. More areas add tables for later collections and
`gc_info()` scans to walk. `gc.mem_free()` reports `info.free + info.max_new_split`; `mem_alloc()` reports `info.used`.
[`py/gc.c:383-454`; `py/gc.c:845-915`; `py/modgc.c:63-82`; `main.c:1203-1205`]

## Ranked changes to investigate

| Rank | Change and likely payoff | Files and rough size | Main risk |
|---|---|---|---|
| 1 | Give audio a refill chance during GC's long mark and sweep loops. Targets missed blocks directly. High payoff (inferred). | `py/gc.c`, `main.c`, `supervisor/shared/background_callback.c`, `ports/raspberrypi/audio_dma.c`; large | The refill touches Python objects and may allocate. Running it mid-GC could corrupt object lifetime or GC state. [`py/gc.c:559-585`; `py/gc.c:685-697`; `ports/raspberrypi/audio_dma.c:125-148`] |
| 2 | Replace frequent `gc.mem_alloc()` checks with a cheap counter or a sampled check. Removes a 4.4 ms table walk from the loop. High payoff for step timing (inferred). | `py/gc.c`, `py/modgc.c`, engine `gcplan.py`; small to medium | A counter must account for frees, collections, and split-heap growth. [`py/modgc.c:63-82`; `py/gc.c:845-915`; `py/gc.c:383-454`] |
| 3 | Put the step clock in C and line note starts up with generated samples (Phase 3b). Targets step jitter; refill stalls still need their own fix. High payoff for timing (inferred). | New RP2350 or shared audio module, synthio integration, engine calls; large | Keeping Python hooks and mixer rendering in step. [`shared-module/synthio/Synthesizer.c:96-115`; `shared-module/synthio/__init__.c:342-412`; `ports/raspberrypi/audio_dma.c:509-550`] |
| 4 | Tune the mixer block size against the worst native call and render times. Bigger blocks give more refill time; smaller ones cut note latency. Medium payoff (inferred). | Mixer setup in the engine; small | More latency, or more frequent callback work. [`shared-module/audiomixer/Mixer.c:25-47`; `ports/raspberrypi/audio_dma.c:553-577`] |
| 5 | Move the refill into the DMA IRQ, only after removing allocation and object-lifetime hazards. Could skip VM yield latency. Possibly high payoff, high risk (inferred). | `ports/raspberrypi/audio_dma.c`, mixer and synthio modules; very large | The IRQ queues the work on purpose; mixer and synthio touch Python objects. [`ports/raspberrypi/audio_dma.c:553-577`; `shared-module/audiomixer/Mixer.c:473-479`; `shared-module/synthio/__init__.c:363-408`] |
| 6 | Measure GC overflow and finaliser cost before changing the work list again. Payoff depends on the result (inferred). | `py/gc.c`, `ports/raspberrypi/mpconfigport.h`; small | A bigger list costs RAM and does not shorten normal mark and sweep. [`py/gc.c:651-662`; `py/gc.c:700-719`; `py/gc.c:721-760`; `ports/raspberrypi/mpconfigport.h:18-21`] |

## File and line index

| Path | Relevant lines |
|---|---|
| `shared-bindings/synthio/Synthesizer.c` | 85-91: press binding |
| `shared-module/synthio/Synthesizer.c` | 33-55, 96-115: render entry and press |
| `shared-module/synthio/__init__.c` | 342-412: frame generation |
| `shared-module/audiomixer/Mixer.c` | 25-47, 205-245, 444-510: buffers, voice reads, mixing |
| `ports/raspberrypi/common-hal/audiobusio/I2SOut.c` | 21-55, 348-396: PIO program and playback setup |
| `ports/raspberrypi/audio_dma.c` | 125-176, 193-352, 509-579: block loading, DMA, callback and IRQ |
| `supervisor/shared/background_callback.c` | 29-89, 138-157: queue, running, and GC roots |
| `py/circuitpy_mpconfig.h`; `py/vm.c` | 77-93, 465-470; 1175-1179, 1375-1380: configuration and VM hooks |
| `main.c`; `py/modgc.c` | 1163-1205; 33-42, 63-82: collection entry and Python GC functions |
| `py/gc.c`; `ports/raspberrypi/mpconfigport.h` | 383-454, 531-821, 845-1017; 18-21: growth, mark, sweep, stats, work-list patch |
