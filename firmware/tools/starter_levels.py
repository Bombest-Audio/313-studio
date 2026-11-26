# How loud is each starter's beat? Plays the starter patterns from their recipes the way the box's synth does, in plain
# Python, and prints how loud they are next to the drum machine. Run it after changing a starter's sounds or pattern,
# or after the kit is baked again:
#   python3 firmware/tools/starter_levels.py                  print the levels
#   python3 firmware/tools/starter_levels.py --wav FOLDER     also write each beat as a WAV, to listen to
# Synth waves follow lib/box/sound.py and CircuitPython's shared-module/synthio (__init__.c, Note.c, LFO.c, Biquad.c):
# the envelope, the amplitude and drop LFOs move once every 256 samples, an LFO reads one block ahead (sound.py starts
# its tables one block early), a full-scale note is half of full scale, noise is a 4,096-sample table at 1:1 times the
# 1,024-sample ring, and the sum of the notes is squeezed above 28000.
# Kit drums are learned from firmware/sounds-preview/<drum>.wav, the boxsim render of each voice at its root pitch, full
# length and voice level: the hit is that render read faster or slower by the pitch ratio, times the volume, and let
# go at decay_ms when that is shorter (lib/box/kit.py). It is dry: the starters boot with drive, lo-fi and echo at 0.
import array
import math
import os
import random
import sys
import wave

FIRMWARE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(FIRMWARE, "CIRCUITPY", "lib"))

from box import kit as kitmod  # noqa: E402
from box import notes as notesmod  # noqa: E402
from box import project as projectmod  # noqa: E402

RATE = 22050
BLOCK = 256                  # SYNTHIO_MAX_DUR
LEAD_MS = BLOCK * 1000.0 / RATE
SIZE, AMP = 512, 32000       # the wave tables, as in lib/box/sound.py
NOISE_SIZE, NOISE_MAIN, RING_HZ, NOISE_TOP, NOISE_Q = 1024, 4096, 28.53, 9700, 0.7   # noise, as in lib/box/sound.py
GATE_K = 1.5                 # sound.GATE_K
RELEASE_MS = 20              # a re-hit, a choke or a kit drum's decay lets go this fast
CHANNELS = 24                # CIRCUITPY_SYNTHIO_MAX_CHANNELS on this chip
KNEE = 28000
SQUEEZE = 0xFFFFFFF // (32768 * CHANNELS - KNEE)
KIT_DIR = os.path.join(FIRMWARE, "CIRCUITPY", "sounds", "kit")
PREVIEW_DIR = os.path.join(FIRMWARE, "sounds-preview")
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
        "noise": [noise.randint(-AMP, AMP) for _ in range(NOISE_SIZE)],
        "noise_main": [noise.randint(-AMP, AMP) for _ in range(NOISE_MAIN)],
    }


TABLES = tables()
_bands = {}


