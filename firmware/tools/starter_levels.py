# How loud is each starter's beat? Plays the starter patterns from their recipes the way the box's synth does, in plain
# Python, and prints how loud they are next to the drum machine. Run it after changing a starter's sounds or pattern:
#   python3 firmware/tools/starter_levels.py                  print the levels
#   python3 firmware/tools/starter_levels.py --wav FOLDER     also write each beat as a WAV, to listen to
# The sums follow CircuitPython's shared-module/synthio (__init__.c, Note.c, LFO.c, Biquad.c): the envelope and the
# pitch drop move once every 256 samples, a full-scale note is half of full scale, and the sum of the notes is squeezed
# above 28000. It is dry: the starters boot with drive, lo-fi and echo at 0.
import array
import math
import os
import random
import sys
import wave

FIRMWARE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(FIRMWARE, "CIRCUITPY", "lib"))

from box import project as projectmod  # noqa: E402

RATE = 22050
BLOCK = 256                  # SYNTHIO_MAX_DUR
SIZE, AMP = 512, 32000       # the wave tables, as in lib/box/sound.py
CHANNELS = 24                # CIRCUITPY_SYNTHIO_MAX_CHANNELS on this chip
KNEE = 28000
SQUEEZE = 0xFFFFFFF // (32768 * CHANNELS - KNEE)
STARTERS = {
    "drum machine": os.path.join(FIRMWARE, "CIRCUITPY", "project.json"),
    "melodic synth": os.path.join(FIRMWARE, "examples", "melodic_synth_project.json"),
    "effects processor": os.path.join(FIRMWARE, "examples", "effects_box_project.json"),
}


