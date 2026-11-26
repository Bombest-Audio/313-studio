"""Tier B options baked from the MIT drum model ports in models/plaits_*.py: K2 kick, S2 snare, HC2 closed hat.

Each Option bakes one table from a 48 kHz render and plays it with one note. A baked table must not be reshaped
by the box's linear gate, so every note pairs the gate with an amp LFO that divides it back out (common.amp_lfo).
Voice.reference is the full 48 kHz render, for A/B against the box.
"""
from __future__ import annotations

from drumlab import common
from drumlab.models import plaits_bd, plaits_hh, plaits_sd

LICENCE = "MIT port of Plaits (c) Emilie Gillet"
# synthio clamps Note.amplitude at 1, so a curve held at full scale can only cancel the gate's ramp below level 1:
# at 0.8 the gate needs 5x the held length (common.fit_gate).
LEVEL = 0.8

# K2: research design values. The tail rings at f0 * (1 + 0.08 * self_fm * punch_rest), where punch_rest =
# 0.7 + diode(-1) = 0.7 - 1.4 / 3 at rest, so f0 is lowered by that factor to land the tail on exactly 50 Hz,
# which the head+loop table loops as one exact cycle (L = 22050 / 50 = 441 samples at the box rate).
K2_LOOP_HZ = 50.0
K2_HEAD_SAMPLES = 3072                      # at BOX_RATE: 139.3 ms
K2_PARAMS = {"tone": 0.35, "decay": 0.55, "attack_fm": 1.0, "self_fm": 0.25, "accent": 0.8, "length_s": 1.2}
K2_PARAMS["f0_hz"] = K2_LOOP_HZ / (1.0 + 0.08 * K2_PARAMS["self_fm"] * (0.7 - 1.4 / 3.0))

S2_PARAMS = {"f0_hz": 190.0, "tone": 0.45, "decay": 0.35, "snappy": 0.6, "accent": 0.8, "length_s": 0.35}

# HC2: 2 f0 = 414 Hz feeds the six squares.
HC2_PARAMS = {"f0_hz": 207.0, "tone": 0.85, "decay": 0.25, "noisiness": 0.3, "accent": 0.7, "length_s": 0.2}


def _oneshot_note(table: str, length_ms: float, **kw) -> common.NoteSpec:
    """Play a baked one-shot as rendered: the amp LFO cancels the gate's linear ramp over the sound's length."""
    gate_ms = common.fit_gate(common.flat(1.0), length_ms, LEVEL)
    amp = common.amp_lfo(common.flat(1.0), length_ms, gate_ms)
    return common.NoteSpec(table=table, level=LEVEL, amp=amp, gate_ms=gate_ms, **kw)


def build_k2() -> common.Voice:
    y = plaits_bd.render(K2_PARAMS)
    head_ms = 1000.0 * K2_HEAD_SAMPLES / common.BOX_RATE
    t60_ms = 1000.0 * 3.0 * 2.302585093 * plaits_bd.tail_tau_s(K2_PARAMS)   # 6.91 tau
    duration_ms = head_ms + t60_ms
    curve = common.exp_tail(head_ms, t60_ms)
    gate_ms = common.fit_gate(curve, duration_ms, LEVEL)
    table = common.Table("kick_boom", y, rate=common.MODEL_RATE, pack="headloop", head_ms=head_ms,
                         loop_hz=K2_LOOP_HZ, peak_db=-1.0,
                         meta={"model": "plaits_bd", "params": dict(K2_PARAMS), "seed": 0, "licence": LICENCE,
                               "tail_t60_ms": t60_ms})
    note = common.NoteSpec(table="kick_boom", ratio=1.0, level=LEVEL,
                           amp=common.amp_lfo(curve, duration_ms, gate_ms), gate_ms=gate_ms)
    return common.Voice(tables=[table], notes=[note], reference=y)


def build_s2() -> common.Voice:
    y = plaits_sd.render(S2_PARAMS, seed=0)
    length_ms = 1000.0 * S2_PARAMS["length_s"]
    table = common.Table("snare_shell", y, rate=common.MODEL_RATE, pack="oneshot", peak_db=-1.0,
                         meta={"model": "plaits_sd", "params": dict(S2_PARAMS), "seed": 0, "licence": LICENCE})
    return common.Voice(tables=[table], notes=[_oneshot_note("snare_shell", length_ms)], reference=y)


def build_hc2() -> common.Voice:
    y = plaits_hh.render(HC2_PARAMS, seed=0)
    length_ms = 1000.0 * HC2_PARAMS["length_s"]
    table = common.Table("hat_six_square", y, rate=common.MODEL_RATE, pack="oneshot", peak_db=-1.0,
                         meta={"model": "plaits_hh", "params": dict(HC2_PARAMS), "seed": 0, "licence": LICENCE})
    return common.Voice(tables=[table], notes=[_oneshot_note("hat_six_square", length_ms)], reference=y)


OPTIONS = [
    common.Option(
        id="K2", drum="kick", name="resonator boom kick", tier="B", build=build_k2, licence=LICENCE,
        summary="A shaped 1 ms click pings a high-Q band-pass at 50 Hz whose pitch follows its own level, with "
                "a 6 ms attack sweep. Baked as a 139 ms head plus one exact 50 Hz cycle that the amp LFO decays "
                "(T60 about 0.87 s)."),
    common.Option(
        id="S2", drum="snare", name="five-mode shell snare", tier="B", build=build_s2, licence=LICENCE,
        summary="Five pinged band-pass modes at 190 Hz x 1, 2, 3.18, 4.16, 5.62, soft-clipped, plus half-wave "
                "rectified wire noise band-passed near 3 kHz. Baked as a 350 ms one-shot."),
    common.Option(
        id="HC2", drum="hat_closed", name="six-square closed hat", tier="B", build=build_hc2, choke="hats",
        licence=LICENCE,
        summary="Six square waves from 414 Hz (ratios 1 to 2.536) through a resonant band-pass near 5.1 kHz, "
                "a little clocked noise, an asymmetric VCA and a matching high-pass. Baked as a 200 ms one-shot."),
]
