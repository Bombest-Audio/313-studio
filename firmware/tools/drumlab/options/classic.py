"""Tier-A classic kit: K1 deep kick, S1 two-tone snare, SH1 maracas (research design, with the verifier's fixes).

Every voice here is a live synthio recipe: small tables at BOX_RATE (or the BUILTINS) played by 1-3 notes, with the
level driven by an amp LFO or carried by an envelope table. Voice.reference is the ideal 48 kHz render to A/B against.

Verifier fixes applied (docs/research/drum-synthesis-2026-11-26.json, result.verify):
- Every note frees itself: NoteSpec.gate_ms is a sustain-0 decay that outlasts the curve (common.gate / amp_lfo).
- Fresh notes switch on at the first zero crossing, so the sine cycles cross zero at index LEAD_ZEROS: the first
  reads land on a crossing instead of losing the first half cycle at a stale gain.
- The snare wires and the maracas are an envelope ONE-SHOT times free-running ring noise, not noise under a
  block-stepped amp LFO, so their decay is sample-accurate and every hit gets new noise.
- Noise main waveforms are 4+ samples and the ring step stays under half the main table, so the ring is never skipped.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common
from drumlab.models import kick_sweep, phisem

T60_PER_TAU = 3.0 * math.log(10.0)    # 6.908: an e^(-t/tau) decay reaches -60 dB at this many tau


def ring_hz(step: float, table: str = "noise_a") -> float:
    """Ring frequency that reads `table` at `step` samples per output sample."""
    return step * common.BOX_RATE / len(common.BUILTINS[table].data)


def sine_cycle(hz: float, drive: float = 0.0) -> tuple[np.ndarray, float]:
    """One whole cycle at BOX_RATE for a 'loop' table, and the exact pitch it plays at ratio 1.

    The cycle is rotated so it rises through zero at index LEAD_ZEROS. Index 0 is never read on a fresh press, and a
    note's gain only switches in at a zero crossing, so this puts the first crossing in the first few reads."""
    n = int(round(common.BOX_RATE / hz))
    m = np.arange(n)
    x = kick_sweep.shaper(np.sin(2.0 * np.pi * (m - common.LEAD_ZEROS) / n), drive)
    return x, common.BOX_RATE / n


def exp_amp(t60_ms: float, level: float, hold_ms: float = 0.0) -> tuple[dict, float]:
    """An amp LFO for an exponential decay to -60 dB at hold_ms + t60_ms, and the shortest gate (from 1.05x) that
    outlasts it without the compensation passing 1 at `level`. The level itself goes on NoteSpec.level only."""
    dur = hold_ms + t60_ms
    curve = common.exp_tail(hold_ms, t60_ms)
    gate_ms = common.fit_gate(curve, dur, level)
    return common.amp_lfo(curve, dur, gate_ms), gate_ms


def raised_cos_fade(x: np.ndarray, n_fade: int) -> np.ndarray:
    n_fade = min(len(x), n_fade)
    if n_fade > 1:
        x[len(x) - n_fade:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(n_fade) / (n_fade - 1)))
    return x


# ---- K1 deep kick ------------------------------------------------------------------------------------------------

K1 = {"pitch_hz": 49.0, "sweep_oct": 1.6, "sweep_ms": 12.0, "drive": 2.0, "t60_ms": 700.0,
      "click_db": -14.0, "click_ms": 1.5, "click_lp_hz": 5000.0, "level": 0.85, "click_level_db": -20.0}


def build_k1() -> common.Voice:
    p = K1
    cycle, hz = sine_cycle(p["pitch_hz"], p["drive"])
    table = common.Table("k1_body", cycle, rate=common.BOX_RATE, pack="loop", peak_db=None,
                         meta={"model": "sine_cycle", "params": {"hz": hz, "drive": p["drive"]}, "licence": "original"})
    amp, gate_ms = exp_amp(p["t60_ms"], p["level"])
    body = common.NoteSpec(table="k1_body", ratio=1.0, level=p["level"], amp=amp,
                           bend=common.drop_lfo(p["sweep_oct"], p["sweep_ms"]), gate_ms=gate_ms, release_ms=20.0)
    # The click: ring noise for about one control block (a 12 ms sustain-0 gate), low-passed. synthio cannot shape a
    # 1.5 ms burst live, so this is a quiet, short tick rather than the reference's exact burst.
    click = common.ring_noise_note(level=common.undb(p["click_level_db"]), gate_ms=12.0, release_ms=5.0,
                                   filter={"mode": "LOW_PASS", "hz": p["click_lp_hz"], "q": 0.707})
    ref = kick_sweep.render({k: p[k] for k in kick_sweep.DEFAULTS if k in p} | {"pitch_hz": hz}, seed=0)
    return common.Voice(tables=[table], notes=[body, click], reference=ref)


