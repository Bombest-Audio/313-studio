"""Checks the firmware against the mock, pixel for pixel.

1. Every play-screen tile: the mock's view (the View contract in docs/box-ux.md B3, plus the mock-only fade, wipe
   and wipeOut) is drawn by softscreen.render(view, fade); the result must equal the mock's own pixels. Frames
   with wipe or wipeOut are display-level (display.py draws them in bands) and are skipped.
   This needs the minimal-design softscreen.render(view, fade=0), built in plan Task 5.
2. Boot tiles 1a, 1b, 1c, 1d, 1f: the matching frame of firmware/CIRCUITPY/splash.bin must equal the mock's pixels.

Not covered: the team card and hand-off (display.py draws them with displayio), and the box's own TileGrid drawing.
The two renderers share a design, so a pass means they agree, not that the design is right.

Usage, from the repo root:
    node docs/design/box-screens/dump-mock.js /tmp/mock.json
    python3 docs/design/box-screens/compare.py /tmp/mock.json
Exit code 1 if anything differs.
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "firmware", "CIRCUITPY", "lib"))
from box import softscreen as S  # noqa: E402

BOOT_TILES = (("1a", 0), ("1b", 400), ("1c", 800), ("1d", 900), ("1f", 1450))
HANDOFF_TILES = ("1g", "1h", "2a", "2b", "3a", "3b", "3c")   # boot runs: a home view under the hand-off dither


CONTRACT = ("label", "note", "marks", "grid", "row", "take")


def to_firmware_view(v):
    """The mock's view dict as a firmware View: the contract keys only."""
    return {k: v[k] for k in CONTRACT}, int(v.get("fade") or 0)


def frame_bits(fb):
    return "".join(str(fb[y][x]) for y in range(64) for x in range(128))


def play_screens(data):
    compared, tiles, skipped, bad = 0, set(), set(), []
    for d in data:
        v = d["view"]
        if not v or d["id"] in HANDOFF_TILES:
            skipped.add(d["id"])
            continue
        if v.get("wipe") is not None and v["wipe"] >= 0 or v.get("wipeOut") is not None and v["wipeOut"] >= 0:
            skipped.add(d["id"] + " (wipe)")
            continue
        fw, fade = to_firmware_view(v)
        mine = frame_bits(S.render(fw, fade))
        compared += 1
        tiles.add(d["id"])
        if mine != d["bits"]:
            n = sum(a != b for a, b in zip(mine, d["bits"]))
            bad.append("%s at %d ms: %d pixels differ" % (d["id"], d["t"], n))
    print("play screens: %d frames, %d tiles compared" % (compared, len(tiles)))
    print("  not play-screen views, skipped:", ", ".join(sorted(skipped)))
    return bad


def boot_frames(data):
    raw = open(os.path.join(ROOT, "firmware", "CIRCUITPY", "splash.bin"), "rb").read()
    count, ms_per = raw[4] | (raw[5] << 8), raw[6] | (raw[7] << 8)
    by_id = {d["id"]: d for d in data}
    bad = []
    for tid, t in BOOT_TILES:
        i = min(t // ms_per, count - 1)
        chunk = raw[8 + i * 1024: 8 + (i + 1) * 1024]
        bits = "".join(format(b, "08b") for b in chunk)
        n = sum(a != b for a, b in zip(bits, by_id[tid]["bits"]))
        if n:
            bad.append("boot %s (%d ms, frame %d): %d pixels differ" % (tid, t, i, n))
    print("boot frames: %d compared against splash.bin" % len(BOOT_TILES))
    return bad


def main():
    data = json.load(open(sys.argv[1]))
    bad = play_screens(data) + boot_frames(data)
    for line in bad:
        print("MISMATCH", line)
    print("FAILED" if bad else "all match")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