def tables():
    noise = random.Random(313)                 # the same noise every run
    return {
        "sine": [int(math.sin(2 * math.pi * i / SIZE) * AMP) for i in range(SIZE)],
        "triangle": [int((4 * abs(i / SIZE - 0.5) - 1) * AMP) for i in range(SIZE)],
        "square": [AMP if i < SIZE // 2 else -AMP for i in range(SIZE)],
        "saw": [int((2 * i / SIZE - 1) * AMP) for i in range(SIZE)],
        "noise": [noise.randint(-AMP, AMP) for _ in range(SIZE)],
    }


TABLES = tables()


def env_step(seconds):
    """How far the envelope moves in one block (convert_time_to_rate)."""
    samples = int(round(seconds * RATE))
    return 32767 if samples == 0 else min(32767, max(1, 32767 * BLOCK // samples))


def low_pass(hz, q):
    w = 2 * math.pi * hz / RATE
    alpha = math.sin(w) / (2 * q)
    a0 = 1 + alpha
    b0 = (1 - math.cos(w)) / 2 / a0
    return b0, 2 * b0, b0, -2 * math.cos(w) / a0, (1 - alpha) / a0


def voice(wave_name, pitch, attack_ms, decay_ms, volume, drop=None, tone_hz=0, resonance=0.7):
    """One note, from hit to silence, as a list of numbers on the box's 16-bit scale."""
    table = TABLES[wave_name]
    up, down = env_step(max(attack_ms, 0.5) / 1000.0), env_step(max(decay_ms, 5) / 1000.0)
    level, rising = min(up, 32767), up < 32767
    coeffs = low_pass(tone_hz, resonance) if tone_hz else None
    x1 = x2 = y1 = y2 = 0.0
    phase, blocks, out = 0.0, 0, []
    while level > 0:
        bend = 0.0
        if drop and drop["octaves"] > 0:
            bend = drop["octaves"] * max(0.0, 1.0 - (blocks + 1) * BLOCK / RATE * 1000.0 / drop["ms"])
        step = pitch * 2 ** bend * SIZE / RATE
        if step <= SIZE / 2:                                # above that the synth plays nothing
            gain = level * volume / 65536.0
            for _ in range(BLOCK):
                phase = (phase + step) % SIZE
                x = table[int(phase)]
                if coeffs:
                    b0, b1, b2, a1, a2 = coeffs
                    y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
                    x2, x1, y2, y1 = x1, x, y1, y
                    x = y
                out.append(x * gain)
        else:
            out.extend([0.0] * BLOCK)
        blocks += 1
        if rising:
            level = min(level + up, 32767)
            rising = level < 32767
        else:
            level = max(level - down, 0)
    return out


def hit(sound):
    """One hit of a sound: its voice and its layer."""
    if sound["wave"] == "clip":
        return []
    out = voice(sound["wave"], sound["pitch"], sound["attack_ms"], sound["decay_ms"], sound["volume"], sound["drop"],
                sound["tone_hz"], sound["resonance"])
    layer = sound["layer"]
    if layer:
        extra = voice(layer["wave"], layer["pitch"], 1, layer["decay_ms"], layer["volume"])
        if len(extra) > len(out):
            out, extra = extra, out
        for i, v in enumerate(extra):
            out[i] += v
    return out


def squeeze(v):
    """synthio_mix_down_sample."""
    if v > KNEE:
        return KNEE + (v - KNEE) * SQUEEZE / 65536.0
    if v < -KNEE:
        return -KNEE + (v + KNEE) * SQUEEZE / 65536.0
    return v


def pattern_audio(project):
    """One bar of the starter pattern as it sounds when it loops (the tails of the last bar are in it), before the
    volume knob. A hit cuts the last hit of the same sound and of its choke group, as the engine does."""
    beat = project["beat"]
    step = 60.0 / beat["tempo"] / 4 * RATE
    bar = int(round(step * projectmod.STEPS))
    sounds = project["sounds"]
    hits = sorted((int(round(i * step)) + lap * bar, name) for lap in range(2)
                  for name, row in beat["patterns"][beat["current"]].items() for i, c in enumerate(row) if c == "x")
    out = [0.0] * (2 * bar)
    cache = dict((name, hit(sounds[name])) for _, name in hits)
    for at, name in hits:
        group = sounds[name]["choke"]
        cut = min([t for t, other in hits if t > at and
                   (other == name or (group and sounds[other]["choke"] == group))] or [2 * bar])
        for i, v in enumerate(cache[name][:cut - at]):
            out[at + i] += v
    return [squeeze(v) for v in out[bar:]]


def db(x):
    return 20 * math.log10(max(x, 1e-9))


def rms_db(audio):
    return db(math.sqrt(sum(v * v for v in audio) / len(audio)) / 32768)


def high_pass(audio, hz=150):
    """Roughly what a small speaker plays: 12 dB per octave off below `hz`."""
    w = 2 * math.pi * hz / RATE
    alpha, c = math.sin(w) / 1.4142, math.cos(w)
    b, a1, a2 = (1 + c) / 2 / (1 + alpha), -2 * c / (1 + alpha), (1 - alpha) / (1 + alpha)
    x1 = x2 = y1 = y2 = 0.0
    out = []
    for x in audio:
        y = b * (x - 2 * x1 + x2) - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x, y1, y
        out.append(y)
    return out


def load(path):
    with open(path) as f:
        project, errors = projectmod.load(f.read())
    if errors:
        raise ValueError("%s: %s" % (path, "; ".join(errors)))
    return project


def measure(path):
    """{"rms", "speaker", "peak"} in dBFS for a starter project's beat, and the audio."""
    audio = pattern_audio(load(path))
    return {"rms": rms_db(audio), "speaker": rms_db(high_pass(audio)), "peak": db(max(abs(v) for v in audio) / 32768),
            "audio": audio}


def write_wav(path, audio, loops=4):
    data = array.array("h", [int(max(-32768, min(32767, v))) for v in audio] * loops)
    with wave.open(path, "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", ""))
        f.writeframes(data.tobytes())


def main(args):
    folder = args[1] if args[:1] == ["--wav"] else None
    base = None
    for name, path in STARTERS.items():
        m = measure(path)
        base = base or m
        print("%-18s rms %6.1f dBFS (%+.1f)   above 150 Hz %6.1f (%+.1f)   peak %5.1f"
              % (name, m["rms"], m["rms"] - base["rms"], m["speaker"], m["speaker"] - base["speaker"], m["peak"]))
        if folder:
            write_wav(os.path.join(folder, name.replace(" ", "_") + ".wav"), m["audio"])


if __name__ == "__main__":
    main(sys.argv[1:])
