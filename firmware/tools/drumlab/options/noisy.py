"""The noise/metal family: clap (CP1), closed hat (HC1), open hat (HO1), crash cymbal (CY1). All tier A.

Each Voice carries the notes the box plays and a 48 kHz reference: the same recipe rendered ideally (sample-exact
envelopes, float filters, fresh noise), so audition can A/B the box against what the recipe is aiming for.

Verifier corrections applied (docs/research/drum-synthesis-2026-11-26.json, verify):
- Every note uses the sustain-0 gate (NoteSpec.gate_ms) with an amp LFO compensated by common.amp_lfo, so voices
  free themselves; release 20 ms so a choke or re-hit cuts in about two blocks.
- METAL is quantised to whole cycles in its 4,410-sample loop (models/metal.py).
- CP1 bursts: an amp LFO steps once per 11.6 ms block and cannot place bursts 10 ms apart, so the burst envelope is
  a small one-shot table at BOX_RATE used as the MAIN waveform, times free-running ring noise (noise_a at a 1.618
  step). The tail is a ring-noise note (noise_a x noise_b) whose amp LFO is delayed_tail, with one LFO point per
  control block so the 34.8 ms (three blocks) delay lands on a block edge. The two notes use different noise steps
  so they never play the same noise.
- Ring-noise notes play noise_a (4,096 samples) as their main waveform, well over the 4-sample minimum.
"""
from __future__ import annotations

import math

import numpy as np

from drumlab import common
from drumlab.models import clap, metal, noise

PLAITS = "MIT port of Plaits (c) Emilie Gillet"
ORIGINAL = "original"
BLOCK_MS = common.BLOCK * 1000.0 / common.BOX_RATE      # 11.61 ms
RELEASE_MS = 20.0


def exp_amp(t60_ms: float) -> tuple[dict, float]:
    """(amp LFO, gate_ms) for an exponential decay to -60 dB at t60_ms, under a sustain-0 gate 20% longer."""
    gate_ms = 1.2 * t60_ms
    return common.amp_lfo(common.exp_tail(0.0, t60_ms), t60_ms, gate_ms), gate_ms


def _ms(n_ms: float, rate: int = common.MODEL_RATE) -> int:
    return int(round(n_ms * rate / 1000.0))


# ---- CP1 clap -------------------------------------------------------------------------------------------------------

CP1 = {"burst_ms": 60.0, "burst_vol": 0.95, "tail_vol": 0.75, "burst_gate_ms": 400.0,
       "burst_ring_hz": 8.711,             # noise_a (4,096) as ring at a 1.618 step
       "tail_delay_blocks": 3}             # 34.8 ms


def build_cp1() -> common.Voice:
    p = clap.DEFAULTS
    env = clap.burst_envelope(common.BOX_RATE, CP1["burst_ms"], p["times_ms"], p["peaks"], p["rise_ms"], p["tau_ms"])
    table = common.Table("cp1_bursts", env, rate=common.BOX_RATE, pack="oneshot", peak_db=None,
                         meta={"model": "clap.burst_envelope", "params": {k: p[k] for k in
                                                                         ("times_ms", "peaks", "rise_ms", "tau_ms")},
                               "seed": 0, "licence": ORIGINAL})
    bursts = common.NoteSpec(table="cp1_bursts", level=CP1["burst_vol"], gate_ms=CP1["burst_gate_ms"],
                             release_ms=RELEASE_MS,
                             filter={"mode": "BAND_PASS", "hz": p["band_hz"], "q": p["burst_q"]},
                             ring={"table": "noise_a", "hz": CP1["burst_ring_hz"]})
    delay_ms = CP1["tail_delay_blocks"] * BLOCK_MS
    dur_ms = (common.LFO_POINTS - 1) * BLOCK_MS          # one LFO point per control block: 371.5 ms
    assert dur_ms > delay_ms + p["tail_t60_ms"]
    tail_gate = dur_ms + 80.0
    tail_amp = common.amp_lfo(common.delayed_tail(delay_ms, p["tail_t60_ms"], common.undb(p["tail_db"])),
                              dur_ms, tail_gate)
    tail = common.ring_noise_note(level=CP1["tail_vol"], amp=tail_amp, gate_ms=tail_gate, release_ms=RELEASE_MS,
                                  filter={"mode": "BAND_PASS", "hz": p["band_hz"], "q": p["tail_q"]})
    return common.Voice(tables=[table], notes=[bursts, tail], reference=clap.render({"tail_delay_ms": delay_ms}))


