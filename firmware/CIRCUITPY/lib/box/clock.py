# The box's clock: whole milliseconds since start, as a small int, with no memory used per read.
# Pure Python (the tick source is passed in), so CPython tests can drive it with a fake clock.
#
# Why not the obvious choices (measured on the box with lessons/00_hello/bench_clocks.py):
#   time.monotonic()            a float. CircuitPython floats keep ~22 bits, so after an hour it moves in ~1 ms
#                               steps and after a day in ~30 ms steps. A beat clock would wobble.
#   time.monotonic_ns() // 1e6  exact, but the ns number is too big for a small int. Every read built ~68 bytes
#                               of objects, so the heap filled and garbage collection paused the loop at random.
#   supervisor.ticks_ms()       fast and allocation-free, but it starts again from 0 every 2**29 ms (6.2 days),
#                               and the first restart is set to happen ~65 s after power-on. A plain
#                               "now < next_at" check breaks a minute after boot.
# make_clock() wraps ticks_ms: it counts each restart, so the time it returns only goes up. It starts at 0 and
# stays a small int for 2**30 ms (12.4 days). After that it is still right, just slower.
PERIOD = 1 << 29        # supervisor.ticks_ms() wraps here


def make_clock(ticks_ms):
    """ticks_ms: a function returning ms that wraps at PERIOD (supervisor.ticks_ms on the box).
    Returns now_ms(), which must be called at least once per wrap period (6.2 days). The main loop does."""
    last = ticks_ms()
    base = -last                # so the first reading is 0

    def now_ms():
        nonlocal last, base     # closure variables: faster than module globals, which are dict lookups
        t = ticks_ms()
        if t < last:            # ticks_ms started again from 0
            base += PERIOD
        last = t
        return base + t

    return now_ms


EDGE_MAX_AGE = 10000    # ms. An input edge older than this (or from the future) has a bad stamp: treat it as "now"


def edge_time(now, ticks_now, ticks_edge):
    """When a pad or key edge really happened, in the engine's time.
    keypad stamps each edge with supervisor.ticks_ms() as it happens. The engine may only read it later (the loop was
    busy), so `now` would be too late. ticks_now is ticks_ms() read now; ticks_edge is the stamp. Both wrap at
    PERIOD, and the subtraction is done so the wrap does not matter."""
    age = (ticks_now - ticks_edge) % PERIOD
    if age > EDGE_MAX_AGE:
        return now
    return max(0, now - age)
