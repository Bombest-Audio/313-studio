# Python/numpy port of AnalogBassDrum from pichenettes/eurorack, plaits/dsp/drums/analog_bass_drum.h.
#
# Copyright 2016 Emilie Gillet.
#
# Author: Emilie Gillet (emilie.o.gillet@gmail.com)
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
#
# See http://creativecommons.org/licenses/MIT/ for more information.
"""Pinged-resonator kick: a shaped 1 ms trigger rings a TPT band-pass that is retuned every sample.

Only the triggered (sustain = false) path is ported. The resonator's frequency moves every sample (attack FM and
self FM), so this one runs as a plain per-sample loop.

params (defaults are the research design K2):
  f0_hz 50, tone 0.35, decay 0.55, attack_fm 1.0, self_fm 0.25, accent 0.8,
  length_s 1.2, drive_db None (optional SoftLimit with this much pre-gain), peak_db -1.0
seed is accepted for the shared interface; this model has no noise.
"""
from __future__ import annotations

import math

import numpy as np

from drumlab import common
from drumlab.models import stmlib

DEFAULTS = {"f0_hz": 50.0, "tone": 0.35, "decay": 0.55, "attack_fm": 1.0, "self_fm": 0.25, "accent": 0.8,
            "length_s": 1.2, "drive_db": None, "peak_db": -1.0}


def _diode(x: float) -> float:
    if x >= 0.0:
        return x
    x *= 2.0
    return 0.7 * x / (1.0 + abs(x))


def raw(p: dict, sr: int = common.MODEL_RATE) -> np.ndarray:
    """The model's output before any normalisation."""
    n = int(round(p["length_s"] * sr))
    f0 = p["f0_hz"] / sr
    tone, decay, accent = p["tone"], p["decay"], p["accent"]
    attack_fm_amount, self_fm_amount = p["attack_fm"], p["self_fm"]

    k_trigger = int(1.0e-3 * sr)
    k_fm = int(6.0e-3 * sr)
    pulse_decay = 1.0 - 1.0 / (0.2e-3 * sr)
    pulse_filter = 1.0 / (0.1e-3 * sr)
    retrig_decay = 1.0 - 1.0 / (0.05 * sr)

    scale = 0.001 / f0
    q = 1500.0 * stmlib.semitones_to_ratio(decay * 80.0)
    tone_f = min(4.0 * f0 * stmlib.semitones_to_ratio(tone * 108.0), 1.0)
    exciter_leak = 0.08 * (tone + 0.25)

    # trigger
    pulse_remaining, fm_remaining = k_trigger, k_fm
    pulse_height = 3.0 + 7.0 * accent
    pulse_state = pulse_lp = fm_pulse_lp = retrig = lp_out = tone_lp = 0.0
    svf = stmlib.Svf()
    tan = stmlib.tan_approx

    out = np.empty(n)
    for i in range(n):
        if pulse_remaining:
            pulse_remaining -= 1
            pulse = pulse_height if pulse_remaining else pulse_height - 1.0
            pulse_state = pulse
        else:
            pulse_state *= pulse_decay
            pulse = pulse_state
        pulse_lp += pulse_filter * (pulse - pulse_lp)
        pulse = _diode((pulse - pulse_lp) + pulse * 0.044)

        fm_pulse = 0.0
        if fm_remaining:
            fm_remaining -= 1
            fm_pulse = 1.0
            retrig = 0.0 if fm_remaining else -0.8
        else:
            retrig *= retrig_decay
        fm_pulse_lp += pulse_filter * (fm_pulse - fm_pulse_lp)

        punch = 0.7 + _diode(10.0 * lp_out - 1.0)
        f = f0 * (1.0 + fm_pulse_lp * 1.7 * attack_fm_amount + punch * 0.08 * self_fm_amount)
        f = 0.0 if f < 0.0 else 0.4 if f > 0.4 else f

        # Svf.set_f_q<FREQUENCY_DIRTY>(f, 1 + q f), then Process<BAND_PASS, LOW_PASS>, inlined for speed
        g = tan(f, stmlib.FREQUENCY_DIRTY)
        r = 1.0 / (1.0 + q * f)
        h = 1.0 / (1.0 + r * g + g * g)
        x = (pulse - retrig * 0.2) * scale
        hp = (x - r * svf.s1 - g * svf.s1 - svf.s2) * h
        bp = g * hp + svf.s1
        svf.s1 = g * hp + bp
        lp = g * bp + svf.s2
        svf.s2 = g * bp + lp
        lp_out = lp

        tone_lp += tone_f * (pulse * exciter_leak + bp - tone_lp)
        out[i] = tone_lp
    return out


def tail_tau_s(params: dict | None = None, sr: int = common.MODEL_RATE) -> float:
    """The resonator's decay time constant: Q = 1 + q f gives a bandwidth of about 1/q, so tau = q / (pi sr)."""
    p = {**DEFAULTS, **(params or {})}
    q = 1500.0 * stmlib.semitones_to_ratio(p["decay"] * 80.0)
    return q / (math.pi * sr)


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    p = {**DEFAULTS, **(params or {})}
    y = raw(p)
    peak = float(np.max(np.abs(y)))
    if peak > 0:
        y = y / peak
    if p.get("drive_db") is not None:
        y = stmlib.soft_limit(y * common.undb(p["drive_db"]))
        y = y / float(np.max(np.abs(y)))
    return y * common.undb(p["peak_db"])
