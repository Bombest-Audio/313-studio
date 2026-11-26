# Python/numpy port of AnalogSnareDrum from pichenettes/eurorack, plaits/dsp/drums/analog_snare_drum.h.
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
"""Five-mode shell plus rectified wire noise.

A 1 ms trigger pings five TPT band-passes at 1, 2, 3.18, 4.16 and 5.62 x f0; their sum is soft-clipped. Half-wave
rectified LCG noise, under its own exponential envelope, goes through a band-pass at 16 x f0. Only the triggered
(sustain = false) path is ported. Every filter has constant coefficients here, so the filters run as whole-array
lfilter calls (stmlib.Svf.process_block), which match the per-sample loop.

params (defaults are the research design S2):
  f0_hz 190, tone 0.45, decay 0.35, snappy 0.6, accent 0.8, length_s 0.5, peak_db -1.0
seed picks the noise sequence (seed 0 is the C++ default LCG state).
"""
from __future__ import annotations

import numpy as np

from drumlab import common
from drumlab.models import stmlib

DEFAULTS = {"f0_hz": 190.0, "tone": 0.45, "decay": 0.35, "snappy": 0.6, "accent": 0.8, "length_s": 0.5,
            "peak_db": -1.0}
MODE_RATIOS = (1.00, 2.00, 3.18, 4.16, 5.62)


def parts(p: dict, seed: int = 0, sr: int = common.MODEL_RATE) -> dict:
    """The model's output and its two halves ('shell' after the (1 - snappy) mix, 'noise'), unnormalised."""
    n = int(round(p["length_s"] * sr))
    f0 = p["f0_hz"] / sr
    tone, decay, snappy, accent = p["tone"], p["decay"], p["snappy"], p["accent"]

    decay_xt = decay * (1.0 + decay * (decay - 1.0))
    k_trigger = int(1.0e-3 * sr)
    pulse_decay_time = 0.1e-3 * sr
    q = 2000.0 * stmlib.semitones_to_ratio(decay_xt * 84.0)
    noise_envelope_decay = 1.0 - 0.0017 * stmlib.semitones_to_ratio(-decay * (50.0 + snappy * 10.0))
    exciter_leak = snappy * (2.0 - snappy) * 0.1
    snappy = stmlib.constrain(snappy * 1.1 - 0.05, 0.0, 1.0)

    # mode tuning and gains
    f = [min(f0 * r, 0.499) for r in MODE_RATIOS]
    gain = [0.0] * 5
    if tone < 0.666667:
        t = tone * 1.5
        gain[0] = 1.5 + (1.0 - t) * (1.0 - t) * 4.5
        gain[1] = 2.0 * t + 0.15
    else:
        t = (tone - 0.666667) * 3.0
        gain[0] = 1.5 - t * 0.5
        gain[1] = 2.15 - t * 0.7
        for i in range(2, 5):
            gain[i] = t
            t *= t

    # trigger pulse: k_trigger samples at the height (the last one 1 lower), then exponential decay
    height = 3.0 + 7.0 * accent
    pulse = np.empty(n)
    pulse[:k_trigger] = height
    pulse[k_trigger - 1] = height - 1.0
    tail = np.arange(1, n - k_trigger + 1)
    pulse[k_trigger:] = (height - 1.0) * (1.0 - 1.0 / pulse_decay_time) ** tail
    pulse_lp = stmlib.one_pole_block(pulse, 0.75)

    shell = np.zeros(n)
    for i in range(5):
        excitation = (pulse - pulse_lp) + 0.006 * pulse if i == 0 else 0.026 * pulse
        if gain[i] == 0.0:
            continue
        svf = stmlib.Svf()
        svf.set_f_q(f[i], 1.0 + f[i] * (q if i == 0 else q * 0.25), stmlib.FREQUENCY_FAST)
        shell += gain[i] * (svf.process_block(excitation, stmlib.BAND_PASS) + excitation * exciter_leak)
    shell = stmlib.soft_clip(shell)

    noise = 2.0 * stmlib.Random(stmlib.seed_state(seed)).floats(n) - 1.0
    noise = np.maximum(noise, 0.0)
    envelope = 2.0 * noise_envelope_decay ** np.arange(1, n + 1)
    noise = noise * envelope * snappy * 2.0
    f_noise = stmlib.constrain(f0 * 16.0, 0.0, 0.499)
    nf = stmlib.Svf()
    nf.set_f_q(f_noise, 1.0 + f_noise * 1.5, stmlib.FREQUENCY_FAST)
    noise = nf.process_block(noise, stmlib.BAND_PASS)

    shell = shell * (1.0 - snappy)
    return {"out": noise + shell, "shell": shell, "noise": noise}


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    p = {**DEFAULTS, **(params or {})}
    y = parts(p, seed)["out"]
    return y / float(np.max(np.abs(y))) * common.undb(p["peak_db"])
