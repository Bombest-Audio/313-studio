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

### In the engine's own rhythm

The tests above force a collection every 400 ms. The engine does not work that way, so these runs force nothing: the
engine plays the starter beat and every collection that happens is timed. Five minutes each, 2048 bytes, the harness
keeps its results in fixed-size counts.

What happens on its own differs by build:

- **Not frozen:** the engine's own scheduled collection does the work. It collects in a gap between steps when free
  memory falls to 48 KB, every 650 to 1,100 ms. CircuitPython never had to collect by itself.
- **Frozen:** the engine's scheduled collection never runs. CircuitPython collects by itself first, with about 145 KB
  still free, wherever an allocation trips it. Python cannot time that from the inside, so the harness collects
  itself, timed, when free memory falls 6 KB above the level where the first automatic collection happened. That keeps
  the same garbage per collection and the same rhythm. One automatic collection per run (the first, used to learn the
  level) was timed only by the tick around it.

| Build | Team code keeps | Collections | Worst | Recoveries | Rule (`gc_ms + 3 < 23`) |
|---|---|---|---|---|---|
| Not frozen | Nothing extra | 267 | 16.1 ms | 0 | passes |
| Not frozen | One 200-item list | 300 | 17.0 ms | 0 | passes |
| Not frozen | One 1,000-item list | 456 | 17.9 ms | 0 | passes |
| Frozen | Nothing extra | 296 | 11.4 ms | 0 | passes |
| Frozen | One 200-item list | 320 | 12.2 ms | 0 | passes |
| Frozen | One 1,000-item list | 539 | 14.8 ms | 0 | passes |

In the engine's own rhythm, both builds pass the rule with a 1,000-item list for five minutes. The worst collections
are 2.4 ms (not frozen) and 9.3 ms (frozen) shorter than in the forced 400 ms runs. No collection over 16 ms appeared
on the frozen build in 539 collections. At the rate seen in the forced runs (2 in 1,410) that would be about one, so
this does not rule the slow collection out; it was not seen.

Two things follow:

- The forced tests were harsher than real use, and the earlier "fails" for 1,000 items came from them.
- On the frozen build, collections happen wherever CircuitPython decides, not in the engine's gaps between steps.
  That does not change how long a collection takes, but it can make a step late. Why CircuitPython collects with
  145 KB free is not known yet.

## What this means

| Firmware | Smallest block that passed the rule | Why |
|---|---|---|
| Stock (event boxes) | 46 ms | A long list in team code makes a collection take 27 ms |
| Research, bigger work list | 23 ms with up to a 1,000-item list in the engine's own rhythm (5 minutes each, one box). Forced every 400 ms, the 1,000-item list fails by 0.3 ms | Worst 17.9 ms in its own rhythm, 20.3 ms forced |
| Research, frozen modules too | 23 ms with up to a 1,000-item list in the engine's own rhythm (5 minutes each, one box). Forced every 400 ms, the 1,000-item list fails | Worst 14.8 ms in its own rhythm. Forced runs reached 24.1 and 26.6 ms once each |

The target in the plan was a collection under 10 ms with a 200-item and a 1,000-item list. Frozen code gets close with the starter (8.4 to 8.6 ms
in 20 s, up to 11.0 ms in five minutes) and with a 200-item list (up to 11.4 ms), and misses it with a 1,000-item list (up to 26.6 ms in the follow-up).

## Something to fix on the way

In one test the 1,000-item list was made before the engine started, and the sound card could not get memory for its
own buffers: `out.play()` raised "Unable to allocate buffers for signed conversion" and the engine did not start. On
a real boot the audio is set up before team code runs, so this did not happen there. But `_setup_audio` in `hw.py`
did not catch that error, and the rule for the box is that it still runs when a part is missing. Fixed in this
change: `_setup_audio` now logs the error and runs without sound, and `test_audio_buffer.py` covers it.

## Next

- Find out why CircuitPython collects with about 145 KB free on the frozen build, and whether the engine should
  schedule its collection by garbage made since the last one instead of a fixed 48 KB of free memory, so it lands in a
  gap on both builds.
- Repeat the outlier test at 200, 400 and 800 ms with the same beat and screen settings. Set the run length
  before each trial and report both elapsed time and number of collections.
- Repeat the screen-disabled test at 400 ms for a direct comparison.
- Decide whether the research box moves to 23 ms blocks. In the engine's own rhythm both builds pass with up to a
  1,000-item list. Frozen code adds margin, but it uses 97% of the firmware's flash and a box file edit needs a reflash,
  so it is not for event boxes.
- Phase 3b (a step clock in C) is still the way to exact timing whatever the block size.
