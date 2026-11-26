"""Writes the tiny test kit in fixtures/kit (kit.json and its WAV tables) and fixtures/sounds-preview, in the format
firmware/tools/drumlab writes the real one (docs/project-format.md, "Kit drums"). Four drums: kick, snare and the
two hats (a choke group). Plain Python, no numpy. Run it again only to change the fixture:
    python3 firmware/tests/fixtures/make_kit.py"""
import array
import json
import math
import os
import random
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "kit")
PREVIEW = os.path.join(HERE, "sounds-preview")
RATE = 22050
LEAD, TAIL = 4, 32
LEAD_MS = 256 * 1000.0 / RATE


def write_wav(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(array.array("h", samples).tobytes())


def oneshot(body):
    """LEAD zeros, the body, TAIL zeros; it loops on the zero tail."""
    t = [0] * LEAD + [int(max(-32767, min(32767, v))) for v in body] + [0] * TAIL
    return t, len(t) - TAIL, len(t)


def amp_lfo(t60_ms, gate_ms):
    """An exponential fall over t60_ms divided by the gate's linear fall, with drumlab's phase_offset (one block)."""
    pts = []
    for i in range(33):
        t = t60_ms * i / 32
        g = 10 ** (-3 * t / t60_ms) / (1 - t / gate_ms)
        pts.append(int(round(min(2.0, g) / 2 * 32767)))
    return {"table": pts, "rate": 1000.0 / t60_ms, "scale": 2.0, "offset": 0.0,
            "phase_offset": -(LEAD_MS / t60_ms) * (1 - 1e-4)}


def main():
    os.makedirs(KIT, exist_ok=True)
    os.makedirs(PREVIEW, exist_ok=True)
    rng = random.Random(313)
    tables = {}

    def table(name, samples, loop_start, loop_end):
        write_wav(os.path.join(KIT, name + ".wav"), samples)
        tables[name] = {"file": name + ".wav", "length": len(samples), "loop_start": loop_start, "loop_end": loop_end}

    kick, ks, ke = oneshot([30000 * math.sin(2 * math.pi * 60 * i / RATE) * math.exp(-i / 2500) for i in range(2000)])
    table("kick_body", kick, ks, ke)
    snare, ss, se = oneshot([26000 * math.sin(2 * math.pi * 180 * i / RATE) * math.exp(-i / 900) for i in range(900)])
    table("snare_body", snare, ss, se)
    table("noise_a", [rng.randint(-32767, 32767) for _ in range(4096)], 0, 4096)
    table("noise_b", [rng.randint(-32767, 32767) for _ in range(1024)], 0, 1024)
    ring = {"table": "noise_b", "hz": 28.53}

    def noise_note(t60, gate, mode, hz, level=1.0):
        return {"table": "noise_a", "frequency": RATE / 4096, "level": level, "amp": amp_lfo(t60, gate),
                "bend": None, "gate_ms": gate, "release_ms": 20, "filter": {"mode": mode, "hz": hz, "q": 0.7},
                "ring": ring}

    bend = {"table": [32767, 0], "rate": 1000.0 / 40, "scale": 0.25, "offset": 0.0, "phase_offset": 0.0}
    voices = {
        "kick": {"root_hz": 60.0, "length_ms": 300, "choke": None, "level": 1.0,
                 "notes": [{"table": "kick_body", "frequency": RATE / TAIL, "level": 0.9, "amp": amp_lfo(280, 400),
                            "bend": bend, "gate_ms": 400, "release_ms": 20, "filter": None, "ring": None}]},
        "snare": {"root_hz": 180.0, "length_ms": 250, "choke": None, "level": 0.8,
                  "notes": [{"table": "snare_body", "frequency": RATE / TAIL, "level": 1.0, "amp": None,
                             "bend": None, "gate_ms": 250, "release_ms": 20, "filter": None, "ring": None},
                            noise_note(200, 300, "BAND_PASS", 3000, 0.7)]},
        "hat_closed": {"root_hz": 1000.0, "length_ms": 60, "choke": "hats", "level": 0.7,
                       "notes": [noise_note(60, 90, "HIGH_PASS", 7000)]},
        "hat_open": {"root_hz": 1000.0, "length_ms": 400, "choke": "hats", "level": 0.7,
                     "notes": [noise_note(400, 600, "HIGH_PASS", 7000)]},
    }
    with open(os.path.join(KIT, "kit.json"), "w") as f:
        json.dump({"version": 1, "rate": RATE, "tables": tables, "voices": voices}, f, indent=1, sort_keys=True)
    # previews: a stand-in for the boxsim render, enough for the level tool (the kick's and snare's bodies, noise for
    # the hats), each at its voice level
    write_wav(os.path.join(PREVIEW, "kick.wav"), [int(v * 0.9) for v in kick])
    write_wav(os.path.join(PREVIEW, "snare.wav"), [int(v * 0.8) for v in snare])
    for name, ms in (("hat_closed", 60), ("hat_open", 400)):
        n = int(ms * RATE / 1000)
        write_wav(os.path.join(PREVIEW, name + ".wav"),
                  [int(rng.randint(-20000, 20000) * 10 ** (-3 * i / n)) for i in range(n)])


if __name__ == "__main__":
    main()
