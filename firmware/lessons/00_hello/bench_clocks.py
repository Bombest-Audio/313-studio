# Which clock is fastest? Run it from the >>> prompt:
#     import bench_clocks
#
# The main loop reads the clock every time round, so the clock's cost is paid tens of thousands of times a
# second. This times five ways to get "now", and counts the memory each one uses up.
#
#   monotonic     time.monotonic(): seconds as a float. Fast, but loses precision as the box stays on.
#   ns // 1e6     time.monotonic_ns() // 1000000: exact whole ms. The ns number is too big for a "small int",
#                 so each read builds a new object in memory. Memory filled up means garbage collection.
#   ticks_ms      supervisor.ticks_ms(): whole ms as a small int. Starts again from 0 every 2**29 ms (6.2 days).
#                 The first restart is set to happen about 65 s after power-on, on purpose, so wrap bugs show
#                 up in the first minute instead of on day 6.
#   unwrapped     ticks_ms plus a counter for each time it starts again, so it never jumps backwards.
#                 It starts at 0 and stays a small int for 2**30 ms (12.4 days), then still works, just slower.
#   closure       the same as unwrapped, but its variables live in a closure instead of module globals.
#                 This is the one the engine uses (lib/box/clock.py).
import gc
import time

import supervisor

CALLS = 20000           # for timing
ALLOC_CALLS = 500       # for counting memory, with garbage collection switched off

_PERIOD = 1 << 29
_last = supervisor.ticks_ms()
_base = -_last       # so the unwrapped clock starts at 0 instead of near 2**29


def unwrapped_ms():
    global _last, _base
    t = supervisor.ticks_ms()
    if t < _last:
        _base += _PERIOD
    _last = t
    return _base + t


def make_clock(ticks_ms):
    last = ticks_ms()
    base = -last

    def now_ms():
        nonlocal last, base
        t = ticks_ms()
        if t < last:
            base += _PERIOD
        last = t
        return base + t

    return now_ms


def ns_ms():
    return time.monotonic_ns() // 1000000


def nothing():
    return 0


CLOCKS = [
    ("empty call", nothing),
    ("monotonic", time.monotonic),
    ("ns // 1e6", ns_ms),
    ("ticks_ms", supervisor.ticks_ms),
    ("unwrapped", unwrapped_ms),
    ("closure", make_clock(supervisor.ticks_ms)),
]


def time_it(fn):
    gc.collect()
    start = supervisor.ticks_ms()
    for _ in range(CALLS):
        fn()
    return (supervisor.ticks_ms() - start) & (_PERIOD - 1)     # & keeps it right even if ticks_ms wrapped


def bytes_used(fn):
    gc.collect()
    gc.disable()
    before = gc.mem_free()
    for _ in range(ALLOC_CALLS):
        fn()
    used = before - gc.mem_free()
    gc.enable()
    return used / ALLOC_CALLS


print()
print("each clock called", CALLS, "times")
print("clock         us per call   bytes per call")
for name, fn in CLOCKS:
    ms = time_it(fn)
    us = ms * 1000 / CALLS
    print("%-12s  %10.2f   %14.1f" % (name, us, bytes_used(fn)))
print()
print("'empty call' is the cost of the loop and a function call alone. Subtract it to see each clock's own cost.")
