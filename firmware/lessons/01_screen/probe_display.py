# The engine's screen, old against new. Needs lib/box on the box, plus the old display.py saved as
# lib/box/display_old.py (git show <commit>:firmware/CIRCUITPY/lib/box/display.py). Copy this over code.py.
# Both run with auto_refresh off and refresh() called by hand, so each update can be timed on its own.
import time

import busio
import displayio

from box import display_old, pins as P
from box.display import Display

REPEATS = 16
PATTERN = [s % 4 == 0 for s in range(16)]      # a kick on every beat


def us():
    return time.monotonic_ns() // 1000


def scenarios():
    def playhead(i):
        return "PAT 1  120 BPM", "KICK", PATTERN, i % 16

    def wrap(i):
        return "PAT 1  120 BPM", "KICK", PATTERN, 15 if i % 2 else 0

    def tempo(i):
        return "PAT 1  12%d BPM" % (i % 10), "KICK", PATTERN, -1

    def big(i):
        return "PAT 1  120 BPM", "SNARE" if i % 2 else "KICK", PATTERN, -1

    def nothing(i):
        return "PAT 1  120 BPM", "KICK", PATTERN, -1

    return [("playhead steps", playhead), ("playhead 15 to 0", wrap), ("tempo digit", tempo),
            ("big text", big), ("nothing changed", nothing)]


def bench(disp, dev):
    out = {}
    for name, make in scenarios():
        disp.show(*make(REPEATS))                 # start from a known picture
        dev.refresh(target_frames_per_second=None)
        show_total = refresh_total = worst = 0
        for i in range(REPEATS):
            t0 = us()
            disp.show(*make(i))
            t1 = us()
            dev.refresh(target_frames_per_second=None)
            t2 = us()
            show_total += t1 - t0
            refresh_total += t2 - t1
            worst = max(worst, t2 - t0)
        out[name] = (show_total // REPEATS, refresh_total // REPEATS, worst)
    return out


displayio.release_displays()                 # the last run's screen still holds the I2C pins
i2c = busio.I2C(P.SCL, P.SDA, frequency=400000)
old = display_old.Display(i2c, print)
old.dev.auto_refresh = False
before = bench(old, old.dev)
new = Display(i2c, print)
after = bench(new, new.dev)

print()
print("microseconds, average of", REPEATS, "(worst = slowest single show + refresh)")
print("%-18s %8s %8s %8s   %8s %8s %8s" % ("", "old show", "refresh", "worst", "new show", "refresh", "worst"))
for name, _ in scenarios():
    a, b = before[name], after[name]
    print("%-18s %8d %8d %8d   %8d %8d %8d" % (name, a[0], a[1], a[2], b[0], b[1], b[2]))
while True:
    pass
