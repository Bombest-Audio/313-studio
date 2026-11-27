"""drumlab's shared contract: rates, tables, notes, options and the LFO shapes the box can play.

Everything here runs on the Mac (CPython + numpy). The box simulator (boxsim/run_box.py) runs under the fork's own
micropython and only reads the plain JSON and WAV files that bake.py and audition.py write from these objects.

How a drum option becomes sound on the box
------------------------------------------
An Option builds a Voice: some Tables (audio rendered on the Mac) and 1-3 NoteSpecs. Each NoteSpec becomes one
synthio.Note that plays a baked table, optionally ring-multiplied by a noise table, through one Biquad, with its
amplitude driven by a once-LFO and its life limited by an Envelope ("gate"). See docs/research-drum-synthesis.md.

Synthio facts this file relies on (circuitpython-313, checked in the research):
- Control values (envelope, LFOs, bend, filter coefficients) change once per 256-sample block: 11.6 ms at 22,050 Hz.
- A table plays exactly 1:1 when Note.frequency = BOX_RATE / (loop_end - loop_start).
- Index 0 of a table is never played on a fresh press, and a note's new gain switches in at a zero crossing, so baked
  tables start with LEAD_ZEROS exact zeros.
- LFO value = table[i] / 32768 * scale + offset, interpolated over (len - 1) intervals when once=True.
- An LFO advances one step before its first read, so a fresh once-LFO plays the table one block ahead (block k reads
  the position for block k + 1). amp_lfo and drop_lfo set phase_offset = -lead_phase() to cancel that exactly.
- Note.amplitude is clamped to +-32767/32768 before use (synthio_block_slot_get_scaled), so an amp LFO's value times
  NoteSpec.level must stay at or under AMP_MAX: anything above is cut, not played.
- The envelope is linear and block-stepped; with sustain 0 the note frees its channel when the level reaches 0.
"""
from __future__ import annotations

import dataclasses
import json
import math
import wave
from typing import Callable

import numpy as np

MODEL_RATE = 48000        # models render here (float64)
BOX_RATE = 22050          # the box's synthio rate
BLOCK = 256               # synthio control block (SYNTHIO_MAX_DUR)
GRID = 512                # note starts snap to this on the event firmware (2,048-byte mixer, two 512-sample blocks)
MAX_TABLE = 16384         # synthio's waveform length cap (0.743 s at 22,050 Hz)
ZERO_TAIL = 32            # a ONE-SHOT ends in this many zeros, and loops on them
LEAD_ZEROS = 4            # exact zeros at the start of every baked table
LFO_POINTS = 33           # LFO tables: 33 points, 32 intervals
INT16_MAX = 32767
AMP_MAX = 32767 / 32768   # synthio clamps Note.amplitude to this
LFO_LEAD_MS = BLOCK * 1000.0 / BOX_RATE   # 11.61 ms: how far ahead a fresh once-LFO reads (one control block)


def lead_phase(duration_ms: float) -> float:
    """The phase_offset (in LFO cycles) that makes a fresh once-LFO of this duration read position 0 on its first
    block. Kept 0.01 % short of the full block so float rounding can never push the first read below 0 (synthio
    would index the table at -1)."""
    return -(LFO_LEAD_MS / duration_ms) * (1.0 - 1e-4)

DRUMS = ("kick", "snare", "clap", "hat_closed", "hat_open", "cymbal", "tom_low", "tom_mid", "tom_high",
         "conga_low", "conga_mid", "conga_high", "rim", "clave", "cowbell", "maracas")
TIERS = ("A", "B", "C-ref")   # A: live synthio recipe, B: baked on the Mac, C-ref: reference for a future C voice
PACKS = ("oneshot", "headloop", "loop")
FILTER_MODES = ("LOW_PASS", "HIGH_PASS", "BAND_PASS")
MAX_FILTER_HZ = 9700.0    # synthio's Biquad cannot place a band above about 9.7 kHz at 22,050 Hz


@dataclasses.dataclass
class Table:
    """Audio for one synthio waveform. data is float in [-1, 1] at `rate`.

    pack:
      'oneshot'  plays once, then loops ZERO_TAIL zeros. Leading zeros are added by bake.
      'headloop' plays `head_ms` of the render, then loops one exact cycle at `loop_hz` (bake crossfades the last
                 `xfade_ms` of the head into that cycle, so the seam is continuous).
      'loop'     the whole table loops (noise, metal). Must be authored at BOX_RATE with whole cycles.
    peak_db: normalise the peak to this (dBFS) when baking; None keeps the level as rendered.
    """
    name: str
    data: np.ndarray
    rate: int = MODEL_RATE
    pack: str = "oneshot"
    head_ms: float = 0.0
    loop_hz: float = 0.0
    xfade_ms: float = 20.0
    peak_db: float | None = -1.0
    meta: dict = dataclasses.field(default_factory=dict)   # model, params, seed, licence

    def __post_init__(self):
        assert self.pack in PACKS, self.pack
        if self.pack == "loop":
            assert self.rate == BOX_RATE, "loop tables are authored at the box rate"
        if self.pack == "headloop":
            assert self.head_ms > 0 and self.loop_hz > 0


