"""Rim, clave and cowbell options (research design R1/R2, CL1/CL2, CB1/CB2), with the verifier's corrections:
- every hit frees itself: sustain-0 gate, decay 2-3x a one-shot's length (or 2x T60 under an LFO tail), 20 ms release;
- tables start on exact zeros (bake adds LEAD_ZEROS), so the first lobe of the crack or the 540 Hz 'tink' is not
  played at a stale level;
- the cowbell loop is the 0.1 s common period (2,205 samples at the box rate, 54 and 80 cycles), never 2,646.

Tier A tables are rendered at BOX_RATE from recipe numbers, the way sound.py would with ulab; their reference is the
same recipe at MODEL_RATE. Tier B tables are 48 kHz model renders for bake.py.
"""
from __future__ import annotations

import math

from drumlab import common
from drumlab.models import cowbell, modalbar, rim

ORIGINAL = "original"
T60_PER_TAU = math.log(1000.0)


def _meta(model: str, params: dict, seed: int, licence: str) -> dict:
    return {"model": model, "params": params, "seed": seed, "licence": licence}


def _oneshot(name, model, params, seed, licence, rate, level, gate_ms, ref_params=None, note_filter=None):
    data = model.render({**params, "rate": rate}, seed)
    ref = model.render({**(ref_params or params), "rate": common.MODEL_RATE}, seed)
    table = common.Table(name, data, rate=rate, pack="oneshot",
                         meta=_meta(model.__name__.rsplit(".", 1)[-1], params, seed, licence))
    note = common.NoteSpec(table=name, level=level, gate_ms=gate_ms, release_ms=20.0, filter=note_filter)
    return common.Voice(tables=[table], notes=[note], reference=ref)


# ---- rim ------------------------------------------------------------------------------------------------------------

R1_PARAMS = {"kind": "crack", "modes": [[1700.0, 2.5, 0.0], [455.0, 4.0, -2.0]], "click_db": -6.0, "click_ms": 0.4,
             "hp_hz": 500.0, "drive": 2.0, "length_ms": 35.0}
R2_PARAMS = {"kind": "ping", "res": [[455.0, 8.0, -3.0], [1700.0, 20.0, 0.0]], "pulse_ms": 0.3, "jitter": 0.1,
             "vca_tau_ms": 6.0, "hp_hz": 600.0, "drive": 1.5, "length_ms": 40.0}


def build_r1():
    return _oneshot("rim_crack", rim, R1_PARAMS, 0, ORIGINAL, common.BOX_RATE, 0.7, 100.0)


def build_r2():
    return _oneshot("rim_ping", rim, R2_PARAMS, 0, ORIGINAL, common.MODEL_RATE, 0.7, 100.0)


# ---- clave ----------------------------------------------------------------------------------------------------------

# 60 ms in the design; 70 ms here so the 9 ms tau reaches -60 dB before the end (-63 dB at 66 ms).
CL1_PARAMS = {"kind": "modes", "modes": [[2500.0, 9.0, 0.0], [6900.0, 3.0, -12.0]], "onset_ms": 0.3,
              "length_ms": 70.0}
CL2_PARAMS = {"kind": "bar", "preset": "wood1", "f": 2500.0, "tau_scale": 1.5, "gains": [1.0, 0.5, 0.25, 0.1],
              "direct": 0.1, "mallet_ms": 0.5, "length_ms": 80.0}


def build_cl1():
    return _oneshot("clave_tock", modalbar, CL1_PARAMS, 0, ORIGINAL, common.BOX_RATE, 0.75, 180.0)


def build_cl2():
    return _oneshot("clave_wood", modalbar, CL2_PARAMS, 0, modalbar.LICENCE, common.MODEL_RATE, 0.75, 200.0)


# ---- cowbell --------------------------------------------------------------------------------------------------------

CB1_T60 = 450.0
CB1_TABLE = {"osc": "additive", "level2_db": 1.5, "bl_hz": 10500.0, "bp_hz": None, "first_db": -12.04,
             "tau1_ms": 6.0, "hold_ms": 20.0, "tau2_ms": None, "halo_db": None, "drive": None, "length_ms": 250.0}
CB1_FILTER = {"mode": "BAND_PASS", "hz": 2640.0, "q": 1.4}