# ---- S1 two-tone snare -------------------------------------------------------------------------------------------

S1 = {"pitch_hz": 185.0, "mode2_ratio": 1.84, "mode2_db": -5.0, "tau1_ms": 45.0, "tau2_ms": 28.0,
      "flick_oct": 0.3, "flick_ms": 6.0, "body_level": 0.75,
      "wire_hold_ms": 23.0, "wire_t60_ms": 260.0, "wire_level": 0.8, "wire_hp_hz": 1800.0, "wire_q": 0.7,
      "wire_step": 1.414}


def wire_envelope(rate: int, hold_ms: float, t60_ms: float, fade_ms: float = 5.0) -> np.ndarray:
    """Unipolar: 1.0 for hold_ms, then exponential to -60 dB at hold_ms + t60_ms, then a short fade to 0."""
    n = int(round((hold_ms + t60_ms + fade_ms) * rate / 1000.0))
    t_ms = np.arange(n) * 1000.0 / rate
    env = np.where(t_ms <= hold_ms, 1.0, 10.0 ** (-3.0 * (t_ms - hold_ms) / t60_ms))
    return raised_cos_fade(env, int(round(fade_ms * rate / 1000.0)))


def render_s1_reference(p: dict = S1, seed: int = 0) -> np.ndarray:
    """The ideal S1 at MODEL_RATE: two decaying modes (the first with its pitch flick), soft-clipped, plus
    high-passed white noise under the wire envelope. Peak -1 dBFS."""
    fs = common.MODEL_RATE
    t60_1 = T60_PER_TAU * p["tau1_ms"]
    t60_2 = T60_PER_TAU * p["tau2_ms"]
    wire_ms = p["wire_hold_ms"] + p["wire_t60_ms"]
    n = int(round((max(t60_1, t60_2, wire_ms) + 20.0) * fs / 1000.0))
    t = np.arange(n) / fs
    f1 = kick_sweep.sweep_hz(t, p["pitch_hz"], p["flick_oct"], p["flick_ms"])
    ph1 = 2.0 * np.pi * (np.cumsum(f1) - f1[0]) / fs
    body = np.sin(ph1) * np.exp(-t * 1000.0 / p["tau1_ms"])
    body += common.undb(p["mode2_db"]) * np.sin(2.0 * np.pi * p["mode2_ratio"] * p["pitch_hz"] * t) \
        * np.exp(-t * 1000.0 / p["tau2_ms"])
    body = np.tanh(1.5 * body) / np.tanh(1.5)
    rng = np.random.default_rng(seed)
    noise = rng.uniform(-1.0, 1.0, n)
    sos = signal.butter(2, p["wire_hp_hz"], btype="high", fs=fs, output="sos")
    noise = signal.sosfilt(sos, noise)
    noise /= max(np.max(np.abs(noise)), 1e-12)
    env = np.zeros(n)
    w = wire_envelope(fs, p["wire_hold_ms"], p["wire_t60_ms"])
    env[: min(n, len(w))] = w[: min(n, len(w))]
    out = p["body_level"] * body + p["wire_level"] * noise * env
    out = raised_cos_fade(out, int(round(0.010 * fs)))
    return out * (common.undb(-1.0) / np.max(np.abs(out)))


def build_s1() -> common.Voice:
    p = S1
    cycle, hz = sine_cycle(p["pitch_hz"])
    body_table = common.Table("s1_body", cycle, rate=common.BOX_RATE, pack="loop", peak_db=None,
                              meta={"model": "sine_cycle", "params": {"hz": hz}, "licence": "original"})
    env = wire_envelope(common.BOX_RATE, p["wire_hold_ms"], p["wire_t60_ms"])
    wire_table = common.Table("s1_wire_env", env, rate=common.BOX_RATE, pack="oneshot", peak_db=None,
                              meta={"model": "hold_exp_envelope", "licence": "original",
                                    "params": {"hold_ms": p["wire_hold_ms"], "t60_ms": p["wire_t60_ms"]}})
    amp1, gate1 = exp_amp(T60_PER_TAU * p["tau1_ms"], p["body_level"])
    lvl2 = p["body_level"] * common.undb(p["mode2_db"])
    amp2, gate2 = exp_amp(T60_PER_TAU * p["tau2_ms"], lvl2)
    mode1 = common.NoteSpec(table="s1_body", ratio=1.0, level=p["body_level"], amp=amp1,
                            bend=common.drop_lfo(p["flick_oct"], p["flick_ms"]), gate_ms=gate1)
    mode2 = common.NoteSpec(table="s1_body", ratio=p["mode2_ratio"], level=lvl2, amp=amp2, gate_ms=gate2)
    env_ms = 1000.0 * len(env) / common.BOX_RATE
    wires = common.NoteSpec(table="s1_wire_env", level=p["wire_level"], gate_ms=env_ms + 20.0,
                            filter={"mode": "HIGH_PASS", "hz": p["wire_hp_hz"], "q": p["wire_q"]},
                            ring={"table": "noise_a", "hz": ring_hz(p["wire_step"])})
    return common.Voice(tables=[body_table, wire_table], notes=[mode1, mode2, wires],
                        reference=render_s1_reference(p, seed=0))


