# Turning a sound recipe from project.json into synthio notes. CircuitPython only.
# Recipe fields: docs/project-format.md. Built from the drum voices proven in pocket_audio.py.
# The starter kit in project.json is voiced after the classic early-80s analog drum machine: a long tuned boom kick,
# a snare with a noise snap, band-passed noise for hats, clap, cymbal and maracas, and two squares for the cowbell.
import random
import synthio

try:
    import ulab.numpy as np
except ImportError:  # builds without ulab: fall back to plain arrays
    np = None

SIZE = 512
AMP = 32000
RATE = 22050             # the synth's sample rate (audiobudget.RATE; not imported, so this module stays light)
NOISE_SIZE = 1024        # random samples, read in an order that never repeats (NOISE_STEP), so the noise is no buzz
NOISE_STEP = 1.618       # table samples per output sample: the golden ratio, so one pass never lines up with the last
NOISE_HZ = RATE * NOISE_STEP / NOISE_SIZE
NOISE_TOP = 9900         # the highest band centre the box can play (just under half the sample rate)
NOISE_Q = 0.7            # how wide a noise layer's band is (a lower Q is a wider band)


def _table(fn):
    if np is not None:
        return np.array([int(fn(i)) for i in range(SIZE)], dtype=np.int16)
    import array
    return array.array("h", [int(fn(i)) for i in range(SIZE)])


def _build_waves():
    import math
    return {
        "sine": _table(lambda i: math.sin(2 * math.pi * i / SIZE) * AMP),
        "triangle": _table(lambda i: (4 * abs(i / SIZE - 0.5) - 1) * AMP),
        "square": _table(lambda i: AMP if i < SIZE // 2 else -AMP),
        "saw": _table(lambda i: (2 * i / SIZE - 1) * AMP),
    }


def _noise_table():
    if np is not None:
        return np.array([random.randint(-AMP, AMP) for _ in range(NOISE_SIZE)], dtype=np.int16)
    import array
    return array.array("h", [random.randint(-AMP, AMP) for _ in range(NOISE_SIZE)])


WAVES = _build_waves()
WAVES["noise"] = _noise_table()
if np is not None:
    _DROP = np.array([32767, 0], dtype=np.int16)    # LFO shape: straight line from 1 down to 0
else:
    import array
    _DROP = array.array("h", [32767, 0])


def envelope(attack_ms, decay_ms):
    a = max(attack_ms, 0.5) / 1000.0
    d = max(decay_ms, 5) / 1000.0
    return synthio.Envelope(attack_time=a, decay_time=d, sustain_level=0, release_time=d)


def drop_lfo(drop):
    """Pitch drop: start `octaves` above the pitch and fall to it over `ms` (Note.bend is in octaves)."""
    if not drop or drop.get("octaves", 0) <= 0:
        return None
    return synthio.LFO(waveform=_DROP, rate=1000.0 / max(drop["ms"], 1), scale=drop["octaves"],
                       once=True, interpolate=True)


def make_filter(synth, tone_hz, resonance, mode="LOW_PASS"):
    """A low-pass (the tone setting) or a band-pass (noise). 0 Hz = no filter. Handles the CircuitPython 9 and 10 APIs."""
    if not tone_hz:
        return None
    try:
        old = synth.band_pass_filter if mode == "BAND_PASS" else synth.low_pass_filter    # CircuitPython 9.x
        return old(tone_hz, resonance)
    except AttributeError:
        pass
    try:
        return synthio.Biquad(getattr(synthio.FilterMode, mode), frequency=tone_hz, Q=resonance)   # 10.x
    except (AttributeError, TypeError):
        return None


def noise_band(pitch):
    """Where a noise sound's band sits. For noise, pitch is the brightness (docs/project-format.md)."""
    return min(max(pitch, 30), NOISE_TOP)


def _filter_for(synth, wave, pitch, tone_hz, resonance):
    """A tone setting is a low-pass. With the tone off, noise goes through a band at its pitch, so a hat hisses
    high and a clap sits low. Other waves play as they are."""
    if tone_hz:
        return make_filter(synth, tone_hz, resonance)
    if wave == "noise":
        return make_filter(synth, noise_band(pitch), resonance, "BAND_PASS")
    return None


def _hz(wave, pitch):
    """The note's frequency. Noise reads its long table at a fixed speed: its pitch is set by the band instead."""
    return NOISE_HZ if wave == "noise" else pitch


def notes_for(recipe, synth):
    """A list of synthio.Note for one hit of this sound (one per layer)."""
    out = []
    wave = recipe["wave"]
    if wave == "clip":
        return out                     # clips play through the mixer, not the synth (engine handles them)
    kw = dict(waveform=WAVES.get(wave, WAVES["sine"]),
              envelope=envelope(recipe["attack_ms"], recipe["decay_ms"]),
              amplitude=recipe["volume"])
    bend = drop_lfo(recipe.get("drop"))
    if bend is not None:
        kw["bend"] = bend
    filt = _filter_for(synth, wave, recipe["pitch"], recipe.get("tone_hz", 0), recipe.get("resonance", 0.7))
    if filt is not None:
        kw["filter"] = filt
    out.append(synthio.Note(_hz(wave, recipe["pitch"]), **kw))
    layer = recipe.get("layer")
    if layer:
        lw = layer["wave"]
        lkw = dict(waveform=WAVES.get(lw, WAVES["sine"]), envelope=envelope(1, layer["decay_ms"]),
                   amplitude=layer["volume"])
        filt = _filter_for(synth, lw, layer["pitch"], 0, NOISE_Q)
        if filt is not None:
            lkw["filter"] = filt
        out.append(synthio.Note(_hz(lw, layer["pitch"]), **lkw))
    return out
