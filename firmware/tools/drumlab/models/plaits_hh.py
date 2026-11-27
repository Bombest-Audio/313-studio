# Python/numpy port of HiHat<SquareNoise, SwingVCA, resonance = true, two_stage_envelope = false> from
# pichenettes/eurorack, plaits/dsp/drums/hi_hat.h.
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
"""Six-square metallic hat.

Six 32-bit phase accumulators run at 2 f0 x (1, 1.304, 1.466, 1.787, 1.932, 2.536); their top bits are summed.
That goes through a resonant band-pass, is crossfaded with clocked sample-and-hold noise, then through the
asymmetric "swing" VCA under a one-stage exponential envelope, then a high-pass at the same cutoff. Only the
triggered (sustain = false) path is ported. Everything is vectorised; filters use stmlib.Svf.process_block.

params (defaults are the research design HC2):
  f0_hz 207 (so 2 f0 = 414 Hz), tone 0.85, decay 0.25, noisiness 0.3, accent 0.7, length_s 0.2, peak_db -1.0
seed picks the noise sequence (seed 0 is the C++ default LCG state).
"""
from __future__ import annotations

import numpy as np

from drumlab import common
from drumlab.models import stmlib

DEFAULTS = {"f0_hz": 207.0, "tone": 0.85, "decay": 0.25, "noisiness": 0.3, "accent": 0.7, "length_s": 0.2,
            "peak_db": -1.0}
RATIOS = (1.0, 1.304, 1.466, 1.787, 1.932, 2.536)


def square_noise(f0: float, n: int) -> np.ndarray:
    """SquareNoise::Render(f0, ...): f0 in cycles per sample (the hat passes 2 f0)."""
    count = np.zeros(n)
    k = np.arange(1, n + 1, dtype=np.uint64)
    for r in RATIOS:
        f = min(f0 * r, 0.499)
        inc = np.uint64(int(f * 4294967296.0))
        phase = (k * inc) & np.uint64(0xFFFFFFFF)       # phase += increment before each read
        count += (phase >> np.uint64(31)).astype(np.float64)
    return 0.33 * count - 1.0


def swing_vca(s: np.ndarray, gain: np.ndarray) -> np.ndarray:
    s = s * np.where(s > 0.0, 4.0, 0.1)
    s = s / (1.0 + np.abs(s))
    return (s + 0.1) * gain


def raw(p: dict, seed: int = 0, sr: int = common.MODEL_RATE) -> np.ndarray:
    n = int(round(p["length_s"] * sr))
    f0 = p["f0_hz"] / sr
    tone, decay, noisiness, accent = p["tone"], p["decay"], p["noisiness"], p["accent"]

    envelope_decay = 1.0 - 0.003 * stmlib.semitones_to_ratio(-decay * 84.0)
    envelope_start = (1.5 + 0.5 * (1.0 - decay)) * (0.3 + 0.7 * accent)

    out = square_noise(2.0 * f0, n)
    cutoff = 150.0 / sr * stmlib.semitones_to_ratio(tone * 72.0)
    cutoff = stmlib.constrain(cutoff, 0.0, 16000.0 / sr)
    bp = stmlib.Svf()
    bp.set_f_q(cutoff, 3.0 + 3.0 * tone, stmlib.FREQUENCY_ACCURATE)
    out = bp.process_block(out, stmlib.BAND_PASS)

    # clocked noise: the clock adds noise_f each sample and draws a new value each time it wraps past 1
    noisiness *= noisiness
    noise_f = stmlib.constrain(f0 * (16.0 + 16.0 * (1.0 - noisiness)), 0.0, 0.5)
    clock = noise_f * np.arange(1, n + 1)
    draws = np.floor(clock + 1e-12).astype(np.int64)             # how many wraps so far, at each sample
    values = stmlib.Random(stmlib.seed_state(seed)).floats(int(draws[-1]) + 1) - 0.5
    held = np.where(draws > 0, values[np.maximum(draws - 1, 0)], 0.0)
    out = out + noisiness * (held - out)

    envelope = envelope_start * envelope_decay ** np.arange(1, n + 1)
    out = swing_vca(out, envelope)

    hpf = stmlib.Svf()
    hpf.set_f_q(cutoff, 0.5, stmlib.FREQUENCY_ACCURATE)
    return hpf.process_block(out, stmlib.HIGH_PASS)


def envelope_tau_s(params: dict | None = None, sr: int = common.MODEL_RATE) -> float:
    p = {**DEFAULTS, **(params or {})}
    d = 1.0 - 0.003 * stmlib.semitones_to_ratio(-p["decay"] * 84.0)
    return -1.0 / (sr * np.log(d))


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    p = {**DEFAULTS, **(params or {})}
    y = raw(p, seed)
    return y / float(np.max(np.abs(y))) * common.undb(p["peak_db"])
