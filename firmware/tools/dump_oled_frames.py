#!/usr/bin/env python3
"""Make app/test/fixtures/oled-frames.json: twenty Views and the exact pixels softscreen.py draws for each.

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
ROW = [i in (0, 3, 4, 8, 10, 12) for i in range(16)]
KICK_STEPS = [i in (0, 8, 10) for i in range(16)]


def state(**kw):
    s = dict(pads=PADS, sel=0, steps=KICK_STEPS, row_hits=ROW, pattern=1, pattern_count=3, tempo=120)
    s.update(kw)
    return s


# (name, state, fade): fade 0 to 3 ages the hits on a home grid (softscreen.render)
CASES = [
    ("home stopped", state(), 0),
    ("home playing with hits", state(playing=True, head=3, fired={0, 2}, muted={"snare"}), 0),
    ("hit at fade 2", state(playing=True, head=3, fired={0, 2}), 2),
    ("sound with a note", state(mode="SOUND", sel=2, note="hat_closed"), 0),
    ("sound held", state(mode="SOUND", sel=2, held=True), 0),
    ("pattern with one queued", state(mode="PATTERN", pattern=1, queued=3, blink=True, playing=True, head=1), 0),
    ("pattern chain", state(mode="PATTERN", pattern=2, chain=[1, 3]), 0),
    ("tempo", state(mode="TEMPO", beat_count=2, tempo=96), 0),
    ("step with the head on a lit step", state(mode="STEP", head=8, playing=True, held=True), 0),
    ("step with the head on an empty step", state(mode="STEP", head=1, playing=True), 0),
    ("mute", state(mode="MUTE", muted={"kick", "tom_high"}), 0),
    ("shift and a paused hook", state(shift=True, hook_paused=True), 0),
    ("live recording", state(live=True, playing=True, head=4, fired={4}), 0),
    ("knob caught", state(knob=("TONE", "1800HZ", "")), 0),
    ("knob not caught", state(knob=("DECAY", "350MS", ">")), 0),
    ("error", state(toast=("NO SAVE", 3)), 0),
    ("long message", state(toast=("RESET KICK", 2)), 0),
    ("mic", state(mic=True, toast=("RECORD 2S", 2)), 0),
    ("demo", state(locked=True), 0),
    ("save bar at half", state(save_bar=0.5), 0),
    ("saved with glitch", state(toast=("SAVED", 2), glitch=True), 0),
    ("hit at fade 1", state(playing=True, head=3, fired={0, 2}), 1),
    ("hit at fade 3", state(playing=True, head=3, fired={0, 2}), 3),
    ("knob caught with a left arrow", state(knob=("FX", "123456", "<")), 0),
    ("knob with a 10 character label and value", state(knob=("ABCDEFGHIJ", "0123456789", "")), 0),
    ("save bar empty", state(save_bar=0.0), 0),
    ("save bar full", state(save_bar=1.0), 0),
    ("mic message with glitch", state(mic=True, toast=("MIC ON", 2), glitch=True), 0),
    ("lowercase and unknown glyphs", state(knob=("a?z", "q~", "")), 0),
    ("pattern 12 held (a 6 character label)", state(mode="PATTERN", pattern=12, pattern_count=12, held=True), 0),
]


def generate():
    """The whole file as text."""
    frames = []
    for name, s, fade in CASES:
        v = view.build(s)
        rows = ["".join("1" if p else "0" for p in row) for row in softscreen.render(v, fade)]
        frames.append({"name": name, "view": v, "fade": fade, "rows": rows})
    return json.dumps(frames, indent=1) + "\n"


def main():
    with open(OUT, "w", newline="\n") as f:
        f.write(generate())
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
