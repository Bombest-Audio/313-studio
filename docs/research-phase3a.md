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
of memory that never changes.

Each row is the real engine playing the starter beat for 20 s with that list kept alive in team code:

| Team code keeps | Collection, 128 entries (stock) | Collection, 1024 entries | Recoveries at 2048 bytes, 1024 entries |
|---|---|---|---|
| Nothing extra (starter) | 13.3 to 13.9 ms | 13.7 to 13.8 ms | 0 |
| One 200-item list | 26.5 to 26.7 ms | 14.5 to 16.7 ms | 0 |
| One 1,000-item list | not measured | 17.4 to 19.7 ms | 0 |
| One 3,000-item list | not measured | 43.7 to 46.2 ms | 169 to 172 |

With the stock 128 entries, the 200-item list gave 17 recoveries in 20 s at 2048 bytes.

So the bigger list removes the doubling for lists up to about a thousand items, and a 2048-byte mixer buffer (23 ms
blocks) then counts no recoveries. A 3,000-item list overflows even 1024 entries. Each item a team keeps also adds a
little: the 1,000-item list costs about 4 ms more than the starter.

For comparison, the same four cases at the original 1024-byte buffer (11.6 ms blocks) gave 18, 22, 50 and 182
recoveries in 20 s. A 14 ms collection never fits an 11.6 ms block, whatever the work list.

### 2. Freezing the box's Python code into the firmware (not done yet)

The collector traces everything that is alive, and the box's own code is most of it: about 165 KB is in use before a
team writes anything. Code that is frozen into the firmware lives in flash and is not traced, so a collection should
get shorter.

A first try built the firmware with the box's modules frozen in, but the box still loaded its code from `/lib`: the
build was not a clean one, so freezing was not switched on, and `sys.path` had no frozen entry. Nothing was measured.
To do it properly: a clean build, check that `sys.path` lists the frozen modules, check that `box.__file__` is the
frozen copy, then time a collection.

## What this means

| Firmware | Smallest safe audio block | Why |
|---|---|---|
| Stock (event boxes) | 46 ms | A long list in team code makes a collection take 27 ms |
| Research, bigger work list | 23 ms for lists up to about 1,000 items | A collection stays under 20 ms |
| Research, frozen modules too | not known yet | To measure |

The target in the plan was a collection under 10 ms with a 200-item and a 1,000-item list. That is not reached: the
best so far is 14.5 and 17.4 ms. It is short enough for 23 ms blocks, not for 11.6 ms ones.

## Something to fix on the way

In one test the 1,000-item list was made before the engine started, and the sound card could not get memory for its
own buffers: `out.play()` raised "Unable to allocate buffers for signed conversion" and the engine did not start. On
a real boot the audio is set up before team code runs, so this did not happen there. But `_setup_audio` in `hw.py`
does not catch that error, and the rule for the box is that it still runs when a part is missing. Worth a small fix
and a test.

## Next

- Do the frozen-modules build properly and time a collection.
- If a collection then stays under 10 ms: try 11.6 ms blocks again and count.
- Phase 3b (a step clock in C) is still the way to exact timing whatever the block size.
