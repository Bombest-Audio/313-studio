# Turning a sound recipe from project.json into synthio notes. CircuitPython only.
# Recipe fields: docs/project-format.md. Kit drums (wave "kit") play baked tables from /sounds/kit (kit.py does the
# recipe math; the engine loads the tables at project load). Every other wave is built here, the way drumlab's
# tier-A voices are (docs/research-drum-synthesis.md):
# - the envelope is a gate: sustain 0, a 20 ms release, so a re-hit or a choke cuts the old hit in about a block
# - decay_ms is T60, the time to fall 60 dB, played by an exponential amplitude LFO divided by the gate's own fall
# - a pitch drop falls exponentially
# - noise is ring noise: a 4,096-sample white table at 1:1 times the 1,024-sample noise table as the ring, so it
#   never repeats, and every hit is different
# - every filter sits at or under 9,700 Hz (synthio cannot place one higher at 22,050 Hz)
# All tables are array('h'): they take heap like anything else, but the garbage collector does not scan their items
# for pointers.
# synthio moves an LFO one 256-sample block before its first read, so every LFO table here starts one block early
# (LEAD_MS) and is built with phase_offset 0.
import array
import math
import random
import synthio

from . import kit as kitmod

SIZE = 512
AMP = 32000
RATE = 22050             # the synth's sample rate (audiobudget.RATE; not imported, so this module stays light)
BLOCK = 256              # synthio's control block
LEAD_MS = BLOCK * 1000.0 / RATE   # 11.6 ms: how far ahead a fresh LFO reads
NOISE_SIZE = 1024        # the ring table: random samples
NOISE_MAIN = 4096        # the main noise table, played 1:1 (one sample per output sample)
NOISE_HZ = RATE / NOISE_MAIN          # 5.38 Hz: the main noise table at 1:1
RING_HZ = 28.53          # the ring table's speed: a step of 1.32 samples, which never lines up with the main table
NOISE_TOP = kitmod.TONE_MAX   # the highest band centre or tone the box can play (9,700 Hz)
NOISE_Q = 0.7            # how wide a noise layer's band is (a lower Q is a wider band)
RELEASE_S = 0.02         # a re-hit, a choke or a timed cut lets go this fast
LFO_POINTS = 33          # amplitude and drop LFO tables: 33 points, 32 steps
GATE_K = 1.5             # the gate lasts this many times the T60, so the amplitude LFO never asks for more than 1
TABLE_CACHE = 32         # LFO tables kept for reuse. When full the cache is emptied, so it can't grow without limit
BLIP_MS = 80             # a kit drum whose table is missing plays a short sine blip


def _table(fn, n=SIZE):
    t = array.array("h")
    for i in range(n):               # one sample at a time: no list of n numbers on the way
        t.append(int(fn(i)))
    return t


