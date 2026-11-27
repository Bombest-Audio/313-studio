"""Toms and congas from the circular-membrane models (research options T1, T2 and CG1).

T2  tier B   modal membrane with tension glide, baked as a 120 ms head that loops one exact cycle of f01, then a
             live exponential tail (flat amplitude LFO to 120 ms, then tau01).
T1  tier A   live sine tom: one exact sine cycle as a loop table, a drop_lfo flick, an exponential amplitude LFO,
             mode (1,1) as a second note on the same table, and a short low-passed ring-noise click.
CG1 tier B   conga hits baked as ONE-SHOTs at their own pitch (no drop-sample transposition), played flat.

Verifier notes applied: every live tail uses a sustain-0 gate so the note frees its channel; T1 keeps its bend to the
short flick (there is no head for it to smear); baked tables start with LEAD_ZEROS (bake adds them); CG1 renders one
table per conga at its own pitch rather than transposing a shared one, at 4,410 samples each.
"""
from __future__ import annotations

import numpy as np

from drumlab import common
from drumlab.common import NoteSpec, Option, Table, Voice
from drumlab.models import membrane

LICENCE = "original"
LEVEL = 0.8

TOMS = {   # drum: (f01 Hz, T60 ms, label)
    "tom_low": (90.0, 450.0, "low"),
    "tom_mid": (130.0, 380.0, "mid"),
    "tom_high": (175.0, 320.0, "high"),
}
CONGAS = {   # drum: (f Hz, T60 ms, label)
    "conga_low": (175.0, 240.0, "low"),
    "conga_mid": (260.0, 220.0, "mid"),
    "conga_high": (350.0, 200.0, "high"),
}
T2_HEAD_MS = 120.0
CG1_LENGTH_MS = 200.0


def exact_loop(f: float) -> tuple[int, float]:
    """The one-cycle loop length at BOX_RATE closest to f, and the pitch it plays at 1:1."""
    n = int(round(common.BOX_RATE / f))
    return n, common.BOX_RATE / n


def safe_gate(curve, duration_ms: float, level: float = 1.0) -> float:
    """The shortest gate (from 1.2x the curve) for which the compensated amp LFO times `level` stays under synthio's
    amplitude clamp of 1 (common.fit_gate)."""
    return common.fit_gate(curve, duration_ms, level, k_min=1.2)


def _amp(curve, duration_ms: float, level: float = 1.0) -> tuple[dict, float]:
    """(amp LFO, gate). `level` sizes the gate only: the note carries it as NoteSpec.level, so it is applied once."""
    g = safe_gate(curve, duration_ms, level)
    return common.amp_lfo(curve, duration_ms, g), g


# ---- T2: modal membrane, tier B ------------------------------------------------------------------------------------

def t2_params(drum: str) -> dict:
    f, t60, _ = TOMS[drum]
    return {"kind": "membrane", "f01": exact_loop(f)[1], "t60_ms": t60, "beta": 0.07, "n_modes": 8, "strike": 0.35,
            "force_ms": 2.0, "stick_db": -18.0, "length_ms": t60 + 30.0}


def build_t2(drum: str) -> Voice:
    p = t2_params(drum)
    seed = 0
    ref = membrane.render(p, seed)
    f01 = p["f01"]
    name = f"{drum}_t2"
    table = Table(name, ref, pack="headloop", head_ms=T2_HEAD_MS, loop_hz=f01, xfade_ms=20.0,
                  meta={"model": "membrane", "params": p, "seed": seed, "licence": LICENCE})
    dur = T2_HEAD_MS + p["t60_ms"]
    amp, g = _amp(common.exp_tail(T2_HEAD_MS, p["t60_ms"]), dur, LEVEL)
    note = NoteSpec(table=name, ratio=1.0, level=LEVEL, amp=amp, gate_ms=g, release_ms=20.0)
    return Voice(tables=[table], notes=[note], reference=ref)


# ---- T1: live sine tom, tier A -------------------------------------------------------------------------------------

T1_FLICK_OCT = 0.35
T1_FLICK_MS = 15.0
T1_MODE2 = 1.593
T1_MODE2_DB = -8.0
T1_MODE2_TAU_MS = 30.0
T1_CLICK_DB = -16.0


def t1_params(drum: str) -> dict:
    f, t60, _ = TOMS[drum]
    return {"kind": "sine_tom", "f": exact_loop(f)[1], "t60_ms": t60, "flick_oct": T1_FLICK_OCT,
            "flick_ms": T1_FLICK_MS, "mode2_ratio": T1_MODE2, "mode2_db": T1_MODE2_DB,
            "mode2_tau_ms": T1_MODE2_TAU_MS, "click_db": T1_CLICK_DB, "click_ms": 1.0, "click_lp": 4000.0}


