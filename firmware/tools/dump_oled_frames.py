#!/usr/bin/env python3
"""Make app/test/fixtures/oled-frames.json: a dozen Views and the exact pixels softscreen.py draws for each.

The app's renderFrame() (app/src/ui/oledRender.ts) must draw the same pixels. app/test/oled.test.ts checks that, so the
two renderers cannot drift apart. Run from the repo root after changing view.py or softscreen.py:
    python3 firmware/tools/dump_oled_frames.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "CIRCUITPY", "lib"))

from box import softscreen, view  # noqa: E402

OUT = os.path.join(ROOT, "app", "test", "fixtures", "oled-frames.json")

PADS = ["kick", "snare", "hat_closed", "hat_open", "clap", "tom_low", "tom_high", "cowbell",
        "rim", "clave", "shaker", "crash", "conga_low", "conga_high", None, None]
KNOBS = [("TONE", "2400HZ", ""), ("DECAY", "350MS", ""), ("ECHO", "0%", "")]


def state(**kw):
    s = dict(pads=PADS, sel=0, steps=[1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0], knobs=KNOBS,
             pattern=1, pattern_count=3, tempo=120, resting="KICK")
    s.update(kw)
    return s


CASES = [
    ("home stopped", state()),
    ("home playing with a flash", state(playing=True, step=3, head=3, flash=8, fired={2}, muted={"snare"})),
    ("sound", state(mode="SOUND", sel=2, resting="HAT CLOSE")),
    ("pattern with one queued", state(mode="PATTERN", pattern=1, queued=3, blink=True, playing=True, step=1, head=1)),
    ("tempo", state(mode="TEMPO", beat_count=2, tempo=96, resting="96 BPM")),
    ("step with the head on a lit step", state(mode="STEP", head=3, playing=True, step=3, held=True)),
    ("mute", state(mode="MUTE", muted={"kick", "tom_high"}, sel_muted=True)),
    ("shift", state(shift=True, hook_paused=True)),
    ("shift help sheet", state(shift=True, sheet=True)),
    ("live recording with a flash", state(live=True, playing=True, step=4, head=4, flash=3)),
    ("error toast", state(toast=("NO SAVE", 3))),
    ("demo", state(locked=True)),
    ("save bar at half", state(resting="SAVE", save_bar=0.5)),
    ("glitch", state(glitch=True, resting="313")),
]


def generate():
    """The whole file as text."""
    frames = []
    for name, s in CASES:
        v = view.build(s)
        rows = ["".join("1" if p else "0" for p in row) for row in softscreen.render(v)]
        frames.append({"name": name, "view": v, "rows": rows})
    return json.dumps(frames, indent=1) + "\n"


def main():
    with open(OUT, "w", newline="\n") as f:
        f.write(generate())
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