def build_cb1():
    """Head+loop at the box rate: 20 ms head with the first slope, then one 0.1 s cycle; live BAND_PASS and an
    exponential amp LFO for the second slope. Reference: the same recipe at 48 kHz with the filter and tail applied."""
    data = cowbell.render({**CB1_TABLE, "rate": common.BOX_RATE})
    ref_params = {**CB1_TABLE, "bp_hz": CB1_FILTER["hz"], "bp_q": CB1_FILTER["q"], "tau2_ms": CB1_T60 / T60_PER_TAU,
                  "length_ms": 500.0}
    ref = cowbell.render({**ref_params, "rate": common.MODEL_RATE})
    table = common.Table("cowbell_tone", data, rate=common.BOX_RATE, pack="headloop", head_ms=20.0,
                         loop_hz=cowbell.LOOP_HZ, xfade_ms=5.0, meta=_meta("cowbell", CB1_TABLE, 0, ORIGINAL))
    gate_ms = 2.0 * CB1_T60
    note = common.NoteSpec(table="cowbell_tone", level=0.6, gate_ms=gate_ms, release_ms=20.0, filter=dict(CB1_FILTER),
                           amp=common.amp_lfo(common.exp_tail(0.0, CB1_T60), CB1_T60, gate_ms))
    return common.Voice(tables=[table], notes=[note], reference=ref)


CB2_TAU2 = 90.0
CB2_BANDS = {"a": (860.0, 1.5), "b": (2640.0, 1.4)}


def cb2_params(band: str) -> dict:
    hz, q = CB2_BANDS[band]
    return {"osc": "blep", "duty": 0.4798, "bp_hz": hz, "bp_q": q, "first_db": -12.0, "tau1_ms": 6.0,
            "tau2_ms": CB2_TAU2, "halo_db": -30.0, "halo_ms": 10.0, "drive": 1.5, "length_ms": 600.0}


def build_cb2(band: str):
    """Head+loop baked from the 48 kHz model: a 40 ms head (first slope and halo), then the 0.1 s cycle; the
    second slope (tau 90 ms) is an amp LFO. Reference: the full two-slope render."""
    ref_params = cb2_params(band)
    table_params = {**ref_params, "tau2_ms": None, "length_ms": 300.0}
    name = f"cowbell_{band}"
    data = cowbell.render(table_params)
    ref = cowbell.render(ref_params)
    table = common.Table(name, data, rate=common.MODEL_RATE, pack="headloop", head_ms=40.0, loop_hz=cowbell.LOOP_HZ,
                         xfade_ms=10.0, meta=_meta("cowbell", table_params, 0, ORIGINAL))
    t60 = CB2_TAU2 * T60_PER_TAU
    gate_ms = 2.0 * t60
    note = common.NoteSpec(table=name, level=0.6, gate_ms=gate_ms, release_ms=20.0,
                           amp=common.amp_lfo(common.exp_tail(0.0, t60), t60, gate_ms))
    return common.Voice(tables=[table], notes=[note], reference=ref)


OPTIONS = [
    common.Option("R2", "rim", "pinged rim", "B", build_r2, licence=ORIGINAL,
                  summary="Two pinged resonators (455 and 1,700 Hz) through a fast VCA, high-pass and soft clip."),
    common.Option("R1", "rim", "crack rim", "A", build_r1, licence=ORIGINAL,
                  summary="A 35 ms one-shot of two damped sines and a click, rendered at the box rate."),
    common.Option("CL2", "clave", "wooden clave", "B", build_cl2, licence=modalbar.LICENCE,
                  summary="Modal bar with the wood preset at 2.5 kHz, longer decays and a hard mallet."),
    common.Option("CL1", "clave", "two-mode clave", "A", build_cl1, licence=ORIGINAL,
                  summary="A 2.5 kHz tock with a free bar's second mode, rendered at the box rate."),
    common.Option("CB2a", "cowbell", "cowbell, low band", "B", lambda: build_cb2("a"), licence=ORIGINAL,
                  summary="Two polyBLEP pulses through an 860 Hz band, two-slope decay, head plus loop."),
    common.Option("CB2b", "cowbell", "cowbell, bright band", "B", lambda: build_cb2("b"), licence=ORIGINAL,
                  summary="Two polyBLEP pulses through a 2.64 kHz band, two-slope decay, head plus loop."),
    common.Option("CB1", "cowbell", "two-tone cowbell", "A", build_cb1, licence=ORIGINAL,
                  summary="Band-limited squares as an exact 0.1 s loop with a live band-pass and LFO tail."),
]