def build_t1(drum: str) -> Voice:
    p = t1_params(drum)
    n, _ = exact_loop(TOMS[drum][0])
    name = f"sine_{n}"
    table = Table(name, np.sin(2.0 * np.pi * np.arange(n) / n), rate=common.BOX_RATE, pack="loop", peak_db=None,
                  meta={"model": "sine", "cycle": n, "licence": LICENCE})
    bend = common.drop_lfo(T1_FLICK_OCT, T1_FLICK_MS)
    amp, g = _amp(common.exp_tail(0.0, p["t60_ms"]), p["t60_ms"], LEVEL)
    m2_t60 = T1_MODE2_TAU_MS * membrane.T60_PER_TAU
    m2_level = LEVEL * common.undb(T1_MODE2_DB)
    amp2, g2 = _amp(common.exp_tail(0.0, m2_t60), m2_t60, m2_level)
    notes = [
        NoteSpec(table=name, ratio=1.0, level=LEVEL, amp=amp, bend=bend, gate_ms=g),
        NoteSpec(table=name, ratio=T1_MODE2, level=m2_level, amp=amp2, bend=bend, gate_ms=g2),
        # the stick: one control block of white noise, low-passed. The box cannot make it shorter than 11.6 ms,
        # so it plays quieter than the reference's 1 ms click.
        common.ring_noise_note(level=LEVEL * common.undb(T1_CLICK_DB - 6.0), gate_ms=12.0, release_ms=5.0,
                               filter={"mode": "LOW_PASS", "hz": 4000.0, "q": 0.707}),
    ]
    return Voice(tables=[table], notes=notes, reference=membrane.render(p, 0))


# ---- CG1: baked conga one-shots, tier B ----------------------------------------------------------------------------

def cg1_params(drum: str) -> dict:
    f, t60, _ = CONGAS[drum]
    return {"kind": "conga", "f": f, "t60_ms": t60, "flick_oct": 0.2, "flick_ms": 6.0, "mode2_ratio": 1.59,
            "mode2_db": -10.0, "mode2_tau_ms": 18.0, "slap": 0.3, "slap_db": -10.0, "slap_ms": 3.0,
            "slap_hz": 3000.0, "slap_q": 1.0, "length_ms": CG1_LENGTH_MS, "fade_ms": 20.0}


def build_cg1(drum: str) -> Voice:
    p = cg1_params(drum)
    seed = 0
    ref = membrane.render(p, seed)
    name = f"{drum}_cg1"
    table = Table(name, ref, pack="oneshot", meta={"model": "membrane", "params": p, "seed": seed,
                                                    "licence": LICENCE})
    # flat amplitude LFO cancels the gate's linear decay, so the baked decay plays as rendered
    amp, g = _amp(common.flat(1.0), CG1_LENGTH_MS, LEVEL)
    note = NoteSpec(table=name, ratio=1.0, level=LEVEL, amp=amp, gate_ms=g, release_ms=20.0)
    return Voice(tables=[table], notes=[note], reference=ref)


def _bind(fn, drum):
    return lambda: fn(drum)


OPTIONS: list[Option] = []
for _drum, (_f, _t60, _label) in TOMS.items():
    OPTIONS.append(Option(
        id="T2", drum=_drum, name=f"modal {_label} tom", tier="B", build=_bind(build_t2, _drum), licence=LICENCE,
        summary=(f"Eight circular-membrane modes at {_f:g} Hz struck at 0.35 R, with a tension glide that starts "
                 f"about 58 cents sharp and a stick tick. Baked 120 ms head, then a live {_t60:g} ms tail.")))
    OPTIONS.append(Option(
        id="T1", drum=_drum, name=f"sine {_label} tom", tier="A", build=_bind(build_t1, _drum), licence=LICENCE,
        summary=(f"A live sine tom at {_f:g} Hz: a short pitch flick, a second membrane mode that fades fast, a "
                 f"noise tick and a {_t60:g} ms exponential tail. Tiny table, every part live.")))
for _drum, (_f, _t60, _label) in CONGAS.items():
    OPTIONS.append(Option(
        id="CG1", drum=_drum, name=f"{_label} conga", tier="B", build=_bind(build_cg1, _drum), licence=LICENCE,
        summary=(f"A conga hit at {_f:g} Hz baked whole as a 200 ms one-shot: a quick upward flick, a second mode "
                 f"and a soft noise slap, with a smooth {_t60:g} ms decay.")))