def band_table(wave_name, pitch):
    """saw, square and pulse are band-limited (lib/box/sound.py build_band): the band the note's pitch picks."""
    b = notesmod.band(pitch)
    if b >= len(notesmod.BAND_TOPS):
        return TABLES["sine"]
    if (wave_name, b) not in _bands:
        acc = [0.0] * SIZE
        for k, a in notesmod.harmonics(wave_name, b):
            off = (SIZE // 4 - k * int(SIZE * notesmod.PULSE_DUTY / 2)) if wave_name == "pulse" else 0
            a = -a if wave_name == "saw" else a
            for i in range(SIZE):
                acc[i] += a * TABLES["sine"][(k * i + off) % SIZE]
        peak = max(abs(v) for v in acc) or 1.0
        _bands[(wave_name, b)] = [int(v * AMP / peak) for v in acc]
    return _bands[(wave_name, b)]


def env_step(seconds):
    """How far the envelope moves in one block (convert_time_to_rate)."""
    samples = int(round(seconds * RATE))
    return 32767 if samples == 0 else min(32767, max(1, 32767 * BLOCK // samples))


def low_pass(hz, q):
    w = 2 * math.pi * min(hz, NOISE_TOP) / RATE
    alpha = math.sin(w) / (2 * q)
    a0 = 1 + alpha
    b0 = (1 - math.cos(w)) / 2 / a0
    return b0, 2 * b0, b0, -2 * math.cos(w) / a0, (1 - alpha) / a0


def high_pass(hz, q):
    w = 2 * math.pi * min(hz, NOISE_TOP) / RATE
    alpha = math.sin(w) / (2 * q)
    a0 = 1 + alpha
    b0 = (1 + math.cos(w)) / 2 / a0
    return b0, -2 * b0, b0, -2 * math.cos(w) / a0, (1 - alpha) / a0


def band_pass(hz, q):
    """Constant 0 dB peak band-pass, the shape synthio's BAND_PASS Biquad has."""
    w = 2 * math.pi * min(hz, NOISE_TOP) / RATE
    alpha = math.sin(w) / (2 * q)
    a0 = 1 + alpha
    return alpha / a0, 0.0, -alpha / a0, -2 * math.cos(w) / a0, (1 - alpha) / a0


# ---------- LFOs, as sound.py builds them and LFO.c reads them ----------
def amp_points(attack_ms, t60_ms, gate_ms):
    """sound.amp_points."""
    dur = attack_ms + t60_ms + LEAD_MS
    pts = []
    for i in range(33):
        t = max(0.0, dur * i / 32 - LEAD_MS) - attack_ms
        g = 1.0 if t <= 0 else 10.0 ** (-3.0 * t / t60_ms) / max(1e-6, 1.0 - t / gate_ms)
        pts.append(int(min(2.0, g) / 2.0 * 32767))
    return pts


def drop_points(octaves, ms):
    """sound.drop_points."""
    dur, tau = ms + LEAD_MS, ms / 3.0
    pts = []
    for i in range(33):
        t = max(0.0, dur * i / 32 - LEAD_MS)
        pts.append(int(round(math.log2(1.0 + (2.0 ** octaves - 1.0) * math.exp(-t / tau)) / octaves * 32767)))
    pts[-1] = 0
    return pts


def lfo_value(points, dur_ms, scale, block):
    """What a once-LFO (phase_offset 0) gives for block `block`: it moves one block before each read."""
    accum = min((block + 1) * BLOCK * 1000.0 / RATE / dur_ms, 32767 / 32768)
    pos = accum * (len(points) - 1)
    i = int(pos)
    nxt = points[min(i + 1, len(points) - 1)]
    return (points[i] * (1 - (pos - i)) + nxt * (pos - i)) / 32768 * scale


def voice(wave_name, pitch, attack_ms, decay_ms, volume, drop=None, tone_hz=0, resonance=0.7, mode="low"):
    """One note, from hit to silence, as a list of numbers on the box's 16-bit scale (lib/box/sound.py).
    A hold sound on the beat is held for decay_ms and fades by release_ms: close enough to count it as a hit with
    that decay, so it is played that way here."""
    noise = wave_name == "noise"
    a, d = max(attack_ms, 0.5), max(decay_ms, 5)
    gate = GATE_K * d
    amp = amp_points(a, d, gate)
    up, down = env_step(a / 1000.0), env_step(gate / 1000.0)
    level, rising = min(up, 32767), up < 32767
    if tone_hz and not noise:
        coeffs = {"high": high_pass, "band": band_pass}.get(mode, low_pass)(tone_hz, min(resonance, 2.0))
    elif tone_hz:
        coeffs = low_pass(tone_hz, resonance)
    elif noise:
        coeffs = band_pass(min(max(pitch, 30), NOISE_TOP), resonance)
    else:
        coeffs = None
    dropping = drop and drop["octaves"] != 0              # below 0 the note rises to its pitch
    if dropping:
        bend_pts, bend_ms = drop_points(drop["octaves"], max(drop["ms"], 1)), max(drop["ms"], 1) + LEAD_MS
    x1 = x2 = y1 = y2 = 0.0
    phase, ring_phase, blocks, out = 0.0, 0.0, 0, []
    if noise:
        table = TABLES["noise_main"]
    elif wave_name in ("saw", "square", "pulse"):
        table = band_table(wave_name, pitch)
    else:
        table = TABLES[wave_name]
    ring, ring_step = TABLES["noise"], RING_HZ * NOISE_SIZE / RATE
    while level > 0:
        bend = lfo_value(bend_pts, bend_ms, drop["octaves"], blocks) if dropping else 0.0
        size = len(table)
        step = 2 ** bend if noise else pitch * 2 ** bend * SIZE / RATE
        if step <= size / 2:                                # above that the synth plays nothing
            gain = level * lfo_value(amp, a + d + LEAD_MS, 2.0 * volume, blocks) / 65536.0
            for _ in range(BLOCK):
                phase = (phase + step) % size
                x = table[int(phase)]
                if noise:
                    ring_phase = (ring_phase + ring_step) % NOISE_SIZE
                    x = int(ring[int(ring_phase)] * x / 32768)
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


# ---------- kit drums, from their previews ----------
_previews = {}
_kits = {}


def kit_index(folder=None):
    """kit.json as kit.parse() reads it, or None when there is no kit."""
    folder = folder or KIT_DIR
    if folder not in _kits:
        path = os.path.join(folder, "kit.json")
        if os.path.exists(path):
            with open(path) as f:
                _kits[folder] = kitmod.parse(f.read())
        else:
            _kits[folder] = None
    return _kits[folder]


def preview(drum, folder=None):
    """The boxsim render of a kit drum (firmware/sounds-preview/<drum>.wav) as numbers on the 16-bit scale."""
    path = os.path.join(folder or PREVIEW_DIR, drum + ".wav")
    if path not in _previews:
        with wave.open(path, "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() != RATE:
                raise ValueError(path + " should be mono 16-bit at %d Hz" % RATE)
            data = array.array("h", w.readframes(w.getnframes()))
        _previews[path] = list(data)
    return _previews[path]


def let_go(audio, at):
    """A note let go at sample `at`: it falls to 0 in RELEASE_MS."""
    n = int(RELEASE_MS * RATE / 1000)
    if at >= len(audio):
        return audio
    out = audio[:at]
    for i, v in enumerate(audio[at:at + n]):
        out.append(v * (1 - (i + 1) / n))
    return out


def kit_hit(sound, kit=None, previews=None):
    """One hit of a kit drum: the preview read at the pitch ratio, times the volume, let go at decay_ms."""
    index = kit_index(kit)
    voice_ = index["voices"][sound["kit"]]
    src = preview(sound["kit"], previews)
    r = kitmod.ratio(sound.get("pitch"), voice_["root_hz"])
    vol = sound["volume"]
    out = [src[int(i * r)] * vol for i in range(int(len(src) / r))]
    cut = kitmod.cut_ms(sound.get("decay_ms"), voice_["length_ms"])
    if cut is not None:
        out = let_go(out, int(cut * RATE / 1000))
    return out


def hit(sound, kit=None, previews=None):
    """One hit of a sound: its voice and its layer, or a kit drum."""
    if sound["wave"] == "clip":
        return []
    if sound["wave"] == "kit":
        return kit_hit(sound, kit, previews)
    out = voice(sound["wave"], sound["pitch"], sound["attack_ms"], sound["decay_ms"], sound["volume"], sound["drop"],
                sound["tone_hz"], sound["resonance"], sound.get("filter", "low"))
    layer = sound["layer"]
    if layer:
        semis = layer.get("semis")
        pitch = layer["pitch"] if semis is None else sound["pitch"] * 2 ** (semis / 12.0)
        extra = voice(layer["wave"], pitch, 1, layer["decay_ms"], layer["volume"], resonance=NOISE_Q)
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


def pattern_audio(project, kit=None, previews=None):
    """One bar of the starter pattern as it sounds when it loops (the tails of the last bar are in it), before the
    volume knob. As on the box, a hit lets go of the last hit of the same sound and of its choke group (in 20 ms)."""
    beat = project["beat"]
    step = 60.0 / beat["tempo"] / 4 * RATE
    bar = int(round(step * projectmod.STEPS))
    sounds = project["sounds"]
    hits = sorted((int(round(i * step)) + lap * bar, name) for lap in range(2)
                  for name, row in beat["patterns"][beat["current"]].items() for i, c in enumerate(row) if c == "x")
    cache = dict((name, hit(sounds[name], kit, previews)) for _, name in hits)
    played = []                                       # [start, name, audio]
    for at, name in hits:
        group = sounds[name].get("choke")
        for p in played:
            if p[1] == name or (group and sounds[p[1]].get("choke") == group):
                p[2] = let_go(p[2], at - p[0])
        played.append([at, name, cache[name]])
    out = [0.0] * (2 * bar)
    for at, _, audio in played:
        for i, v in enumerate(audio[:2 * bar - at]):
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


def load(path, kit=None):
    """A starter project, read the way the box reads it (with the kit, so a drum's pitch and decay default to it)."""
    index = kit_index(kit)
    with open(path) as f:
        project, errors = projectmod.load(f.read(), index["voices"] if index else None)
    if errors:
        raise ValueError("%s: %s" % (path, "; ".join(errors)))
    return project


def measure(path, kit=None, previews=None):
    """{"rms", "speaker", "peak"} in dBFS for a starter project's beat, and the audio."""
    audio = pattern_audio(load(path, kit), kit, previews)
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