# ---- HC1 closed hat: a baked tick from METAL + noise ---------------------------------------------------------------

HC1 = {"centre_hz": 7500.0, "q": 2.5, "tau_ms": 12.0, "metal_mix": 0.3, "ms": 70.0, "fade_ms": 20.0, "vol": 0.8,
       "gate_ms": 180.0}


def hat_tick(metal_src: np.ndarray, noise_src: np.ndarray, rate: int, centre_hz: float, q: float, tau_ms: float,
             metal_mix: float, fade_ms: float) -> np.ndarray:
    """Band-pass (peak gain Q, like an SVF band output), swing VCA, high-pass at the centre, normalise, fade out.
    The swing VCA and band-then-high-pass order follow the Plaits hi-hat (MIT)."""
    n = len(metal_src)
    m = metal_mix
    x = (1.0 - m) * metal_src + m * noise_src[:n]
    s = noise.bandpass(x, centre_hz, q, rate) * q
    s = np.where(s > 0, 4.0 * s, 0.1 * s)
    s = s / (1.0 + np.abs(s))
    env = np.exp(-np.arange(n) / (tau_ms * rate / 1000.0))
    y = noise.highpass((s + 0.1) * env, centre_hz, 0.5, rate)
    y = noise.normalise(y)
    nf = _ms(fade_ms, rate)
    y[-nf:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, nf)))
    return y


def build_hc1() -> common.Voice:
    c = HC1
    n_box = _ms(c["ms"], common.BOX_RATE)
    box_src = metal.loop_samples()[:n_box]
    box_noise = common.BUILTINS["noise_a"].data
    data = hat_tick(box_src, box_noise, common.BOX_RATE, c["centre_hz"], c["q"], c["tau_ms"], c["metal_mix"],
                    c["fade_ms"])
    table = common.Table("hc1_tick", data, rate=common.BOX_RATE, pack="oneshot", peak_db=-1.0,
                         meta={"model": "hat_tick", "params": dict(c), "seed": 0, "licence": PLAITS})
    note = common.NoteSpec(table="hc1_tick", level=c["vol"], gate_ms=c["gate_ms"], release_ms=RELEASE_MS)
    n_ref = _ms(c["ms"])
    ref = hat_tick(metal.render({"ms": c["ms"]})[:n_ref], noise.white(n_ref, 7), common.MODEL_RATE, c["centre_hz"],
                   c["q"], c["tau_ms"], c["metal_mix"], c["fade_ms"])
    return common.Voice(tables=[table], notes=[note], reference=ref)


# ---- HO1 open hat: METAL loop through a band plus ring-noise air ---------------------------------------------------

HO1 = {"colour_hz": 7100.0, "metal_q": 1.2, "air_q": 0.7, "t60_ms": 450.0, "air_t60_ratio": 0.8,
       "metal_vol": 0.8, "air_vol": 0.6, "ms": 550.0}


def _ref_air(n: int, hz: float, q: float, t60_ms: float, seed: int) -> np.ndarray:
    return noise.highpass(noise.white(n, seed), hz, q) * noise.exp_env(n, t60_ms)


def _ref_metal(n: int, hz: float, q: float, t60_ms: float) -> np.ndarray:
    return noise.bandpass(metal.bank(n, common.MODEL_RATE), hz, q) * noise.exp_env(n, t60_ms)


