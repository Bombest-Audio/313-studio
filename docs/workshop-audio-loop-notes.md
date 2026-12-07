# Lessons learned: the audio loop and buffers (running notes)

Raw material for a one-hour advanced workshop for interested students. Kept as the research goes. Each item says
what we believed, what the box showed, and how we found out. Numbers are from the first box unless marked.

## How the sound gets out

- A note does not make sound when Python asks for it. `synth.press()` only adds it to a list. The sound is made
  later, a block at a time, by a background job (docs/research-phase2.md).
- Two blocks take turns: the chip plays one while the other is refilled. So the time to refill is one block, not
  the whole buffer. `buffer_size` 2048 bytes is two blocks of 23.2 ms each (16-bit mono, 22,050 Hz).
- When the refill is late, the output repeats its last sample. A flat spot then a jump back is the click.
- The refill can only run when Python lets background jobs run (loop branches, function returns). One long native
  call, like a garbage collection, holds it off.
- Notes start on block boundaries. Big blocks stop the clicks and make the beat loose (46 ms grid with 4096 bytes).
  That is the trade-off students can feel and hear.

## Garbage collection is the long call

- A collection stopped the refill, not the screen. The screen send took longer (up to 63 ms) but services
  background jobs while it waits. The collection (13 to 14 ms) does not. Measured by timing each engine part and
  reading the dropout counter right after it.
- How long a collection takes depends on what is kept, not on how much garbage there is. How often depends on
  how much garbage is made.
- The collector's to-do list has 128 entries on stock firmware. One list of 200 items overflows it and the
  collector goes over everything twice: 14 ms becomes 27 ms. A 1024-entry list removes that (patch 0002).
- Overflow depends on how many objects are waiting to be traced, not list length alone.
- Freezing the box's own code into flash takes it out of what the collector checks: 14.6 ms to 9.5 ms, and about
  100 KB more free memory.

## How we measured, and the traps

- Count, do not listen. A counter in the firmware for late refills (patch 0001) turned "I think it clicked" into a
  number that can be compared.
- A build that compiled is not a build that works. The first frozen build changed nothing: `make` does not rebuild
  old objects when compile flags change. Check the effect on the box (`sys.path` has `.frozen`, `box.__file__`).
- Same test, same files, both builds. The before and after numbers only mean something with the same engine files
  on the box and the same script.
- 20 seconds is not proof. A 1,000-item list looked safe at 12.2 ms worst in 20 s (about 50 collections). Five
  minutes (about 720) found 24.1 ms. The plan's bar was five minutes for a reason.
- No dropout counted is not the same as safe. The 24.1 ms collection was past the 23 ms block and the counter
  stayed at 0, because a stall only starves the output if it covers two block ends in a row. The rule
  (`gc_ms + 3 < block`) is about margin, not luck.
- The test can change what it measures. A script that kept every timing in a growing list made every collection
  about 2 ms longer, because that list is a long list. Use fixed-size storage (counts in bins).
- A forced test may be the wrong shape. Forcing a collection every 400 ms is not what the engine does. In the
  engine's own rhythm, CircuitPython collects by itself with about 145 KB still free, about every 620 ms, wherever an
  allocation trips it, so the engine's "collect in a gap between steps" code never ran on the frozen build.
- A fast cadence hid the outlier: 0 slow collections in 7,726 at 100 ms spacing, 2 in about 1,400 at 400 ms.

- Measure the real thing. In the engine's own rhythm (no forced collections), a 1,000-item list passed the 23 ms rule
  on both builds (worst 17.9 ms not frozen, 14.8 ms frozen). The forced every-400 ms test had said it failed. A test
  that is harsher than real use can make you reject a design that works; a gentler one can make you ship one that
  does not. Know which one you ran.
- Two builds, two rhythms. Without frozen code the engine collects in a gap between steps. With frozen code
  CircuitPython collects first, with 145 KB free, wherever an allocation trips it. Same job, different timing.
- When you cannot time something from inside, get ahead of it: collect yourself, timed, just before the system would.

- Read what the number means. `gc.mem_free()` on CircuitPython 10 adds RAM the collector has not been given yet, so
  it said 145 KB free right before a collection. The engine's "collect below 48 KB" rule never fired. Found by reading
  `py/modgc.c` and `py/gc.c` (split heap), not by measuring more. Watch `gc.mem_alloc()` drop instead.
- When the system will not tell you its limit, learn it: see where it collected by itself once, then get ahead of it
  next time (`gcplan.py`).

