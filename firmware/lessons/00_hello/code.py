# Lesson 00: hello from the box.
# No screen, no buttons yet. Just the chip, the USB cable and print().
#
# What to notice:
#   1. print() text shows up in your serial terminal. That's your debug channel for every later lesson.
#   2. This file runs top to bottom, once. The "while True" loop at the end is what keeps it alive.
#   3. The loop never sleeps. It checks the clock and only acts when enough time has passed.
#      Every lesson after this one (and the real 313 engine) is built on that same loop.
#   4. The clock is a whole number of milliseconds, not a decimal. See "Why whole numbers" below.
#   5. Save this file again on the CIRCUITPY drive and watch the box restart it by itself.
import gc
import os
import time

import board
import microcontroller

# ---- Part 1: who am I? Runs once, right after power-on (after boot.py). ----
info = os.uname()
print()
print("hello from the 313 Box")
print("CircuitPython", info.release)
print("board        ", board.board_id)
print("chip speed   ", microcontroller.cpu.frequency // 1000000, "MHz")
print("chip temp    ", round(microcontroller.cpu.temperature, 1), "C")   # built-in sensor, not calibrated: can be 10+ C off
print("free memory  ", gc.mem_free() // 1024, "KB")
print()

# ---- Part 2: the main loop. Runs forever. ----
#
# Why whole numbers: time.monotonic() gives seconds as a decimal (a float). The box's floats only keep 6 or 7
# digits. Right after power-on that's plenty. After an hour the clock can only move in ~1 ms jumps, and after
# a day in ~30 ms jumps. A drum machine would start to wobble. time.monotonic_ns() gives a whole number of
# nanoseconds instead, and whole numbers never lose digits. Dividing by 1000000 turns it into milliseconds.
HEARTBEAT_MS = 1000         # print once per second


def now_ms():
    return time.monotonic_ns() // 1000000      # // divides and drops the decimals, so the answer stays whole


next_beat = now_ms() + HEARTBEAT_MS    # monotonic = never jumps backwards, even if a clock gets changed
loops = 0                              # how many times the loop ran since the last heartbeat
beats = 0

while True:
    loops += 1
    now = now_ms()

    # Not time yet? Go round again straight away. No time.sleep(): a sleeping loop can't notice a button press.
    if now < next_beat:
        continue

    beats += 1
    print("beat", beats, " loop ran", loops, "times this second")
    next_beat += HEARTBEAT_MS      # add to the plan, not to "now", so a late beat doesn't push every later one
    loops = 0
