# Turning a sound recipe from project.json into synthio notes. CircuitPython only.
# Recipe fields: docs/project-format.md. Built from the drum voices proven in pocket_audio.py.
import random
import synthio

try:
    import ulab.numpy as np
except ImportError:  # builds without ulab: fall back to plain arrays
    np = None

SIZE = 512
AMP = 32000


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
        "noise": _table(lambda i: random.randint(-AMP, AMP)),
    }


WAVES = _build_waves()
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


def make_filter(synth, tone_hz, resonance):
    """Low-pass for the tone setting. 0 = no filter. Handles the CircuitPython 9 and 10 APIs."""
    if not tone_hz:
        return None
    try:
        return synth.low_pass_filter(tone_hz, resonance)          # CircuitPython 9.x
    except AttributeError:
        pass
    try:
        return synthio.Biquad(synthio.FilterMode.LOW_PASS, frequency=tone_hz, Q=resonance)   # 10.x
    except (AttributeError, TypeError):
        return None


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
    filt = make_filter(synth, recipe.get("tone_hz", 0), recipe.get("resonance", 0.7))
    if filt is not None:
        kw["filter"] = filt
    out.append(synthio.Note(recipe["pitch"], **kw))
    layer = recipe.get("layer")
    if layer:
        out.append(synthio.Note(layer["pitch"], waveform=WAVES.get(layer["wave"], WAVES["sine"]),
                                envelope=envelope(1, layer["decay_ms"]), amplitude=layer["volume"]))
    return out
