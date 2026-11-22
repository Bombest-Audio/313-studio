"""Measure how the box spends its time while it plays, so firmware changes can be compared with numbers.

    python3 firmware/tools/bench_audio.py                     # finds the box by its USB name, "313 Box"
    python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201
    python3 firmware/tools/bench_audio.py /dev/cu.usbmodem1201 --json stock-10.3.2.json

It stops the engine on the box, measures, then restarts the box. Nothing needs pressing, and nothing is saved.
What it measures (docs/research-c-engine.md, Phase 1):

- the firmware and CPU clock,
- the audio cost: a fixed Python workload timed with no sound objects, then with the engine's whole audio chain
  playing notes (the difference is what the chain takes from the core that runs Python),
- one garbage collection, and the free memory,
- the starter beat run by the real engine for 15 s: how late each step was played, how many loop passes took over
  30 ms, how long the screen sends took, how long the engine's own garbage collections took, and how many times the
  sound dropped out.

Dropouts are counted only on the research firmware (firmware/cpfork), which adds `I2SOut.underruns`. On stock
firmware that row shows -1 and dropouts are still a listening test (issue 23).

Needs pyserial (pip install pyserial). Use a bench box: any beat or setting changed since the last save is lost.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from box_check import find_port, open_port, raw_repl, restart, run_on_box  # noqa: E402

BEAT_MS = 15000

# Runs on the box. Prints "BENCH <name> <value>" lines and ends with "DONE 1" (what run_on_box waits for).
BOX = r'''
import gc, os, sys, time
def say(name, value):
    print("BENCH", name, value)
def work(n=60000):
    # About 160 ms of plain Python: long enough to span at least one refill of even a 93 ms mixer buffer, so the
    # audio work that lands inside it is counted. Averaged, not the minimum: the minimum would pick a run with no
    # refill in it.
    t = time.monotonic_ns(); x = 0
    for _ in range(n): x += 1
    return (time.monotonic_ns() - t) / 1000000
def pct(xs, p):
    return xs[min(len(xs) - 1, int(len(xs) * p))] if xs else -1
say("firmware", os.uname().version.split(" on ")[0].replace(" ", "_"))
try:
    import microcontroller
    say("cpu_mhz", microcontroller.cpu.frequency // 1000000)
except Exception:
    say("cpu_mhz", -1)
gc.collect()
quiet = sum(work() for _ in range(4)) / 4
say("work_quiet_ms", round(quiet, 2))
import box.engine as E
from box import hw as H
say("mix_buffer_bytes", getattr(H, "MIX_BUFFER_BYTES", 1024))
gcs = []
_collect = E._gc_collect
def timed_collect():
    t = time.monotonic_ns(); _collect(); gcs.append((time.monotonic_ns() - t) / 1000000)
E._gc_collect = timed_collect
e = E.Engine()
clk = e.clock
recipes = e.project["sounds"]
from box import sound
for name in ("kick", "snare", "hat_closed"):
    if name in recipes:
        e.hw.play_notes(sound.notes_for(recipes[name], e.hw.synth))
import synthio
e.hw.play_notes([synthio.Note(frequency=f) for f in (110, 220, 330)])   # held until released: the chain stays busy
loud = sum(work() for _ in range(4)) / 4
say("work_playing_ms", round(loud, 2))
say("audio_cost_pct", round(100 * (loud - quiet) / quiet, 1))
e.hw.synth.release_all()
gc.collect()
say("mem_free", gc.mem_free())
t = time.monotonic_ns(); gc.collect()
say("gc_ms", round((time.monotonic_ns() - t) / 1000000, 1))
late, sends = [], []
if e.display:
    _refresh = e.display.refresh
    def timed_refresh(now=None):
        t = clk(); r = _refresh(now); sends.append(clk() - t); return r
    e.display.refresh = timed_refresh
_play = e._play_beat_sounds
def lateness(now):
    n = _play(now)
    for due in e.beat.due_times:
        late.append(now - due)
    return n
e._play_beat_sounds = lateness
start = clk(); playing = False; long_passes = 0; worst = 0; passes = 0
while clk() - start < __BEAT_MS__ + 2500:
    t = clk()
    if not playing and t - start > 2500:
        e._cmd_beat({"action": "play"}); playing = True
        del sends[:]; del gcs[:]
        u_start = getattr(e.hw.out, "underruns", None)
    e.tick(t)
    if playing:
        d = clk() - t; passes += 1; worst = max(worst, d)
        if d > 30: long_passes += 1
e._cmd_beat({"action": "stop"})
late.sort(); sends.sort(); gcs.sort()
say("steps", len(late))
say("late_p50_ms", pct(late, 0.5))
say("late_p95_ms", pct(late, 0.95))
say("late_max_ms", late[-1] if late else -1)
say("late_over_20ms", len([x for x in late if x > 20]))
say("passes", passes)
say("passes_over_30ms", long_passes)
say("worst_pass_ms", worst)
say("screen_sends", len(sends))
say("screen_p95_ms", pct(sends, 0.95))
say("screen_max_ms", sends[-1] if sends else -1)
say("engine_gcs", len(gcs))
say("engine_gc_max_ms", round(gcs[-1], 1) if gcs else -1)
u_end = getattr(e.hw.out, "underruns", None)
say("dropouts", u_end - u_start if u_start is not None and u_end is not None else -1)
print("DONE 1")
'''

# (name, what it means) in the order the table prints them
ROWS = [
    ("firmware", "Firmware"),
    ("cpu_mhz", "CPU clock, MHz"),
    ("mix_buffer_bytes", "Mixer buffer, bytes"),
    ("audio_cost_pct", "Audio chain, extra time on the Python core, %"),
    ("mem_free", "Free memory, bytes"),
    ("gc_ms", "One garbage collection, ms"),
    ("steps", "Beat steps measured"),
    ("late_p50_ms", "Step late, median, ms"),
    ("late_p95_ms", "Step late, 95th percentile, ms"),
    ("late_max_ms", "Step late, worst, ms"),
    ("late_over_20ms", "Steps over 20 ms late"),
    ("passes_over_30ms", "Loop passes over 30 ms"),
    ("worst_pass_ms", "Worst loop pass, ms"),
    ("screen_p95_ms", "Screen send, 95th percentile, ms"),
    ("screen_max_ms", "Screen send, worst, ms"),
    ("engine_gcs", "Engine garbage collections"),
    ("engine_gc_max_ms", "Engine garbage collection, worst, ms"),
    ("dropouts", "Dropouts during the beat (-1: firmware cannot count)"),
]


def parse(printed):
    """The BENCH lines the box printed, as {name: value}. Numbers become int or float; anything else stays text.
    Raises ValueError if the run did not finish, so a cut-off run is never mistaken for a result."""
    found = {}
    for line in printed.splitlines():
        parts = line.strip().split()
        if len(parts) == 3 and parts[0] == "BENCH":
            name, value = parts[1], parts[2]
            try:
                found[name] = int(value)
            except ValueError:
                try:
                    found[name] = float(value)
                except ValueError:
                    found[name] = value
    if "DONE 1" not in printed or "engine_gc_max_ms" not in found:
        raise ValueError("the bench did not finish")
    return found


def table(results, before=None):
    """The results as aligned text. With before (an earlier run), a second column shows that run beside this one."""
    width = max(len(label) for _name, label in ROWS)
    lines = []
    if before is not None:
        lines.append("%s  %14s  %14s" % ("".ljust(width), "before", "now"))
    for name, label in ROWS:
        now = results.get(name, "-")
        if before is None:
            lines.append("%s  %s" % (label.ljust(width), now))
        else:
            lines.append("%s  %14s  %14s" % (label.ljust(width), before.get(name, "-"), now))
    return "\n".join(lines)


def arguments(argv):
    port = next((a for a in argv if not a.startswith("--") and not a.endswith(".json")), None)
    save = argv[argv.index("--json") + 1] if "--json" in argv and argv.index("--json") + 1 < len(argv) else None
    compare = argv[argv.index("--compare") + 1] if "--compare" in argv and argv.index("--compare") + 1 < len(argv) else None
    return port, save, compare


def main():
    port, save, compare = arguments(sys.argv[1:])
    box = open_port(port or find_port())
    try:
        if not raw_repl(box):
            sys.exit("The box did not give its REPL. Is another program (313 Studio?) holding the port?")
        printed = run_on_box(box, BOX.replace("__BEAT_MS__", str(BEAT_MS)), BEAT_MS / 1000 + 40)
    finally:
        restart(box)
    try:
        results = parse(printed)
    except ValueError as e:
        sys.exit("%s. What the box printed last:\n%s" % (e, printed[-800:]))
    before = None
    if compare:
        with open(compare) as f:
            before = json.load(f)
    print(table(results, before))
    if save:
        with open(save, "w") as f:
            json.dump(results, f, indent=1, sort_keys=True)
        print("saved", save)


if __name__ == "__main__":
    main()
