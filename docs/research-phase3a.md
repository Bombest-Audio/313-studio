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
holds only about 20 collections, and the plan's bar is the longest collection in five minutes. A five-minute run is
still to do.

Overflow depends on how many objects wait to be traced, not on list length alone. The collector keeps one work list
for a whole subtree, and untraced siblings of earlier objects take slots too. So "1,000 items" is a rough guide: a
list of small ints never overflows, and about 25 pending globals could overflow a 1,000-item list. Time follows the
total number of live objects. At 4 to 6 ms per extra 1,000 items, 3,000 items would take 25 to 32 ms even with no
overflow, so no work-list size makes that row fit. The 3,000-item row fails either way.

For comparison, the same four cases at the original 1024-byte buffer (11.6 ms blocks, stock 128-entry list) gave 18, 22, 50 and 182
recoveries in 20 s. A 14 ms collection never fits an 11.6 ms block, whatever the work list.

### 2. Freezing the box's Python code into the firmware (done)

The collector traces everything that is alive, and the box's own code is most of it: about 165 KB was in use in one early measurement, before a
team writes anything. Code that is frozen into the firmware lives in flash and is not traced.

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

Frozen takes about 5 ms off every row. The 3,000-item row still fails.

At 1024 bytes (11.6 ms blocks) in 20 s, frozen counted 0 recoveries for the starter, 1 with a 200-item list and 17 with a 1,000-item list.

### The five-minute test, and what it found

The plan's bar is the longest collection in five minutes, not 20 seconds. Frozen firmware, 2048 bytes, a collection every 400 ms:

| Team code keeps | Collections | Shortest to longest | Recoveries | Rule (`gc_ms + 3 < 23.2`) |
|---|---|---|---|---|
| Nothing extra | 727 | 8.4 to 11.0 ms | 0 | passes |
| One 200-item list | 724 | 9.1 to 11.4 ms | 0 | passes |
| One 1,000-item list | 719 | 11.8 to 24.1 ms | 0 | **fails** |

The 20 s run of the 1,000-item case had a worst collection of 12.2 ms. Five minutes found 24.1 ms, twice as long and past the block. No
recovery was counted, because a stall only starves the output when it covers the end of two blocks in a row, and the I2S queue holds a few
frames after that. But the repo rule is about margin, not luck, and this case has none. I did not find what made the outlier. It was in a
collection with the engine running; a screen send cannot land inside a collection, so something else took the processor.

So "23 ms blocks are safe" is **not** true for team code that keeps a 1,000-item list, even with frozen code. It holds for the starter and for a 200-item list
in these runs, which are 5 minutes each on a single box. The not-frozen rows in the first table were only run for 20 s, so they are still unproven.

## What this means

| Firmware | Smallest block that passed the rule | Why |
|---|---|---|
| Stock (event boxes) | 46 ms | A long list in team code makes a collection take 27 ms |
| Research, bigger work list | 23 ms looks possible with about 1,000 extra objects (not proven) | Worst collection in 20 s runs was 19.7 ms, 0.3 ms inside the rule. Not run for five minutes |
| Research, frozen modules too | 23 ms for the starter and a 200-item list (5 minutes each). Not for a 1,000-item list | Worst collections 11.0, 11.4 and 24.1 ms |

The target in the plan was a collection under 10 ms with a 200-item and a 1,000-item list. Frozen code gets close with the starter (8.4 to 8.6 ms
in 20 s, up to 11.0 ms in five minutes) and with a 200-item list (up to 11.4 ms), not with a 1,000-item list (up to 24.1 ms in five minutes).

## Something to fix on the way

In one test the 1,000-item list was made before the engine started, and the sound card could not get memory for its
own buffers: `out.play()` raised "Unable to allocate buffers for signed conversion" and the engine did not start. On
a real boot the audio is set up before team code runs, so this did not happen there. But `_setup_audio` in `hw.py`
did not catch that error, and the rule for the box is that it still runs when a part is missing. Fixed in this
change: `_setup_audio` now logs the error and runs without sound, and `test_audio_buffer.py` covers it.

## Next

- Find what produced the 24.1 ms collection with a 1,000-item list. Run it with the screen off, then with USB idle.
- Run the same five minutes on the not-frozen research build, so its row is not a guess.
- Decide whether the box moves to 23 ms blocks. Frozen code makes it possible for the starter and small lists, but
  it uses 97% of the firmware's flash and a box file edit needs a reflash, so it is not for event boxes.
- Phase 3b (a step clock in C) is still the way to exact timing whatever the block size.