def _build_waves():
    return {
        "sine": _table(lambda i: math.sin(2 * math.pi * i / SIZE) * AMP),
        "triangle": _table(lambda i: (4 * abs(i / SIZE - 0.5) - 1) * AMP),
        "square": _table(lambda i: AMP if i < SIZE // 2 else -AMP),
        "saw": _table(lambda i: (2 * i / SIZE - 1) * AMP),
    }


WAVES = _build_waves()
WAVES["noise"] = _table(lambda i: random.randint(-AMP, AMP), NOISE_SIZE)          # the ring
NOISE_MAIN_TABLE = _table(lambda i: random.randint(-AMP, AMP), NOISE_MAIN)
_lfo_tables = {}
_kit = {"index": None, "tables": {}}


def use_kit(index, tables):
    """The engine hands over the kit it loaded (kit.json as plain dicts, and {table name: array('h')})."""
    _kit["index"] = index
    _kit["tables"] = tables


# ---------- LFO tables (pure maths, cached) ----------
def _cached(key, build):
    t = _lfo_tables.get(key)
    if t is None:
        if len(_lfo_tables) >= TABLE_CACHE:
            _lfo_tables.clear()
        t = _lfo_tables[key] = build()
    return t


def amp_points(attack_ms, t60_ms, gate_ms):
    """The amplitude LFO's 33 values (halved: played with scale 2). The LFO lasts attack + T60 + one block. Point i is
    the time i/32 of that, one block early. After the attack the level falls 60 dB in t60_ms, divided by the gate's
    linear fall from the end of the attack, so level x gate is the exponential itself."""
    dur = attack_ms + t60_ms + LEAD_MS
    pts = []
    for i in range(LFO_POINTS):
        t = max(0.0, dur * i / (LFO_POINTS - 1) - LEAD_MS) - attack_ms
        if t <= 0:
            g = 1.0
        else:
            g = 10.0 ** (-3.0 * t / t60_ms) / max(1e-6, 1.0 - t / gate_ms)
        pts.append(int(min(2.0, g) / 2.0 * 32767))     # rounded down: 2 x 16384 / 32768 would be over full
    return pts


def drop_points(octaves, ms):
    """The pitch drop's 33 values (1 = `octaves` up, 0 = the pitch), one block early: an exponential fall with a
    time constant of ms / 3 that lands on the pitch at ms (drumlab common.drop_lfo's shape)."""
    dur = ms + LEAD_MS
    tau = ms / 3.0
    pts = []
    for i in range(LFO_POINTS):
        t = max(0.0, dur * i / (LFO_POINTS - 1) - LEAD_MS)
        v = math.log(1.0 + (2.0 ** octaves - 1.0) * math.exp(-t / tau)) / math.log(2) / octaves
        pts.append(int(round(v * 32767)))
    pts[-1] = 0
    return pts


def gate_ms(attack_ms, decay_ms):
    """How long the gate envelope's linear fall lasts, after the attack."""
    return GATE_K * max(decay_ms, 5)


def envelope(attack_ms, decay_ms):
    """A gate: the attack, then a linear fall over gate_ms() to 0, and a 20 ms release (sustain 0). The note frees
    its channel by itself; a re-hit or a choke cuts it in about one block."""
    a = max(attack_ms, 0.5) / 1000.0
    return synthio.Envelope(attack_time=a, decay_time=gate_ms(attack_ms, decay_ms) / 1000.0, sustain_level=0,
                            release_time=RELEASE_S)


def amp_lfo(attack_ms, decay_ms, volume):
    """Note.amplitude: volume x an exponential fall of 60 dB over decay_ms (T60), after the attack."""
    a, d = max(attack_ms, 0.5), max(decay_ms, 5)
    g = gate_ms(attack_ms, decay_ms)
    key = ("amp", round(a, 1), round(d, 1))
    pts = _cached(key, lambda: array.array("h", amp_points(a, d, g)))
    return synthio.LFO(waveform=pts, rate=1000.0 / (a + d + LEAD_MS), scale=2.0 * volume, offset=0.0,
                       phase_offset=0.0, once=True, interpolate=True)


def drop_lfo(drop):
    """Pitch drop: start `octaves` above the pitch and fall to it in `ms` (Note.bend is in octaves)."""
    if not drop or drop.get("octaves", 0) <= 0:
        return None
    octaves, ms = drop["octaves"], max(drop["ms"], 1)
    key = ("drop", round(octaves, 3), round(ms, 1))
    pts = _cached(key, lambda: array.array("h", drop_points(octaves, ms)))
    return synthio.LFO(waveform=pts, rate=1000.0 / (ms + LEAD_MS), scale=octaves, offset=0.0, phase_offset=0.0,
                       once=True, interpolate=True)


def _lfo(d):
    """A kit LFO dict (kit.notes; its table is already an array('h')) -> synthio.LFO, or a plain number."""
    if d is None or not isinstance(d, dict):
        return d
    return synthio.LFO(waveform=d["table"], rate=d["rate"], scale=d["scale"], offset=d["offset"],
                       phase_offset=d["phase_offset"], once=True, interpolate=True)


# ---------- filters ----------
_OLD_FILTERS = {"LOW_PASS": "low_pass_filter", "HIGH_PASS": "high_pass_filter", "BAND_PASS": "band_pass_filter"}


def make_filter(synth, tone_hz, resonance, mode="LOW_PASS"):
    """A low-pass, high-pass or band-pass at tone_hz (at most NOISE_TOP). 0 Hz = no filter. Handles the CircuitPython
    9 and 10 APIs."""
    if not tone_hz:
        return None
    hz = min(tone_hz, NOISE_TOP)
    try:
        return getattr(synth, _OLD_FILTERS[mode])(hz, resonance)       # CircuitPython 9.x
    except AttributeError:
        pass
    try:
        return synthio.Biquad(getattr(synthio.FilterMode, mode), frequency=hz, Q=resonance)   # 10.x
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


# ---------- one note ----------
def _voice(synth, wave, pitch, attack_ms, decay_ms, volume, drop=None, tone_hz=0, resonance=NOISE_Q):
    kw = dict(envelope=envelope(attack_ms, decay_ms), amplitude=amp_lfo(attack_ms, decay_ms, volume))
    if wave == "noise":
        kw["waveform"] = NOISE_MAIN_TABLE
        kw["ring_waveform"] = WAVES["noise"]
        kw["ring_frequency"] = RING_HZ
        hz = NOISE_HZ
    else:
        kw["waveform"] = WAVES.get(wave, WAVES["sine"])
        hz = pitch
    bend = drop_lfo(drop)
    if bend is not None:
        kw["bend"] = bend
    filt = _filter_for(synth, wave, pitch, tone_hz, resonance)
    if filt is not None:
        kw["filter"] = filt
    return synthio.Note(hz, **kw)


def _kit_note(synth, n, tables):
    t = _kit["index"]["tables"][n["table"]]
    env = synthio.Envelope(attack_time=0.0, decay_time=n["gate_ms"] / 1000.0, sustain_level=0,
                           release_time=n["release_ms"] / 1000.0)
    kw = dict(waveform=tables[n["table"]], waveform_loop_start=t["loop_start"], waveform_loop_end=t["loop_end"],
              envelope=env, amplitude=_lfo(n["amplitude"]))
    if n["bend"]:
        kw["bend"] = _lfo(n["bend"])
    f = n["filter"]
    if f:
        filt = make_filter(synth, f["hz"], f["q"], f["mode"])
        if filt is not None:
            kw["filter"] = filt
    if n["ring"]:
        kw["ring_waveform"] = tables[n["ring"]["table"]]
        kw["ring_frequency"] = n["ring"]["hz"]
    return synthio.Note(n["frequency"], **kw)


def blip(recipe):
    """What a kit drum plays when the kit or its table did not load: a short sine at its pitch, so the pad still
    answers."""
    pitch = min(max(recipe.get("pitch") or 220, 40), 2000)
    return _voice(None, "sine", pitch, 1, min(recipe.get("decay_ms") or BLIP_MS, BLIP_MS), recipe.get("volume", 0.8))


def kit_notes(recipe, synth):
    plan = kitmod.notes(_kit["index"], recipe)
    tables = _kit["tables"]
    if plan is None or any(n["table"] not in tables or (n["ring"] and n["ring"]["table"] not in tables)
                           for n in plan):
        return [blip(recipe)]
    return [_kit_note(synth, n, tables) for n in plan]


def cut_ms(recipe):
    """When the engine should let go of this hit, in ms after the press (a kit drum shortened by decay_ms), or None."""
    if recipe.get("wave") != "kit":
        return None
    return kitmod.hit_cut_ms(_kit["index"], recipe)


def notes_for(recipe, synth):
    """A list of synthio.Note for one hit of this sound (one per layer, or per kit note)."""
    wave = recipe["wave"]
    if wave == "clip":
        return []                      # clips play through the mixer, not the synth (engine handles them)
    if wave == "kit":
        return kit_notes(recipe, synth)
    out = [_voice(synth, wave, recipe["pitch"], recipe["attack_ms"], recipe["decay_ms"], recipe["volume"],
                  recipe.get("drop"), recipe.get("tone_hz", 0), recipe.get("resonance", 0.7))]
    layer = recipe.get("layer")
    if layer:
        out.append(_voice(synth, layer["wave"], layer["pitch"], 1, layer["decay_ms"], layer["volume"]))
    return out