- Looking costs something. Each `gc.mem_alloc()` or `gc.mem_free()` walks the whole heap table: 4.4 ms on the box,
  long enough to matter. Reading two of them and then deciding with an old clock made collections start 7 ms before
  a step. Read the clock after you look, and look only at what you need.
- How often you check is a design choice with numbers. Checking every 100 ms instead of 50 let CircuitPython win 69
  times in five minutes instead of 2.
- After the fix: on the frozen build CircuitPython collected by itself only in the first second; the engine started
  every other collection, in a gap, worst 12.2 ms with a 1,000-item list, zero recoveries.

- Real use, not a lab beat: 23 ms blocks with pads, knobs, team code and the app watching ran five minutes with zero
  recoveries on the frozen build. Pads make garbage: 4 collections a second instead of 1.3.
- Two kinds of late. Block size sets the grid a note can start on (23 or 46 ms). Step lateness is Python being late
  (worst 45 ms here) and does not care about block size. Students can hear the first and graph the second.

- Blind beats biased. A/B with the order hidden (X Y X Y, X random) and only then reveal. Result: 23 ms picked
  three of three (one in eight by luck). Round 3 changed the layout to X Y Y X so a habit of picking later trials could
  not score. Students can run the same test on each other.

- A model is only as good as its last measurement. The screen planner said a big-text change costs 22 ms; the box
  took 37. The engine trusted the model and started 40 ms sends 15 ms before a step: steps up to 45 ms late. Fix:
  plan by the real cost, and let the screen learn how slow its sends really are. Max late fell from 45 to 26 ms.
- Find the slow part by timing each part, then look at what came right before each late step. Guessing said "GC";
  the evidence said "screen".

- The stopwatch can be the bug, again. `time.monotonic_ns()` returns a big integer, which costs memory every call. An
  empty timing loop made its own garbage and timed its own collections (3 to 10 ms, growing with the heap). With
  `supervisor.ticks_ms()` and collection switched off, the truth: one audio refill costs 1 to 2 ms in silence (most of
  it the effect-send echo, which runs even when nothing plays) and 3 to 4 ms with notes. Not the 10 to 15 ms suspected.

- With a stopwatch that makes no garbage (`supervisor.ticks_ms`), the loop's time over two minutes of real use:
  screen sends 27%, checking the heap 15% (each `gc.mem_alloc()` walks the whole heap table, about 4.4 ms, 20 times a
  second), knobs 10%, collections themselves only 3%. Looking at the heap costs five times more than cleaning it.

- Pick the signal that cannot lie. Free memory looked like the cheaper thing to watch, but it also rises when the
  heap grows a piece, and the plan mistook that for a collection (collecting every 120 ms). Memory in use only drops
  when something is collected. Same idea, different number, very different behaviour.
- Look less, not less carefully: learn the fill rate and read again at three quarters of the predicted time. Heap
  checks fell from 32% to 20% of the loop on the event-box build, from 15% to 9% on the frozen one.

## Many notes at once cost time, not sound (2026-11-25)

- **Believed:** 16 filtered synth notes might be too much for 23 ms blocks.
- **What the box showed:** five minutes of chords over the beat (5,048 pad hits, 15 notes sounding): 0 refill
  recoveries. 95 of 100 steps were at most 12 to 16 ms late. The worst was 82 ms, in a run that also pressed 15 pads
  in one loop pass.
- **Why, not yet proven:** making a note is Python work. Fifteen in one pass make the next step late, but the refill
  job runs apart from the loop, so the sound never broke.
- **How it was found:** the real engine on the box, with presses put in by a script and no one touching it. Switching
  the effects every 350 ms for two minutes also gave 0 recoveries (steps at most 20 ms late).

## Open questions (good for students to argue about)

- What made the one-in-700 slow collection?
- Is 23 ms safe in real use? One box, five minutes per case, says yes up to a 1,000-item list. Is that enough?
- Why does CircuitPython collect with 145 KB still free on the frozen build? (Answered: split heap, and `mem_free`
  counts RAM the collector does not have yet. Confirmed on the box.)
- Would a step clock in C (Phase 3b) make block size stop mattering for timing?

## Workshop shape (draft idea)

1. 10 min: hear it. Play the beat with 11.6 ms blocks and a long list, then 46 ms. Count the clicks.
2. 15 min: the model. Two blocks, one refill job, one long call. The lesson pages (pops, memory, shorter cleanup).
3. 20 min: measure it. Students run a timing script on a box and fill a table. Then the trap: a growing list.
4. 15 min: decide. Pick a block size for the event and defend it with numbers.
