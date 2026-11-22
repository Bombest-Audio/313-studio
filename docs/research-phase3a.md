# Phase 3a: making the collection short

Part of the C engine research plan (`docs/research-c-engine.md`). Goal: get a garbage collection short enough that
small audio blocks stop dropping out, with no change to how notes are played. Done on the first box on 2026-11-21,
with the research firmware (CircuitPython 10.3.2 plus the patches in `firmware/cpfork/patches/`).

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
holds only about 20 collections, and the plan's bar is the longest collection in five minutes. The five-minute
runs are below: the 1,000-item list fails the rule by 0.3 ms there (20.3 ms).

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

The same five minutes on the research build without frozen code (bigger work list only), 2048 bytes, a collection
forced every 400 ms:

| Team code keeps | Collections | Shortest to longest | Recoveries | Firmware rule (`gc_ms + 3 < 23`) |
|---|---|---|---|---|
| Nothing extra | 1,431 | 13.4 to 15.8 ms | 0 | passes |
| One 200-item list | 1,433 | 14.2 to 15.1 ms | 0 | passes |
| One 1,000-item list | 1,550 | 17.3 to 20.3 ms | 0 | **fails** by 0.3 ms (20.3 + 3 = 23.3) |

The counts are about twice the frozen ones because this build also runs the engine's own collections, which did not
run in the frozen bench (it keeps more than 48 KB free).

So the 1,000-item list fails the rule on both builds. Frozen code lowers the usual collection by about 5 ms, but in
these runs only the frozen build showed a collection far past the rest (24.1 ms, against a usual 12 ms). The not-frozen
build's worst was 20.3 ms. At 1,000 items the not-frozen build is the one closer to passing.

### Hunting the 24.1 ms collection

Same frozen firmware and a 1,000-item list, 2048 bytes, five minutes per run:

| Run | Collections | Worst | Over 16 ms |
|---|---|---|---|
| Engine and beat running, a collection every 400 ms | 691 | 26.6 ms (at 203 s) | 1 |
| Collection only, no engine ticks, every 400 ms | 698 | 14.1 ms | 0 |
| Engine and beat running, every 100 ms | 2,457 | 14.6 ms | 0 |
| Engine, screen refresh replaced by a no-op, every 100 ms | 2,628 | 14.6 ms | 0 |
| Engine, beat stopped (no audio), every 100 ms | 2,641 | 13.8 ms | 0 |

What this says:

- The slow collection happened again (26.6 ms, 5 ms after a screen send, 97 ms before the next step). That is two in about
  1,400 collections of the 1,000-item case at 400 ms spacing with the engine and beat running (719 and 691). The
  starter and the 200-item list, 1,451 collections at the same spacing, had none.
- With the engine and beat out of the picture, 698 collections stayed under 14.1 ms. The collector alone does not do it.
- At 100 ms spacing, 7,726 collections in three modes found nothing over 14.6 ms. At the 400 ms rate it would have been
  about eleven (about three or four in the engine-and-beat run alone). So the cause is not a fixed rate per collection. A collection every 400 ms lets about four times more
  garbage pile up before it runs than one every 100 ms. That is my best guess, and it is a guess: this run did not vary
  the spacing on its own.
- The screen is not the cause by this evidence (the no-op screen run had none), but the no-op runs were at the faster
  spacing, so they cannot clear it either.

The real engine does not collect every 400 ms. It collects when the heap is nearly full, so the spacing in real use is
set by how fast the engine makes garbage, and the pile-up before each collection is bigger than in any of these runs. The
forced tests may be the wrong shape. I have not timed a collection in the engine's own rhythm.

One harness lesson: my first script kept every timing in a growing list. A list that keeps growing is a long list in
team code, so it added about 2 ms to every collection (14 ms where the earlier script read 11.9). Time collections
with fixed-size storage.

## What this means

| Firmware | Smallest block that passed the rule | Why |
|---|---|---|
| Stock (event boxes) | 46 ms | A long list in team code makes a collection take 27 ms |
| Research, bigger work list | 23 ms for the starter and a 200-item list (5 minutes each). The 1,000-item list fails by 0.3 ms | Worst collections 15.8, 15.1 and 20.3 ms |
| Research, frozen modules too | 23 ms for the starter and a 200-item list (5 minutes each). The 1,000-item list fails, by more | Worst collections 11.0, 11.4 and 24.1 ms. The 24.1 ms one is unexplained |

The target in the plan was a collection under 10 ms with a 200-item and a 1,000-item list. Frozen code gets close with the starter (8.4 to 8.6 ms
in 20 s, up to 11.0 ms in five minutes) and with a 200-item list (up to 11.4 ms), not with a 1,000-item list (up to 24.1 ms in five minutes).

## Something to fix on the way

In one test the 1,000-item list was made before the engine started, and the sound card could not get memory for its
own buffers: `out.play()` raised "Unable to allocate buffers for signed conversion" and the engine did not start. On
a real boot the audio is set up before team code runs, so this did not happen there. But `_setup_audio` in `hw.py`
did not catch that error, and the rule for the box is that it still runs when a part is missing. Fixed in this
change: `_setup_audio` now logs the error and runs without sound, and `test_audio_buffer.py` covers it.

## Next

- Time collections in the engine's own rhythm, not on a timer: let the engine collect when the heap is nearly full and
  record each one. That is the case that matters, and no run has measured it.
- To explain the slow collection, vary the spacing alone (200, 400 and 800 ms) at 1,000 items, long enough to catch at
  least three. At about one in 700, that is roughly an hour per setting.
- Decide whether the box moves to 23 ms blocks. Both builds pass for the starter and a 200-item list. Neither passes a
  1,000-item list. Frozen code adds margin for small lists, but it uses 97% of the firmware's flash and a box file edit
  needs a reflash, so it is not for event boxes.
- Phase 3b (a step clock in C) is still the way to exact timing whatever the block size.