# ---- SH1 maracas -------------------------------------------------------------------------------------------------

SH1 = {"rise_ms": 12.0, "tau_ms": 18.0, "back_ms": 55.0, "back_db": -8.0, "band_hz": 6500.0, "band_q": 1.2,
       "level": 0.9, "ring_step": 1.618}


def shaker_envelope(rate: int, rise_ms: float, tau_ms: float, back_ms: float | None, back_db: float,
                    fade_ms: float = 5.0) -> np.ndarray:
    """Unipolar, peak 1: a raised-cosine rise, then e^(-t/tau); optionally a back-stroke hump (same shape) starting
    back_ms - rise_ms in, so it peaks at back_ms. Runs until the last hump is at -60 dB, then fades to 0."""
    last_peak = back_ms if back_ms is not None else rise_ms
    n = int(round((last_peak + T60_PER_TAU * tau_ms + fade_ms) * rate / 1000.0))
    t_ms = np.arange(n) * 1000.0 / rate

    def hump(start_ms):
        u = t_ms - start_ms
        rise = 0.5 * (1.0 - np.cos(np.pi * np.clip(u / rise_ms, 0.0, 1.0)))
        tail = np.exp(-np.maximum(u - rise_ms, 0.0) / tau_ms)
        return np.where(u < 0, 0.0, np.where(u < rise_ms, rise, tail))

    env = hump(0.0)
    if back_ms is not None:
        env = env + common.undb(back_db) * hump(back_ms - rise_ms)
    env /= np.max(env)
    return raised_cos_fade(env, int(round(fade_ms * rate / 1000.0)))


def build_sh1() -> common.Voice:
    p = SH1
    env = shaker_envelope(common.BOX_RATE, p["rise_ms"], p["tau_ms"], p["back_ms"], p["back_db"])
    table = common.Table("sh1_env", env, rate=common.BOX_RATE, pack="oneshot", peak_db=None,
                         meta={"model": "shaker_envelope", "licence": "original",
                               "params": {k: p[k] for k in ("rise_ms", "tau_ms", "back_ms", "back_db")}})
    env_ms = 1000.0 * len(env) / common.BOX_RATE
    note = common.NoteSpec(table="sh1_env", level=p["level"], gate_ms=max(300.0, env_ms + 20.0),
                           filter={"mode": "BAND_PASS", "hz": p["band_hz"], "q": p["band_q"]},
                           ring={"table": "noise_a", "hz": ring_hz(p["ring_step"])})
    return common.Voice(tables=[table], notes=[note], reference=phisem.render({"preset": "maraca"}, seed=0))


STK_LICENCE = "STK (c) Perry Cook and Gary Scavone, notice in CREDITS"

OPTIONS = [
    common.Option(id="K1", drum="kick", name="deep kick", tier="A", build=build_k1, licence="original",
                  summary="Live sine body at 49 Hz that drops from about 148 Hz, an exponential 700 ms tail and a "
                          "short noise tick. Reference: sine kick with a sample-exact sweep and click."),
    common.Option(id="S1", drum="snare", name="two-tone snare", tier="A", build=build_s1, licence="original",
                  summary="Two live sine modes at 185 and 341 Hz with a pitch flick, plus high-passed wire noise "
                          "under a hold-then-decay envelope table (260 ms)."),
    common.Option(id="SH1", drum="maracas", name="maracas", tier="A", build=build_sh1, licence=STK_LICENCE,
                  summary="Swelling envelope table with a back stroke, times free-running noise, through a 6.5 kHz "
                          "band. Reference: a physically modelled maraca of 25 colliding beans."),
]