@dataclasses.dataclass
class NoteSpec:
    """One synthio.Note. table names a Table in the same Voice, or a builtin (BUILTINS)."""
    table: str
    ratio: float = 1.0                  # pitch ratio against 1:1 playback (headloop: against loop_hz)
    level: float = 1.0                  # Note.amplitude (bake multiplies the amp LFO's scale by it)
    amp: dict | None = None             # an LFO dict from amp_lfo(); None = constant `level`
    bend: dict | None = None            # an LFO dict from drop_lfo(); None = no bend
    gate_ms: float = 1000.0             # envelope decay time (linear, sustain 0): the note frees itself here
    release_ms: float = 20.0            # how fast a re-hit or choke cuts it
    filter: dict | None = None          # {'mode': 'BAND_PASS', 'hz': 1100, 'q': 1.5}
    ring: dict | None = None            # {'table': 'noise_b', 'hz': 28.53}

    def __post_init__(self):
        if self.filter:
            assert self.filter["mode"] in FILTER_MODES, self.filter
            assert 20 <= self.filter["hz"] <= MAX_FILTER_HZ, self.filter
            assert 0.1 <= self.filter["q"] <= 20, self.filter
        if self.amp:
            peak = max(self.amp["table"]) / 32768.0 * self.amp["scale"] * self.level + self.amp.get("offset", 0.0)
            assert peak <= AMP_MAX + 1e-9, (f"amp LFO asks for amplitude {peak:.3f}; synthio clamps it at 1, so the "
                                            f"gate compensation would be cut. Lengthen gate_ms or lower level "
                                            f"(common.fit_gate).")


@dataclasses.dataclass
class Voice:
    tables: list[Table]
    notes: list[NoteSpec]
    reference: np.ndarray | None = None     # the ideal render at MODEL_RATE, for A/B (tier B and C-ref)


@dataclasses.dataclass
class Option:
    id: str                    # 'K2', 'S1', ... (from the research design)
    drum: str                  # one of DRUMS
    name: str                  # short human name
    tier: str                  # one of TIERS
    build: Callable[[], Voice]
    choke: str | None = None   # 'hats' for the hats
    licence: str = "original"  # e.g. 'MIT port of Plaits (c) Emilie Gillet' or 'original'
    summary: str = ""

    def __post_init__(self):
        assert self.drum in DRUMS, self.drum
        assert self.tier in TIERS, self.tier


# ---- envelopes and LFOs (plain dicts, so boxsim can read them from JSON) -------------------------------------------

def gate(decay_ms: float, release_ms: float = 20.0) -> dict:
    """synthio.Envelope(attack_time=0, decay_time=decay, sustain_level=0, release_time=release)."""
    return {"attack": 0.0, "decay": decay_ms / 1000.0, "sustain": 0.0, "release": release_ms / 1000.0}


def amp_lfo(curve: Callable[[float], float], duration_ms: float, gate_ms: float, level: float = 1.0) -> dict:
    """A once-LFO for Note.amplitude that plays `curve(t_ms)` (a gain, 0..1) over duration_ms, divided by the gate's
    linear decay (1 - t/gate_ms) so the product is the curve itself. Tables are int16, so the compensated values are
    stored halved and played with scale 2 * level. phase_offset cancels synthio's one-block read-ahead, so block k
    plays curve(k * 11.6 ms) against the gate's level for that block. After duration_ms the LFO holds its last value.

    Pass the level here OR as NoteSpec.level, not both: bake multiplies the scale by NoteSpec.level again. synthio
    clamps Note.amplitude at 1, so the compensated value times the level must stay <= 1 (NoteSpec checks;
    fit_gate finds a gate that keeps it there)."""
    assert gate_ms > duration_ms, "the gate must outlast the curve"
    pts = []
    for i in range(LFO_POINTS):
        t = duration_ms * i / (LFO_POINTS - 1)
        g = max(0.0, min(1.0, curve(t))) / max(1e-6, 1.0 - t / gate_ms)
        pts.append(int(round(min(2.0, g) / 2.0 * INT16_MAX)))
    return {"table": pts, "rate": 1000.0 / duration_ms, "scale": 2.0 * level, "offset": 0.0, "once": True,
            "interpolate": True, "phase_offset": lead_phase(duration_ms)}


