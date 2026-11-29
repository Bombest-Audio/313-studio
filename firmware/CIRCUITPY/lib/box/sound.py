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
# saw, square and pulse are band-limited: one table per octave band (notes.band), built from harmonics at project
# load, or a few harmonics a pass when a sound changes (work()), at most TABLE_LIMIT of them in all (1 KB each). A hit
# never builds a band: summing even 10 harmonics takes about 70 ms on the box, longer than the mixer can wait.
# The EXTRA_WAVES are built at project load too, or EXTRA_STEP samples a pass by work(); until then a hit plays
# EXTRA_STAND_IN. A hold sound sustains until the engine lets it go,
# then fades by release_ms (fade()).
# A hit may spread into several notes (voicing.spread: a chord, or unison copies detune_cents apart), share one pitch
# path (drop, glide from the last note, vibrato: LFOs chained through their offsets, no Math blocks) and one filter
# whose cutoff can move: a sweep (once, from tone x 2^octaves to the tone) or a wobble (looping, in time with the beat).
# Every cutoff a sweep or wobble reaches is held inside 30 to 9,700 Hz in its table.
import array
import math
import random
import synthio

from . import kit as kitmod
from . import notes as notesmod
from . import voicing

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
BAND_WAVES = ("saw", "square", "pulse")
TABLE_LIMIT = 6          # band tables kept at once: 6 KB in all
STEP_HARMONICS = 2       # harmonics work() adds to a queued band table per pass (about 1,000 sums)
SYNTH_RES_MAX = 2.0      # project.SYNTH_RES_MAX: a synth wave's resonance clips inside the filter above this
FILTER_MODES = {"low": "LOW_PASS", "high": "HIGH_PASS", "band": "BAND_PASS"}
EXTRA_WAVES = ("warm", "dirty", "organ", "chip_tri", "pulse12")   # built at load (prepare), else by work()
CUTOFF_LO = 30           # a moving cutoff never goes under this (a low-pass near 0 Hz sticks)
RING_TOP = 11000         # a ring tone at or above half the sample rate is skipped by synthio: none is set
VIB_RAMP_MS = 150        # a delayed vibrato fades in over this long


def _table(fn, n=SIZE):
    t = array.array("h")
    for i in range(n):               # one sample at a time: no list of n numbers on the way
        t.append(int(fn(i)))
    return t


def _build_waves():
    return {
        "sine": _table(lambda i: math.sin(2 * math.pi * i / SIZE) * AMP),
        "triangle": _table(lambda i: (4 * abs(i / SIZE - 0.5) - 1) * AMP),
    }


WAVES = _build_waves()
WAVES["noise"] = _table(lambda i: random.randint(-AMP, AMP), NOISE_SIZE)          # the ring
NOISE_MAIN_TABLE = _table(lambda i: random.randint(-AMP, AMP), NOISE_MAIN)
_lfo_tables = {}
_extras = {}             # wave name -> array('h'), the EXTRA_WAVES built so far
_kit = {"index": None, "tables": {}}
_bands = {}              # (wave, band) -> array('h')
_band_order = []         # the same keys, oldest first
_wanted = []             # the keys the project's sounds play (prepare): kept when room is made
_queue = []              # keys waiting to be built a few harmonics at a time (work())
_job = None              # the build in progress: [key, sums, harmonics, next harmonic]
_extra_queue = []        # EXTRA_WAVES names waiting for work()
_extra_job = None        # the extra wave being built: [wave, sums so far]
EXTRA_STEP = 128         # samples of an extra wave work() adds per pass (a whole one is about 40 ms on the box)
EXTRA_STAND_IN = {"warm": "sine", "organ": "sine", "dirty": "triangle", "chip_tri": "triangle", "pulse12": "triangle"}


# ---------- band-limited saw, square and pulse ----------
# A low band sums up to 81 harmonics of 512 samples: far too long for one pass of the main loop. At project load
# prepare() builds them all at once; after that a band is queued and work() adds STEP_HARMONICS per pass. Until a band
# is ready the note plays a higher band of its wave (duller, never harsh) or the triangle.
def _band_start(wave, b):
    acc = array.array("f")
    for _ in range(SIZE):
        acc.append(0.0)
    return [(wave, b), acc, notesmod.harmonics(wave, b), 0]


