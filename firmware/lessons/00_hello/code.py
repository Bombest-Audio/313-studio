# Lesson 00: hello from the box.
# No screen, no buttons yet. Just the chip, the USB cable and print().
#
# What to notice:
#   1. print() text shows up in your serial terminal. That's your debug channel for every later lesson.
#   2. This file runs top to bottom, once. The "while True" loop at the end is what keeps it alive.
#   3. The loop never sleeps. It checks the clock and only acts when enough time has passed.
#      Every lesson after this one (and the real 313 engine) is built on that same loop.
#   4. The clock is a whole number of milliseconds, not a decimal. See "Why this clock" below.
#   5. Save this file again on the CIRCUITPY drive and watch the box restart it by itself.
import gc
import os

import board
import microcontroller
import supervisor

# ---- Part 1: who am I? Runs once, right after power-on (after boot.py). ----
info = os.uname()
print()
print("hello from the 313 Box")
print("CircuitPython", info.release)
print("board        ", board.board_id)
print("chip speed   ", microcontroller.cpu.frequency // 1000000, "MHz")
# The chip's own temperature sensor is often 20 C off until it is calibrated. calibrate_temp.py finds your
# box's offset and tells you the line to put in settings.toml. os.getenv() reads that file.
offset = os.getenv("CPU_TEMP_OFFSET")
temp = microcontroller.cpu.temperature
if offset is None:
    print("chip temp    ", round(temp, 1), "C  (not calibrated: run calibrate_temp.py)")
else:
    print("chip temp    ", round(temp + float(offset), 1), "C  (calibrated, offset", offset + ")")
print("free memory  ", gc.mem_free() // 1024, "KB")
print()

# ---- Part 2: the main loop. Runs forever. ----
#
# Why this clock: the loop reads the clock tens of thousands of times a second, so the clock must be exact,
# fast, and use no memory. bench_clocks.py measured the choices on this box:
#   time.monotonic()   seconds as a decimal (a float). The box's floats keep 6 or 7 digits, so after an hour
#                      the clock moves in ~1 ms jumps, and after a day in ~30 ms jumps. A drum machine wobbles.
#   time.monotonic_ns() // 1000000   exact, but the number is so big that every read builds ~68 bytes of
#                      objects. Memory fills up and garbage collection pauses the loop at random moments.
#   supervisor.ticks_ms()   exact whole ms, fast, no memory. One catch: it starts again from 0 every 6.2 days,
#                      and the first restart is set to happen about 65 s after power-on, on purpose, so
#                      bugs show up in the first minute. Watch for the "wrapped" line below.
# now_ms() uses ticks_ms and adds 2**29 each time it starts again, so "now" only ever goes up.
# (The engine does the same thing in lib/box/clock.py, a little faster.)
HEARTBEAT_MS = 1000         # print once per second
PERIOD = 2 ** 29            # where ticks_ms starts again from 0

last_ticks = supervisor.ticks_ms()
base = -last_ticks          # so now_ms() starts at 0


def now_ms():
    global last_ticks, base             # global: change the variables outside this function, not new ones
    t = supervisor.ticks_ms()
    if t < last_ticks:                  # it went down, so ticks_ms started again from 0
        base += PERIOD
        print("ticks_ms wrapped back to 0. now_ms() kept counting up.")
    last_ticks = t
    return base + t


next_beat = now_ms() + HEARTBEAT_MS    # monotonic = never jumps backwards, even if a clock gets changed
loops = 0                              # how many times the loop ran since the last heartbeat
beats = 0

# The loop count says how many passes fit in a second. What matters more is the slowest pass: a button press
# or a beat is handled on the first pass after it happens, so one slow pass makes that one thing late.
# A normal pass takes about 20 microseconds, so the gap between two passes is usually 0 ms on this clock.
# Anything bigger means something stopped the loop for that long.
previous = now_ms()
longest = 0                            # the biggest gap between two passes since the last heartbeat
print_took = 0                         # how long the last heartbeat's print() took

while True:
    loops += 1
    now = now_ms()
    gap = now - previous
    previous = now
    if gap > longest:
        longest = gap

    # Not time yet? Go round again straight away. No time.sleep(): a sleeping loop can't notice a button press.
    if now < next_beat:
        continue

    beats += 1
    print("beat", beats, " loops", loops, " longest pass", longest, "ms  last print", print_took, "ms")
    next_beat += HEARTBEAT_MS      # add to the plan, not to "now", so a late beat doesn't push every later one
    loops = 0
    longest = 0
    previous = now_ms()            # don't count our own print() as a slow pass. It's measured on its own:
    print_took = previous - now
