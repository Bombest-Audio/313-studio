"""Time the box's screen on a real 313 Box plugged into this computer.

    python3 firmware/tools/bench_screen.py                  # finds the box by its USB name, "313 Box"
    python3 firmware/tools/bench_screen.py /dev/cu.usbmodem1201
    python3 firmware/tools/bench_screen.py --hz=1000000         # the screen's bus at another speed (box default 400 kHz)

It stops the box's program, starts a fresh engine from the REPL, and measures two things:

1. Areas: one thing changed on a settled home screen (a pad tile, a row cell, the label, a takeover band...), then
   the time displayio takes to send it. That is the real cost of each area in view.py's cost model.
2. Playing: the demo beat, then every pad hitting every step, at 120 and 180 BPM, with the engine's own loop. Each
   refresh while playing is split into Python (build, plan, merge, writing the TileGrids) and the send itself.
   A knob turn and a takeover wipe are timed the same way.

Nothing is saved. The box restarts by itself at the end. Needs pyserial, like box_check.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import box_check as B  # noqa: E402

CODE = r'''
import time, gc
import busio
HZ = __HZ__
if HZ:                                     # busio itself is read-only: hand hw.py a stand-in that sets the speed
    class _Busio:
        def __getattr__(self, name):
            return getattr(busio, name)
        def I2C(self, scl, sda, frequency=400000, **kw):
            return busio.I2C(scl, sda, frequency=HZ, **kw)
    import sys
    sys.modules["busio"] = _Busio()           # hw.py imports busio inside the function that opens the bus
from box.engine import Engine
from box import view as V
e = Engine()
if e.boot.playing:
    e._boot_end()
d = e.display

class Timed:
    """Stands in for the screen driver: counts the time each send takes, and passes it on."""
    def __init__(self, dev):
        self.dev = dev
        self.ms = []
    def refresh(self, **kw):
        a = time.monotonic_ns()
        self.dev.refresh(**kw)
        self.ms.append((time.monotonic_ns() - a) / 1e6)
dev = Timed(d.dev)
d.dev = dev

calls = []                                 # (python ms, send ms) for every refresh() that sent something
real_send = d._send
def timed_send(budget, now):
    n = len(dev.ms)
    a = time.monotonic_ns()
    real_send(budget, now)
    total = (time.monotonic_ns() - a) / 1e6
    sent = sum(dev.ms[n:])
    if len(dev.ms) > n:
        calls.append((total - sent, sent))
d._send = timed_send

parts = {}                                 # name: [calls, total ms, worst ms] of the Python pieces of a send
def timed(name, fn):
    def wrapper(*a):
        t = time.monotonic_ns()
        r = fn(*a)
        ms = (time.monotonic_ns() - t) / 1e6
        p = parts.setdefault(name, [0, 0.0, 0.0])
        p[0] += 1
        p[1] += ms
        p[2] = max(p[2], ms)
        return r
    return wrapper
V.plan = timed("plan", V.plan)
V.merge = timed("merge", V.merge)
d._apply = timed("apply", d._apply)
d._age_fades = timed("fades", d._age_fades)
d._fill_take = timed("fill_take", d._fill_take)
e._draw = timed("draw (build)", e._draw)

def settle(ms=600):
    start = e.clock()
    while e.clock() - start < ms:
        e.tick(e.clock())
    d.force()

def put(grid, value):
    grid[0] = value

def bump(cells, count):
    for c in cells:
        put(c, (c[0] + 1) % count)

def area(name, change):
    settle(200)
    n = len(dev.ms)
    try:
        change()
    except Exception as err:
        print("RESULT area | %s | failed %r" % (name, err))
        return
    d.dev.refresh(target_frames_per_second=None)
    print("RESULT area | %s | %.1f" % (name, dev.ms[-1]))

def report(name):
    if not calls:
        print("RESULT play | %s | no sends" % name)
        return
    py = sorted(c[0] for c in calls)
    se = sorted(c[1] for c in calls)
    tot = sorted(c[0] + c[1] for c in calls)
    over = sum(1 for t in tot if t > V.REFRESH_BUDGET_MS)
    mid = len(tot) // 2
    for k in sorted(parts):
        c, tot_ms, w = parts[k]
        print("RESULT part | %s | %s | calls %d, mean %.2f, worst %.1f" % (name, k, c, tot_ms / c, w))
    print("RESULT play | %s | sends %d, over %d | total mid %.1f worst %.1f | python mid %.1f worst %.1f | send mid %.1f worst %.1f"
          % (name, len(tot), over, tot[mid], tot[-1], py[mid], py[-1], se[mid], se[-1]))

def run(name, ms, each=None):
    del calls[:]
    parts.clear()
    start = e.clock()
    while e.clock() - start < ms:
        e.tick(e.clock())
        if each:
            each()
    report(name)

gc.collect()
print("RESULT mem | free after engine | %d" % gc.mem_free())
for i in range(3):
    junk = [{"a": [k] * 4} for k in range(400)]
    junk = None
    a = time.monotonic_ns()
    gc.collect()
    print("RESULT gc | collect | %.1f" % ((time.monotonic_ns() - a) / 1e6))
settle(1500)

# 1. areas
area("nothing", lambda: None)
area("nothing again", lambda: None)
for n in (0, 4, 8, 12):
    area("pad %d tile" % (n + 1), lambda n=n: bump([d._grid[n]], len(V.GRID_CODES)))
area("4 pad tiles, one column", lambda: bump([d._grid[n] for n in (0, 4, 8, 12)], len(V.GRID_CODES)))
area("4 pad tiles, one row", lambda: bump([d._grid[n] for n in (0, 1, 2, 3)], len(V.GRID_CODES)))
area("16 pad tiles", lambda: bump(d._grid, len(V.GRID_CODES)))
area("row cell", lambda: bump([d._row[5]], 3))
area("2 row cells", lambda: bump([d._row[5], d._row[6]], 3))
area("label", lambda: d.label.set("STEP"))
area("note", lambda: d.note.set("SNARE"))
area("shift mark", lambda: d.shift_mark.set(chr(0x100 + ord("S"))))
for b in range(len(d._bands)):
    area("band %d shown" % b, lambda b=b: setattr(d._bands[b], "hidden", False))
for b in range(len(d._bands)):
    area("band %d hidden" % b, lambda b=b: setattr(d._bands[b], "hidden", True))
area("whole screen", lambda: setattr(d.play, "hidden", True))
area("whole screen back", lambda: setattr(d.play, "hidden", False))

# 2. playing
d._shown = None
d._sent_for = None
settle(500)
e.beat.tempo = 120
e.beat.play(e.clock())
run("demo 120 BPM", 4000)
e.beat.tempo = 180
run("demo 180 BPM", 4000)
for name in e.project["pads"]:
    if name:
        for k in range(16):
            e.beat.set_step(name, k, True)
run("16 pads every step 180 BPM", 4000)
e.beat.tempo = 120
run("16 pads every step 120 BPM", 4000)

# a knob turn: the knob layer's first value takes over the screen while the beat plays
pos = [0.5]
real_knob = e.hw.knob
def knob(i):
    return pos[0] if i == 0 else real_knob(i)
e.hw.knob = knob
e.knobs._read = knob
turns = [0]
def turn():
    turns[0] += 1
    if turns[0] % 60 == 0:                     # a new knob position every 60 passes: takeovers come and go
        pos[0] = 0.1 + ((turns[0] // 60) % 8) / 10.0
run("16 pads, knob takeovers 120 BPM", 6000, turn)

e.beat.stop()
settle(300)
del calls[:]
e.toasts.error("ERR L12", e.clock())
settle(600)
report("stopped error takeover")
gc.collect()
print("RESULT mem | free at the end | %d" % gc.mem_free())
print("DONE 0")
'''


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--hz=")]
    hz = [int(a[5:]) for a in sys.argv[1:] if a.startswith("--hz=")]
    port = args[0] if args else B.find_port()
    if not port:
        print("No 313 Box found. Plug it in, or name the port.")
        return 1
    box = B.open_port(port)
    try:
        if not B.raw_repl(box):
            print("The box did not answer.")
            return 1
        out = B.run_on_box(box, CODE.replace("__HZ__", str(hz[0] if hz else 0)), 120)
    finally:
        B.restart(box)
        box.close()
    for line in out.splitlines():
        if line.startswith("RESULT "):
            print(line[7:])
        elif "Traceback" in line or "Error" in line:
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
