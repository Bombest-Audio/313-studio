# Phase 3a: making the collection short

Part of the C engine research plan (`docs/research-c-engine.md`). Goal: get a garbage collection short enough that
small audio blocks stop dropping out, with no change to how notes are played. Done on the first box on 2026-11-21,
with the research firmware (CircuitPython 10.3.2 plus the patches in `firmware/cpfork/patches/`).
See the [CircuitPython source map](circuitpython-internals.md) for the refill and collector call paths.

## Why this matters

The box on `main` uses 46 ms audio blocks, because a collection can take 27 ms (issue #23, #28). Notes start on
block boundaries, so the beat is uneven. If a collection always stayed well under 23 ms, the box could use 23 ms
blocks again and the beat would be twice as tight.

## What was tried

### 1. A bigger work list for the collector (done)

The collector keeps a list of blocks it still has to trace (`MICROPY_ALLOC_GC_STACK_SIZE`). When the list overflows it
starts again and traces every marked block a second time. Stock firmware has room for 128 entries, so one 200-item
list in team code doubled every collection. `0002-bigger-gc-work-list.patch` raises it to 1024. It costs about 8 KB
of memory that never changes (two arrays of 1024 entries; about 7 KB more than stock).

Each row is the real engine playing the starter beat for 20 s with that list kept alive in team code:

| Team code keeps | Collection, 128 entries (stock) | Collection, 1024 entries | Recoveries at 2048 bytes, 1024 entries |
|---|---|---|---|
| Nothing extra (starter) | 13.3 to 13.9 ms | 13.7 to 13.8 ms | 0 |
| One 200-item list | 26.5 to 26.7 ms | 14.5 to 16.7 ms | 0 |
| One 1,000-item list | not measured | 17.4 to 19.7 ms | 0 |
| One 3,000-item list | not measured | 43.7 to 46.2 ms | 169 to 172 |

With the stock 128 entries, the 200-item list gave 17 recoveries in 20 s at 2048 bytes.

So the bigger list removes the doubling at the sizes measured. The 1,000-item list is the largest case that did not
overflow, and it counted no recoveries in 20 s at 2048 bytes. That is not proven safe: the repo rule
(`audiobudget.fits`) needs `gc_ms + 3 < 23`, and the worst collection measured (19.7 ms) passes by 0.3 ms. A 20 s run
holds only about 20 collections, and the plan's bar is the longest collection in five minutes. In the longer
run below, the 1,000-item case reached 20.3 ms, 0.3 ms above the 20 ms cutoff.

Overflow depends on how many objects wait to be traced, not on list length alone. The collector keeps one work list
for a whole subtree, and untraced siblings of earlier objects take slots too. So "1,000 items" is a rough guide: a
list of small ints never overflows, and about 25 pending globals could overflow a 1,000-item list. Time follows the
total number of live objects. At 4 to 6 ms per extra 1,000 items, 3,000 items would take 25 to 32 ms even with no
overflow, so no work-list size makes that row fit. The 3,000-item row fails either way.

For comparison, the same four cases at the original 1024-byte buffer (11.6 ms blocks, stock 128-entry list) gave 18, 22, 50 and 182
recoveries in 20 s. A 14 ms collection never fits an 11.6 ms block, whatever the work list.

### 2. Freezing the box's Python code into the firmware (done)

The collector traces everything that is alive, and the box's own code is most of it: about 165 KB was in use in one early measurement, before a
team writes anything. Frozen code lives in flash. Any live objects the code creates still occupy the heap and
can be traced during a collection.

The first try did nothing. `make` does not rebuild old objects when the compile flags change, so `main.c` was never built with
frozen-module support: `sys.path` had no `.frozen` entry and the box kept loading `/lib/box`. `FREEZE=1 firmware/cpfork/build.sh` now
builds in its own folder (`build-waveshare_rp2350_plus-frozen`), which forces a clean compile. On the flashed box `sys.path` is
`['', '/', '.frozen', '/lib']` and `box.__file__` is `box/__init__.py`.

The bench (`firmware/tools/bench_audio.py`, same starter beat, same engine files, 4096-byte buffer), before and after:

| | Not frozen | Frozen |
|---|---|---|
| One garbage collection | 14.6 ms | 9.5 ms |
| Free heap while the bench runs | 118,832 B | 222,112 B |
| Step dispatch late, 95th percentile | 10 ms | 6 and 8 ms (two runs) |
| Loop passes over 30 ms | 15 | 5 |
| Worst loop pass | 61 ms | 54 and 56 ms |

The frozen firmware uses 97.4% of its flash (1,017,212 of 1,044,480 bytes), so 27 KB is left for the next change. A box file edit now needs a new build.

The engine ran no collections of its own in the frozen runs: it only collects early when less than 48 KB is free, and it no longer gets there.
That made the old list-size script count nothing. The runs below force one timed collection every 400 ms instead, the same on both firmwares.

Worst collection, 20 s runs, 2048-byte buffer (23.2 ms blocks), same script on both builds:

| Team code keeps | Not frozen | Frozen |
|---|---|---|
| Nothing extra | 13.5 to 13.8 ms | 8.4 to 8.6 ms |
| One 200-item list | 14.2 to 14.6 ms | 9.2 to 9.3 ms |
| One 1,000-item list | 17.3 to 17.6 ms | 11.8 to 11.9 ms |
| One 3,000-item list | 43.7 to 44.3 ms, 197 recoveries | 35.8 to 38.6 ms, 50 recoveries |

The frozen runs had shorter collections for all four cases. The 3,000-item row still exceeds the budget.

At 1024 bytes (11.6 ms blocks) in 20 s, frozen counted 0 recoveries for the starter, 1 with a 200-item list and 17 with a 1,000-item list.

### The five-minute test, and what it found

The plan's bar is the longest collection in five minutes, not 20 seconds. Frozen firmware, 2048 bytes, a collection every 400 ms:

| Team code keeps | Collections | Shortest to longest | Recoveries | Firmware rule (`gc_ms + 3 < 23`) |
|---|---|---|---|---|
| Nothing extra | 727 | 8.4 to 11.0 ms | 0 | passes |
| One 200-item list | 724 | 9.1 to 11.4 ms | 0 | passes |
| One 1,000-item list | 719 | 11.8 to 24.1 ms | 0 | **fails** |

The 20 s run of the 1,000-item case had a worst collection of 12.2 ms. Five minutes found 24.1 ms.
The nominal block holds 23.2 ms of audio. The firmware rounds that down to 23 ms for the margin check.
No DMA recovery was counted during the longer run. A long stall can miss a refill depending on when it
lands, and the I2S queue can still have samples left. The recovery count and the margin check measure
different things. I did not find the cause of the outlier.

The starter and the 200-item list passed the margin check for five minutes on one box. The 1,000-item
list failed it.

The companion five-minute runs used the research build with the bigger work list and no frozen code. They
used the same 2048-byte buffer and requested a forced collection every 400 ms:

| Team code keeps | Collections | Shortest to longest | Recoveries | Firmware rule (`gc_ms + 3 < 23`) |
|---|---|---|---|---|
| Nothing extra | 1,431 | 13.4 to 15.8 ms | 0 | passes |
| One 200-item list | 1,433 | 14.2 to 15.1 ms | 0 | passes |
| One 1,000-item list | 1,550 | 17.3 to 20.3 ms | 0 | **fails** by 0.3 ms (20.3 + 3 = 23.3) |

The non-frozen totals include collections requested by the engine as well as the forced calls. The frozen
bench did not hit the engine's 48 KB free-heap threshold. These are totals for each run, so the builds had
different numbers of opportunities to see a rare slow collection.

The 1,000-item case missed the margin on both builds. Most frozen collections were shorter. The observed
maximum was 24.1 ms with frozen code and 20.3 ms without it. These runs leave the relative risk of a rare
slow collection open.

### Hunting the 24.1 ms collection

Same frozen firmware and a 1,000-item list, 2048 bytes, five minutes per run:

| Run | Collections | Worst | Over 16 ms |
|---|---|---|---|
| Engine and beat running, a collection every 400 ms | 691 | 26.6 ms (at 203 s) | 1 |
| Collection only, no engine ticks, every 400 ms | 698 | 14.1 ms | 0 |
| Engine and beat running, every 100 ms | 2,457 | 14.6 ms | 0 |
| Engine, screen refresh replaced by a no-op, every 100 ms | 2,628 | 14.6 ms | 0 |
| Engine ticking, beat stopped, every 100 ms | 2,641 | 13.8 ms | 0 |

The 26.6 ms collection started 5 ms after a screen send and 97 ms before the next step. Across the two
400 ms runs with the beat and the 1,000-item list, 2 of 1,410 collections exceeded 16 ms. The starter
and 200-item runs recorded none over 16 ms in 1,451 collections.

The collector-only run at 400 ms recorded none over 16 ms in 698 collections. The 100 ms engine-and-beat
run recorded none in 2,457 collections. The screen-disabled and beat-stopped runs also stayed below
16 ms, and both used 100 ms spacing. Stopping the beat leaves the audio output running and disables the
engine's own collection scheduling. These runs leave the effects of the screen and the audio path open.

One possibility is that more garbage builds up between the longer intervals. The experiment did not count
that garbage. The engine normally requests collections when free heap falls to 48 KB or below and there is
a gap before the next step. Phase 1 measured engine-scheduled collections in shorter starter-beat runs.
The five-minute tests here still mix scheduled and forced collections on the non-frozen build.

My first timing harness stored every reading in a growing list and read about 14 ms where an earlier
script had read 11.9 ms. That difference is consistent with the harness keeping more objects alive.
Use fixed-size storage for the next measurements.

### Engine-scheduled and heap-triggered runs

Each run played the starter beat for five minutes with a 2048-byte buffer. The harness stored results
in fixed-size counts. These runs used no fixed timer for collections, and the measurement method
differed by build.

- **Non-frozen build.** The engine requested collections in gaps between steps once free heap reached
  its 48 KB threshold. No interpreter-triggered collection was observed.
- **Frozen build.** The first interpreter-triggered collection was observed with about 145 KB free.
  The harness then requested timed collections at a threshold 6 KB above the observed level.
  The first automatic collection could only be observed as part of a loop pass. The subsequent
  measurements describe the harness collections. The threshold approximates when the interpreter
  might collect. It does not establish equivalent spacing, heap contents, or step timing.

| Build | Team code keeps | Collections | Worst | Recoveries | Rule (`gc_ms + 3 < 23`) |
|---|---|---|---|---|---|
| Not frozen | Nothing extra | 267 | 16.1 ms | 0 | passes |
| Not frozen | One 200-item list | 300 | 17.0 ms | 0 | passes |
| Not frozen | One 1,000-item list | 456 | 17.9 ms | 0 | passes |
| Frozen | Nothing extra | 296 | 11.4 ms | 0 | passes |
| Frozen | One 200-item list | 320 | 12.2 ms | 0 | passes |
| Frozen | One 1,000-item list | 539 | 14.8 ms | 0 | passes |

For the 1,000-item case, the observed maximum stayed under the margin in both runs. The non-frozen
engine-scheduled run reached 17.9 ms. The frozen harness run reached 14.8 ms. The corresponding
400 ms runs reached 20.3 ms without frozen code and 24.1 ms and 26.6 ms with it. No collection over
16 ms was observed in the 539-collection frozen harness run. These samples leave rare slow
collections and the timing of automatic collections on the frozen build open.

### Why the frozen build collects with 145 KB free

`py/circuitpy_mpconfig.h` in CircuitPython 10.3.2 turns on `MICROPY_GC_SPLIT_HEAP_AUTO`. The collector starts with a
small heap (`CIRCUITPY_HEAP_START_SIZE`, 8 KB) and adds pieces from the rest of RAM as it needs them. In `gc_alloc`
(`py/gc.c`), when the pieces it has are full, it collects first, and only adds a new piece if that collection did not
free enough. `gc.mem_free()` (`py/modgc.c`) returns the free space in those pieces plus the largest block of RAM not
handed to the collector yet (`info.free + info.max_new_split`). So it can say 145 KB free while the pieces are full.

The box shows it. Each row logs `gc.mem_alloc()` and `gc.mem_free()` around every collection in 20 s of the starter
beat. The frozen row ran the engine from `main`. The not-frozen row ran the engine from this change, whose 48 KB rule is
the same as `main`'s and did all the work there:

| Build | Collections | Started by | In use before | `mem_free()` before |
|---|---|---|---|---|
| Frozen | 15 | CircuitPython, all 15 | 240 to 245 KB | 144 to 149 KB |
| Not frozen | 11 | the engine, all 11 | 336 to 341 KB | 46 to 51 KB |

Loading the box's code from `/lib` grows the collector's pieces until little RAM is left outside them, so on the
not-frozen build `mem_free()` does fall to 48 KB and the old rule works. Frozen code lives in flash, the pieces stay
smaller, and they fill up first.

### Collecting before CircuitPython does

The engine now reads `gc.mem_alloc()` (`lib/box/gcplan.py`). A drop of 16 KB or more that the engine did not cause is
CircuitPython collecting by itself, and the reading just before it is the ceiling. After that the engine collects in
a gap once three quarters of the room between the last floor and the ceiling is used. The 48 KB rule covers periods without a usable ceiling.

Two things the box taught on the way:

- Each `gc.mem_alloc()` or `gc.mem_free()` call takes about 4.4 ms, because each one walks the whole heap table. The
  first version read both every 50 ms and judged the gap with a clock read from before them, so some collections
  started 7 to 9 ms before a step instead of the 19 it allows. The engine now reads the clock after, and reads only
  `mem_alloc()` once it knows the ceiling. That costs about the same per poll as the one `mem_free()` read on the
  prior engine. Each engine collection also reads the new allocation floor. The gap check reserves time for that
  read using the cost of the last `mem_alloc()` call.
- Looking every 100 ms instead of 50 was too slow: with a 1,000-item list CircuitPython got to its ceiling first 69
  times in five minutes, against 2 at 50 ms.

Five minutes each, starter beat, 2048-byte buffer, before the gap check reserved time for reading the new floor:

| Build | Team code keeps | Engine collections | CircuitPython collections | Worst collection | Closest to a step | Recoveries |
|---|---|---|---|---|---|---|
| Frozen | Nothing extra | 399 | 1 (at 0.8 s) | 9.0 ms | 20 ms | 0 |
| Frozen | One 200-item list | 430 | 1 (at 0.6 s) | 9.6 ms | 18 ms | 0 |
| Frozen | One 1,000-item list | 598 | 2 (at 0.1 and 0.7 s) | 12.2 ms | 38 ms | 0 |
| Not frozen | Nothing extra | 240 | 0 | 14.1 ms | 20 ms | 0 |
| Not frozen | One 200-item list | 255 | 0 | 16.8 ms | 21 ms | 0 |
| Not frozen | One 1,000-item list | 391 | 0 | 20.0 ms | 24 ms | 0 |

On the frozen build CircuitPython now collects by itself only in the first second, before the engine has seen where
it does. On the not-frozen build the 48 KB rule does the work and the plan never needs a ceiling. The not-frozen
1,000-item worst, 20.0 ms, misses the 23 ms rule (`gc_ms + 3 < 23`) by a fraction; the earlier run of that case
reached 17.9 ms. That is how long a collection takes, not when it lands, and it is why the frozen build matters.
"Closest to a step" is measured inside the timed collection, a moment after the engine judged the gap, so 18 ms
here is the engine's 19 ms less the time to get there.

### Reading the heap less

Timing each part of the loop with `supervisor.ticks_ms` (an earlier stopwatch, `time.monotonic_ns()`, makes garbage
and timed its own collections) showed where the loop's time goes in real use: screen sends about 27%, checking the
heap 15% on the frozen build and 32% on the not-frozen one, the collections themselves only about 3%. Each
`gc.mem_alloc()` or `gc.mem_free()` reading walks the whole heap table, and the engine read every 50 ms, plus once more
after each collection.

`gcplan.py` now learns how fast memory fills and reads again after three quarters of the predicted time to the next
collection. It skips the read after its own collection (the next reading, corrected for the garbage made since, sets
the floor), and it does not read while a due collection waits for a gap. Stopping clears the pending decision and
the comparison sample, so a restart checks the heap again. It still learns from `gc.mem_alloc()`: a
try with `gc.mem_free()` alone failed on the box, because free memory also rose 8 to 22 KB with nothing collected when
CircuitPython added a heap piece, and the plan took that for a collection and collected every 120 ms.

Real use (team code, live link, beat, a pad hit every 0.2 to 0.4 s, a knob turn every 2 s), heap checks as a share of
the loop. These runs predate the review fixes for playback restarts and flat fill rates.

| Build | Block | Team code keeps | Before | After | Heap reads a second | Automatic collections | Recoveries |
|---|---|---|---|---|---|---|---|
| Frozen | 23 ms | Nothing extra | 17.8 s of 120 s | 11.0 s | 20 → 7.7 | 0 | 0 |
| Frozen | 23 ms | One 1,000-item list | not measured | 17.8 s of 120 s (7.8 s of it collecting) | 10.5 | 1 | 0 |
| Not frozen | 46 ms | Nothing extra | 28.8 s of 90 s | 17.8 s | 18.2 → 9.6 | 0 | 3 → 3 |

On the not-frozen build each check costs more (both readings, and a bigger heap), and the plan never gets a ceiling
there, so it still reads both. Reading only `gc.mem_free()` until a ceiling exists, and `gc.mem_alloc()` only to confirm a
rise, would cut that further.

## What this means

| Firmware | Smallest block that passed the rule | Why |
|---|---|---|
| Stock (event boxes) | 46 ms | A long list in team code makes a collection take 27 ms |
| Research, bigger work list | 23 ms with up to a 1,000-item list using engine-scheduled collections (5 minutes each, one box) | The 1,000-item case reached 17.9 ms with engine scheduling and 20.3 ms at 400 ms spacing |
| Research, frozen modules too | 23 ms with up to a 1,000-item list using the harness's heap threshold (5 minutes each, one box) | The 1,000-item case reached 14.8 ms with the harness. The runs at 400 ms spacing reached 24.1 and 26.6 ms |

The target in the plan was a collection under 10 ms with a 200-item and a 1,000-item list. Frozen code gets close with the starter (8.4 to 8.6 ms
in 20 s, up to 11.0 ms in five minutes) and with a 200-item list (up to 11.4 ms), and misses it with a 1,000-item list (up to 26.6 ms in the follow-up).

## Something to fix on the way

In one test the 1,000-item list was made before the engine started, and the sound card could not get memory for its
own buffers: `out.play()` raised "Unable to allocate buffers for signed conversion" and the engine did not start. On
a real boot the audio is set up before team code runs, so this did not happen there. But `_setup_audio` in `hw.py`
did not catch that error, and the rule for the box is that it still runs when a part is missing. Fixed in this
change: `_setup_audio` now logs the error and runs without sound, and `test_audio_buffer.py` covers it.

## Next

- Try 23 ms blocks on the frozen research build in real use: collections now land between steps and the worst was
  12.2 ms with a 1,000-item list.
- Repeat the outlier test at 200, 400 and 800 ms with the same beat and screen settings. Set the run length
  before each trial and report both elapsed time and number of collections.
- Repeat the screen-disabled test at 400 ms for a direct comparison.
- Revisit 23 ms blocks for the research box after measuring automatic collections on the frozen build
  and repeating the 1,000-item tests. Done in real use: no dropouts, and 23 ms sounded tighter in 3 of 3 blind
  rounds, so event boxes now run the frozen research build with 23 ms blocks ([flashing](flashing.md)).
- Phase 3b (a step clock in C) is still the way to exact timing whatever the block size.