def _band_add(job, count):
    """Add up to count more harmonics to job. Sums sine-table reads, so no math.sin per sample. A pulse is a sum of
    cosines, shifted half its duty. Returns True when every harmonic is in."""
    wave, acc, harm = job[0][0], job[1], job[2]
    sine = WAVES["sine"]
    mask = SIZE - 1
    end = min(job[3] + count, len(harm))
    for j in range(job[3], end):
        k, a = harm[j]
        off = (SIZE // 4 - k * int(SIZE * notesmod.PULSE_DUTY / 2)) if wave == "pulse" else 0
        if wave == "saw":
            a = -a                                   # a rising ramp, as the old table was
        for i in range(SIZE):
            acc[i] += a * sine[(k * i + off) & mask]
    job[3] = end
    return end >= len(harm)


def _band_finish(job):
    acc = job[1]
    peak = max(max(acc), -min(acc)) or 1.0
    k = AMP / peak
    return _table(lambda i: acc[i] * k)


def build_band(wave, b):
    """One period of wave with only the harmonics band b allows (notes.harmonics), peak at AMP, all at once."""
    job = _band_start(wave, b)
    _band_add(job, len(job[2]))
    return _band_finish(job)


def _keep(key, t):
    _bands[key] = t
    _band_order.append(key)
    return t


def _drop_band(key):
    _bands.pop(key, None)
    if key in _band_order:
        _band_order.remove(key)


def _make_room(key):
    """Before keeping key: drop the oldest table no sound plays, else the oldest, until there is room."""
    while len(_bands) >= TABLE_LIMIT and _band_order:
        spare = [k for k in _band_order if k not in _wanted and k != key]
        _drop_band(spare[0] if spare else _band_order[0])


def _room():
    return len(_bands) + len(_queue) + (1 if _job else 0) < TABLE_LIMIT


def _queue_band(key):
    if key not in _bands and key not in _queue and not (_job and _job[0] == key):
        _queue.append(key)


def work(count=STEP_HARMONICS):
    """One small piece of a queued band build: the engine calls it once a pass. Returns True while work is left.
    Never raises: a table there is no memory for is left out, and its notes keep their stand-in."""
    global _job, _extra_job
    try:
        if _job is None and (_extra_job or _extra_queue):
            if _extra_job is None:
                _extra_job = [_extra_queue.pop(0), array.array("f")]
            wave, acc = _extra_job
            for i in range(len(acc), min(len(acc) + EXTRA_STEP, SIZE)):
                acc.append(_shape(wave, i))
            if len(acc) >= SIZE:
                _extra_job = None
                _extras[wave] = _extra_finish(acc)
            return bool(_extra_job or _extra_queue or _queue)
        if _job is None:
            while _queue and _queue[0] in _bands:
                _queue.pop(0)
            if not _queue:
                return False
            _job = _band_start(*_queue.pop(0))
        if _band_add(_job, count):
            job, _job = _job, None
            t = _band_finish(job)
            _make_room(job[0])
            _keep(job[0], t)
    except MemoryError:
        _job = _extra_job = None
    return _job is not None or bool(_queue) or bool(_extra_job or _extra_queue)


def band_table(wave, pitch):
    """The table a note of wave at pitch plays. The best band if it is built. Else, while it is queued, a higher band
    (duller, never harsh), or the triangle. With no room left for another table, the wave's
    newest table."""
    b = notesmod.band(pitch)
    if b >= len(notesmod.BAND_TOPS):
        return WAVES["sine"]
    key = (wave, b)
    t = _bands.get(key)
    if t is not None:
        return t
    room = _room() or key in _queue or (_job is not None and _job[0] == key)
    if room:
        _queue_band(key)
    for up in range(b + 1, len(notesmod.BAND_TOPS)):
        if (wave, up) in _bands:
            return _bands[(wave, up)]
    mine = [k for k in _band_order if k[0] == wave]
    if mine and not room:
        return _bands[mine[-1]]
    return WAVES["triangle"]


# ---------- the other waves (built on first use, 1 KB each) ----------
def _shape(wave, i):
    sine = WAVES["sine"]                             # reads of the sine table, not math.sin: 512 calls add up
    mask = SIZE - 1
    v = sine[i] / AMP
    if wave == "warm":
        return 1.5 * v - 0.5 * v * v * v             # a soft round edge: mostly the fundamental, a little 3rd
    if wave == "dirty":
        v *= 1.8                                     # folded back at the edges: odd harmonics, a hard buzz
        while v > 1 or v < -1:
            v = (2 if v > 1 else -2) - v
        return v
    if wave == "organ":                              # drawbars at the note, an octave up, a fifth above that, 2 up
        return v + (0.7 * sine[(2 * i) & mask] + 0.5 * sine[(3 * i) & mask] + 0.4 * sine[(4 * i) & mask]) / AMP
    if wave == "chip_tri":                           # a 16-step triangle, as old game chips play it
        return math.floor((4 * abs(i / SIZE - 0.5) - 1) * 7.5 + 0.5) / 7.5
    if wave == "pulse12":                            # a thin 12.5% pulse, its DC taken out
        return (1.75 if i < SIZE // 8 else -0.25) / 1.75
    return v


def _extra_finish(acc):
    peak = max(max(acc), -min(acc)) or 1.0
    k = AMP / peak
    return _table(lambda i: acc[i] * k)


def extra_wave(wave):
    """The whole table of an extra wave, built now if it is not yet: about 40 ms on the box, so only at load."""
    t = _extras.get(wave)
    if t is None:
        acc = array.array("f")
        for i in range(SIZE):                        # one pass of the shape, then scaled: half the work of two
            acc.append(_shape(wave, i))
        t = _extras[wave] = _extra_finish(acc)
        if wave in _extra_queue:
            _extra_queue.remove(wave)
    return t


def wave_table(wave, pitch):
    if wave in BAND_WAVES:
        return band_table(wave, pitch)
    if wave in EXTRA_WAVES:
        t = _extras.get(wave)
        if t is not None:
            return t
        if wave not in _extra_queue and not (_extra_job and _extra_job[0] == wave):
            _extra_queue.append(wave)                # a hit never builds it: work() does, a piece a pass
        return WAVES[EXTRA_STAND_IN[wave]]
    return WAVES.get(wave, WAVES["sine"])


def _voice_pitches(recipe):
    """[(wave, pitch)] of a sound and its layer, for the band tables."""
    out = [(recipe.get("wave"), recipe.get("pitch") or 220)]
    layer = recipe.get("layer")
    if layer:
        out.append((layer.get("wave"), layer_pitch(recipe, layer)))
    return out


def prepare(sounds, now=True):
    """The band tables and extra waves these sounds play: built now (project load), or with now=False queued for
    work() (a sound changed while the box plays, so nothing waits). Tables no sound wants go first when there is no room. Never
    raises: a table that can't be built is left to the hit, which plays a stand-in."""
    want = []
    extras = []
    for recipe in sounds.values():
        for wave, pitch in _voice_pitches(recipe):
            if wave in EXTRA_WAVES and wave not in _extras and wave not in extras and not (
                    _extra_job and _extra_job[0] == wave):
                extras.append(wave)
            b = notesmod.band(pitch)
            if wave in BAND_WAVES and b < len(notesmod.BAND_TOPS) and (wave, b) not in want:
                want.append((wave, b))
    _wanted[:] = want
    for wave in extras:
        if not now:
            if wave not in _extra_queue:
                _extra_queue.append(wave)
            continue
        try:
            extra_wave(wave)
        except MemoryError:
            break
    for key in list(_queue):
        if key not in want:
            _queue.remove(key)
    for key in list(_band_order):
        if key not in want and len(_bands) + len([w for w in want if w not in _bands]) > TABLE_LIMIT:
            _drop_band(key)
    for key in want:
        if key in _bands or len(_bands) >= TABLE_LIMIT:
            continue
        if not now:
            _queue_band(key)
            continue
        try:
            _keep(key, build_band(*key))
        except MemoryError:
            return


def layer_pitch(recipe, layer):
    """A layer with semis follows the note; one without plays its own pitch."""
    semis = layer.get("semis")
    if semis is None:
        return layer.get("pitch") or 220
    return recipe.get("pitch", 220) * 2 ** (semis / 12.0)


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
    """The pitch drop's 33 values (1 = `octaves` away, 0 = the pitch), one block early: an exponential glide with a
    time constant of ms / 3 that lands on the pitch at ms (drumlab common.drop_lfo's shape). octaves below 0 is a
    rise: the note starts under its pitch and climbs to it."""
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


def hold_envelope(attack_ms, release_ms):
    """A hold sound: the attack, then full level until the engine lets go, then a linear fall over GATE_K x
    release_ms. fade() puts the exponential on top, so the two together fall 60 dB in release_ms."""
    return synthio.Envelope(attack_time=max(attack_ms, 0.5) / 1000.0, decay_time=0.001, sustain_level=1.0,
                            release_time=GATE_K * max(release_ms, 5) / 1000.0)


def fade(notes, release_ms):
    """Before a held note is let go: its level becomes the same exponential fall a hit has, over release_ms.
    Returns how long, in ms, the notes keep their synthio channels after the let-go (the hold envelope's release)."""
    for n in notes:
        v = n.amplitude
        if isinstance(v, (int, float)):
            n.amplitude = amp_lfo(0.5, release_ms, v)
    return int(GATE_K * max(release_ms, 5)) + 1


_CUT = None


def cut(notes):
    """Before notes are let go (or while they fade): end them in RELEASE_S, so their channels are free for the next
    hit. The engine uses it when held notes have to make room."""
    global _CUT
    if _CUT is None:
        _CUT = synthio.Envelope(attack_time=0.001, decay_time=0.001, sustain_level=1.0, release_time=RELEASE_S)
    for n in notes:
        n.envelope = _CUT


def amp_lfo(attack_ms, decay_ms, volume):
    """Note.amplitude: volume x an exponential fall of 60 dB over decay_ms (T60), after the attack."""
    a, d = max(attack_ms, 0.5), max(decay_ms, 5)
    g = gate_ms(attack_ms, decay_ms)
    key = ("amp", round(a, 1), round(d, 1))
    pts = _cached(key, lambda: array.array("h", amp_points(a, d, g)))
    return synthio.LFO(waveform=pts, rate=1000.0 / (a + d + LEAD_MS), scale=2.0 * volume, offset=0.0,
                       phase_offset=0.0, once=True, interpolate=True)


def drop_lfo(drop):
    """Pitch drop: start `octaves` above the pitch (below it, for a negative number) and glide to it in `ms`
    (Note.bend is in octaves)."""
    if not drop or not drop.get("octaves", 0):
        return None
    octaves, ms = drop["octaves"], max(drop["ms"], 1)
    key = ("drop", round(octaves, 3), round(ms, 1))
    pts = _cached(key, lambda: array.array("h", drop_points(octaves, ms)))
    return synthio.LFO(waveform=pts, rate=1000.0 / (ms + LEAD_MS), scale=octaves, offset=0.0, phase_offset=0.0,
                       once=True, interpolate=True)


def ramp_points(ms, delay_ms=0):
    """33 values: 1 at the start falling in a straight line to 0 at ms (a glide in octaves), or with delay_ms 0
    until delay_ms and then rising to 1 over ms (a vibrato fading in). One block early, as every table here."""
    dur = delay_ms + ms + LEAD_MS
    pts = []
    for i in range(LFO_POINTS):
        t = max(0.0, dur * i / (LFO_POINTS - 1) - LEAD_MS)
        if delay_ms:
            v = min(1.0, max(0.0, (t - delay_ms) / ms))
        else:
            v = max(0.0, 1.0 - t / ms)
        pts.append(int(v * 32767))
    return pts


def glide_lfo(from_hz, to_hz, ms, offset=0.0):
    """Bend from the last note's pitch to this one in ms, straight in octaves (an even slide). offset: the rest of
    the pitch path (a drop) it rides on."""
    octaves = math.log(from_hz / to_hz) / math.log(2)
    ms = max(ms, 1)
    pts = _cached(("glide", round(ms, 1)), lambda: array.array("h", ramp_points(ms)))
    return synthio.LFO(waveform=pts, rate=1000.0 / (ms + LEAD_MS), scale=octaves, offset=offset, phase_offset=0.0,
                       once=True, interpolate=True)


def vibrato_lfo(vib, offset=0.0):
    """Pitch wobble: rate_hz, cents deep, fading in after delay_ms. Rides on offset (glide, drop)."""
    depth = vib.get("cents", 0) / 1200.0
    delay = vib.get("delay_ms", 0)
    scale = depth
    if delay > 0:
        pts = _cached(("vib", round(delay, 1)), lambda: array.array("h", ramp_points(VIB_RAMP_MS, delay)))
        scale = synthio.LFO(waveform=pts, rate=1000.0 / (delay + VIB_RAMP_MS + LEAD_MS), scale=depth, offset=0.0,
                            phase_offset=0.0, once=True, interpolate=True)
    return synthio.LFO(waveform=WAVES["sine"], rate=vib.get("rate_hz", 5.5), scale=scale, offset=offset,
                       phase_offset=0.0, once=False, interpolate=True)


def pitch_path(recipe, to_hz, glide_from=None):
    """The note's bend: its drop, a glide from glide_from (Hz, the sound's last note, when glide_ms is set) and its
    vibrato, chained. None when the pitch stays put."""
    bend = drop_lfo(recipe.get("drop"))
    ms = recipe.get("glide_ms") or 0
    if ms and glide_from and abs(glide_from - to_hz) > 0.01:
        bend = glide_lfo(glide_from, to_hz, ms, 0.0 if bend is None else bend)
    vib = recipe.get("vibrato")
    if vib and vib.get("cents"):
        bend = vibrato_lfo(vib, 0.0 if bend is None else bend)
    return bend


def _cutoff_table(hz_at, count):
    """count cutoff values (Hz, each held inside CUTOFF_LO..NOISE_TOP) as an LFO table and the scale that plays it."""
    f = [min(max(hz_at(i), CUTOFF_LO), NOISE_TOP) for i in range(count)]
    top = max(f)
    return array.array("h", [int(v / top * 32767) for v in f]), top


def sweep_lfo(tone_hz, sweep):
    """A filter envelope: the cutoff starts at tone x 2^octaves and falls (or rises, octaves below 0) to tone_hz in
    ms, fast at first (drop_points' curve)."""
    octaves, ms = sweep.get("octaves", 0), max(sweep.get("ms", 200), 1)
    if not octaves:
        return tone_hz
    key = ("sweep", int(tone_hz), round(octaves, 2), round(ms, 1))

    def build():
        shape = drop_points(octaves, ms)
        return _cutoff_table(lambda i: tone_hz * 2 ** (octaves * shape[i] / 32767.0), LFO_POINTS)
    pts, top = _cached(key, build)
    return synthio.LFO(waveform=pts, rate=1000.0 / (ms + LEAD_MS), scale=top, offset=0.0, phase_offset=0.0,
                       once=True, interpolate=True)


def wobble_lfo(tone_hz, wobble, step_ms):
    """A cutoff that moves up and down `octaves` around tone_hz, at a rate in Hz or in time with the beat."""
    octaves = wobble.get("octaves", 0)
    if not octaves:
        return tone_hz
    key = ("wob", int(tone_hz), round(octaves, 2))

    def build():
        return _cutoff_table(lambda i: tone_hz * 2 ** (octaves * math.sin(2 * math.pi * i / 32)), 32)
    pts, top = _cached(key, build)
    return synthio.LFO(waveform=pts, rate=voicing.wobble_hz(wobble.get("rate", "1/8"), step_ms), scale=top,
                       offset=0.0, phase_offset=0.0, once=False, interpolate=True)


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
    moving = not isinstance(tone_hz, (int, float))       # an LFO (sweep, wobble): only the 10.x Biquad takes one
    hz = tone_hz if moving else min(tone_hz, NOISE_TOP)
    if not moving:
        try:
            return getattr(synth, _OLD_FILTERS[mode])(hz, resonance)   # CircuitPython 9.x
        except AttributeError:
            pass
    try:
        return synthio.Biquad(getattr(synthio.FilterMode, mode), frequency=hz, Q=resonance)   # 10.x
    except (AttributeError, TypeError):
        return None


def noise_band(pitch):
    """Where a noise sound's band sits. For noise, pitch is the brightness (docs/project-format.md)."""
    return min(max(pitch, 30), NOISE_TOP)


def _filter_for(synth, wave, pitch, tone_hz, resonance, mode="low", cutoff=None):
    """A tone setting is a low-pass (or the sound's filter: high or band, for a synth wave). With the tone off, noise
    goes through a band at its pitch, so a hat hisses high and a clap sits low. Other waves play as they are.
    cutoff: a moving cutoff (sweep_lfo, wobble_lfo) in place of tone_hz; where the box can't move one, the tone."""
    if tone_hz and cutoff is not None and not isinstance(cutoff, (int, float)):
        res = resonance if wave == "noise" else min(resonance, SYNTH_RES_MAX)
        mode_name = "LOW_PASS" if wave == "noise" and mode == "low" else FILTER_MODES.get(mode, "LOW_PASS")
        f = make_filter(synth, cutoff, res, mode_name)
        if f is not None:
            return f
    if tone_hz:
        if wave == "noise":
            return make_filter(synth, tone_hz, resonance, FILTER_MODES.get(mode, "LOW_PASS"))
        return make_filter(synth, tone_hz, min(resonance, SYNTH_RES_MAX), FILTER_MODES.get(mode, "LOW_PASS"))
    if wave == "noise":
        return make_filter(synth, noise_band(pitch), resonance, "BAND_PASS")
    return None


# ---------- one note ----------
def _voice(synth, wave, pitch, attack_ms, decay_ms, volume, drop=None, tone_hz=0, resonance=NOISE_Q, mode="low",
           release_ms=None, bend=None, filt=None, ring_ratio=0, shared=None):
    """One note. release_ms set: a hold note (full level until let go). bend (a pitch path) and filt (a filter made
    once for the hit) are shared by every note of a hit; without them the note makes its own from drop and tone."""
    if shared is not None:
        kw = dict(shared)
    elif release_ms is None:
        kw = dict(envelope=envelope(attack_ms, decay_ms), amplitude=amp_lfo(attack_ms, decay_ms, volume))
    else:
        kw = dict(envelope=hold_envelope(attack_ms, release_ms), amplitude=volume)
    if wave == "noise":
        kw["waveform"] = NOISE_MAIN_TABLE
        kw["ring_waveform"] = WAVES["noise"]
        kw["ring_frequency"] = RING_HZ
        hz = NOISE_HZ
    else:
        kw["waveform"] = wave_table(wave, pitch)
        hz = pitch
        if ring_ratio and ring_ratio * pitch < RING_TOP:
            kw["ring_waveform"] = WAVES["sine"]
            kw["ring_frequency"] = ring_ratio * pitch
    if bend is None:
        bend = drop_lfo(drop)
    if bend is not None:
        kw["bend"] = bend
    if filt is None:
        filt = _filter_for(synth, wave, pitch, tone_hz, resonance, mode)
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


def _moving_cutoff(recipe, step_ms):
    tone = recipe.get("tone_hz", 0)
    if not tone:
        return None
    if recipe.get("wobble"):
        return wobble_lfo(tone, recipe["wobble"], step_ms)
    if recipe.get("sweep"):
        return sweep_lfo(tone, recipe["sweep"])
    return None


def notes_for(recipe, synth, step_ms=125.0, glide_from=None):
    """A list of synthio.Note for one hit of this sound: one per chord note or unison copy, plus its layer (or one per
    kit note). step_ms: the beat's step, for a wobble in time. glide_from: the Hz of the sound's last note, still
    sounding, when it glides."""
    wave = recipe["wave"]
    if wave == "clip":
        return []                      # clips play through the mixer, not the synth (engine handles them)
    if wave == "kit":
        return kit_notes(recipe, synth)
    held = recipe.get("release_ms", 150) if recipe.get("hold") else None
    pitch = recipe["pitch"]
    parts = voicing.spread(recipe) if wave != "noise" else [(0, 0.0)]
    volume = recipe["volume"] / len(parts)
    bend = pitch_path(recipe, pitch, glide_from)
    filt = _filter_for(synth, wave, pitch, recipe.get("tone_hz", 0), recipe.get("resonance", 0.7),
                       recipe.get("filter", "low"), _moving_cutoff(recipe, step_ms))
    ring = recipe.get("ring_ratio") or 0
    if held is None:
        shared = {"envelope": envelope(recipe["attack_ms"], recipe["decay_ms"]),
                  "amplitude": amp_lfo(recipe["attack_ms"], recipe["decay_ms"], volume)}
    else:
        shared = {"envelope": hold_envelope(recipe["attack_ms"], held), "amplitude": volume}
    out = []
    for semis, cents in parts:
        p = pitch * 2 ** (semis / 12.0 + cents / 1200.0) if (semis or cents) else pitch
        out.append(_voice(synth, wave, p, recipe["attack_ms"], recipe["decay_ms"], volume, None, 0, NOISE_Q, "low",
                          held, bend, filt, ring, shared))
    layer = recipe.get("layer")
    if layer:
        out.append(_voice(synth, layer["wave"], layer_pitch(recipe, layer), 1, layer["decay_ms"], layer["volume"],
                          release_ms=held))
    return out