def build_ho1() -> common.Voice:
    c = HO1
    air_hz = 0.95 * c["colour_hz"]
    air_t60 = c["air_t60_ratio"] * c["t60_ms"]
    m_amp, m_gate = exp_amp(c["t60_ms"])
    a_amp, a_gate = exp_amp(air_t60)
    notes = [
        common.NoteSpec(table=metal.TABLE_NAME, level=c["metal_vol"], amp=m_amp, gate_ms=m_gate,
                        release_ms=RELEASE_MS, filter={"mode": "BAND_PASS", "hz": c["colour_hz"], "q": c["metal_q"]}),
        common.ring_noise_note(level=c["air_vol"], amp=a_amp, gate_ms=a_gate, release_ms=RELEASE_MS,
                               filter={"mode": "HIGH_PASS", "hz": air_hz, "q": c["air_q"]}),
    ]
    n = _ms(c["ms"])
    ref = (c["metal_vol"] * _ref_metal(n, c["colour_hz"], c["metal_q"], c["t60_ms"])
           + c["air_vol"] * _ref_air(n, air_hz, c["air_q"], air_t60, 21))
    return common.Voice(tables=[metal.loop_table()], notes=notes, reference=noise.normalise(ref))


# ---- CY1 crash: two METAL bands plus a noise wash ------------------------------------------------------------------

CY1 = {"shimmer_hz": 7100.0, "shimmer_t60_ms": 1800.0, "shimmer_vol": 0.7,
       "body_hz": 3440.0, "body_t60_ms": 900.0, "body_vol": 0.35,
       "band_q": 1.2,
       "wash_hz": 6000.0, "wash_q": 0.7, "wash_t60_ms": 1200.0, "wash_vol": 0.3,
       "ms": 2000.0}


def build_cy1() -> common.Voice:
    c = CY1
    s_amp, s_gate = exp_amp(c["shimmer_t60_ms"])
    b_amp, b_gate = exp_amp(c["body_t60_ms"])
    w_amp, w_gate = exp_amp(c["wash_t60_ms"])
    notes = [
        common.NoteSpec(table=metal.TABLE_NAME, level=c["shimmer_vol"], amp=s_amp, gate_ms=s_gate,
                        release_ms=RELEASE_MS, filter={"mode": "BAND_PASS", "hz": c["shimmer_hz"], "q": c["band_q"]}),
        common.NoteSpec(table=metal.TABLE_NAME, level=c["body_vol"], amp=b_amp, gate_ms=b_gate,
                        release_ms=RELEASE_MS, filter={"mode": "BAND_PASS", "hz": c["body_hz"], "q": c["band_q"]}),
        common.ring_noise_note(level=c["wash_vol"], amp=w_amp, gate_ms=w_gate, release_ms=RELEASE_MS,
                               filter={"mode": "HIGH_PASS", "hz": c["wash_hz"], "q": c["wash_q"]}),
    ]
    n = _ms(c["ms"])
    ref = (c["shimmer_vol"] * _ref_metal(n, c["shimmer_hz"], c["band_q"], c["shimmer_t60_ms"])
           + c["body_vol"] * _ref_metal(n, c["body_hz"], c["band_q"], c["body_t60_ms"])
           + c["wash_vol"] * _ref_air(n, c["wash_hz"], c["wash_q"], c["wash_t60_ms"], 31))
    return common.Voice(tables=[metal.loop_table()], notes=notes, reference=noise.normalise(ref))


OPTIONS = [
    common.Option(id="CP1", drum="clap", name="four-hand clap", tier="A", build=build_cp1, licence=ORIGINAL,
                  summary="Four noise bursts 10 ms apart through a 1.1 kHz band, then a delayed 300 ms tail."),
    common.Option(id="HC1", drum="hat_closed", name="metal tick hat", tier="A", build=build_hc1, choke="hats",
                  licence=PLAITS,
                  summary="A 70 ms tick baked from six metal squares and noise, bright band at 7.5 kHz."),
    common.Option(id="HO1", drum="hat_open", name="metal open hat", tier="A", build=build_ho1, choke="hats",
                  licence=PLAITS,
                  summary="Looping metal squares through a 7.1 kHz band plus high-passed air, 450 ms decay."),
    common.Option(id="CY1", drum="cymbal", name="two-band crash", tier="A", build=build_cy1, licence=PLAITS,
                  summary="Metal squares in two bands (7.1 and 3.4 kHz) plus a noise wash, 1.8 s shimmer."),
]