def fit_gate(curve: Callable[[float], float], duration_ms: float, level: float, k_min: float = 1.05,
             k_max: float = 8.0) -> float:
    """The shortest gate (k_min to k_max times duration_ms, 5 % steps) for which amp_lfo(curve, ...) played at
    `level` never asks synthio for an amplitude above AMP_MAX. Raises ValueError when no gate in range fits (a curve
    that holds near 1 needs level < 1: the gate needs duration / (1 - level))."""
    k = k_min
    while k <= k_max + 1e-9:
        g = round(duration_ms * k, 1)
        lfo = amp_lfo(curve, duration_ms, g)
        if max(lfo["table"]) < INT16_MAX and max(lfo["table"]) / 32768.0 * lfo["scale"] * level <= AMP_MAX:
            return g
        k += 0.05
    raise ValueError(f"no gate up to {k_max}x {duration_ms} ms keeps the amp LFO under 1 at level {level}")


def exp_tail(hold_ms: float, t60_ms: float, start: float = 1.0) -> Callable[[float], float]:
    """Flat at `start` for hold_ms, then an exponential decay that reaches -60 dB t60_ms later."""
    def curve(t):
        if t <= hold_ms:
            return start
        return start * 10.0 ** (-3.0 * (t - hold_ms) / t60_ms)
    return curve


def delayed_tail(delay_ms: float, t60_ms: float, start: float = 1.0) -> Callable[[float], float]:
    """Silent for delay_ms, then `start` decaying exponentially to -60 dB over t60_ms (a clap's tail)."""
    def curve(t):
        if t < delay_ms:
            return 0.0
        return start * 10.0 ** (-3.0 * (t - delay_ms) / t60_ms)
    return curve


def flat(level: float = 1.0) -> Callable[[float], float]:
    return lambda t: level


def drop_lfo(octaves: float, tau_ms: float) -> dict:
    """A once-LFO for Note.bend (octaves): starts `octaves` up and falls exponentially (tau) to 0 over 5 tau.
    phase_offset cancels synthio's one-block read-ahead (as in amp_lfo), so the first block plays the top of the drop."""
    dur = 5.0 * tau_ms
    pts = []
    for i in range(LFO_POINTS):
        t = dur * i / (LFO_POINTS - 1)
        v = math.log2(1.0 + (2.0 ** octaves - 1.0) * math.exp(-t / tau_ms)) / octaves   # 1 -> ~0
        pts.append(int(round(v * INT16_MAX)))
    pts[-1] = 0
    return {"table": pts, "rate": 1000.0 / dur, "scale": octaves, "offset": 0.0, "once": True, "interpolate": True,
            "phase_offset": lead_phase(dur)}


# ---- builtin tables (authored at the box rate, deterministic) ------------------------------------------------------

def _white(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = rng.uniform(-1.0, 1.0, n)
    return x / np.max(np.abs(x))


BUILTINS = {
    # 4,096 white samples, played at 1:1 (5.383 Hz): the main waveform of a "ring noise" voice
    "noise_a": Table("noise_a", _white(4096, 313), rate=BOX_RATE, pack="loop", peak_db=None,
                     meta={"model": "white", "seed": 313}),
    # 1,024 white samples, used as ring_waveform at a step that never lines up with noise_a (28.53 Hz)
    "noise_b": Table("noise_b", _white(1024, 1), rate=BOX_RATE, pack="loop", peak_db=None,
                     meta={"model": "white", "seed": 1}),
    # 16 samples of full scale: a "DC" main waveform, so ring noise alone can play through a voice
    "dc16": Table("dc16", np.ones(16), rate=BOX_RATE, pack="loop", peak_db=None, meta={"model": "dc"}),
}
RING_NOISE_HZ = 28.53   # noise_b as ring at this rate: step 1.3247 samples, decorrelated from noise_a at 1:1


def ring_noise_note(**kw) -> NoteSpec:
    """A voice of white noise that never repeats: noise_a (1:1) times noise_b (ring)."""
    return NoteSpec(table="noise_a", ring={"table": "noise_b", "hz": RING_NOISE_HZ}, **kw)


# ---- WAV and sidecar I/O --------------------------------------------------------------------------------------------

def to_int16(x: np.ndarray) -> np.ndarray:
    return np.clip(np.round(np.asarray(x, dtype=np.float64) * INT16_MAX), -32768, INT16_MAX).astype(np.int16)


def write_wav(path: str, x: np.ndarray, rate: int) -> None:
    """Mono 16-bit PCM. Float input is taken as [-1, 1]; int16 input is written as is."""
    data = x if x.dtype == np.int16 else to_int16(x)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.astype("<i2").tobytes())


def read_wav(path: str) -> tuple[np.ndarray, int]:
    """Mono 16-bit PCM -> (float array in [-1, 1], rate)."""
    with wave.open(path, "rb") as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2, path
        rate = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768.0
    return data, rate


def write_json(path: str, obj) -> None:
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)


def db(x: float) -> float:
    return 20.0 * math.log10(max(x, 1e-12))


def undb(d: float) -> float:
    return 10.0 ** (d / 20.0)
