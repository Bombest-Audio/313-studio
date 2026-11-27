# Port of the small parts of stmlib (pichenettes/stmlib: dsp/dsp.h, dsp/filter.h, dsp/parameter_interpolator.h,
# dsp/units.h, utils/random.h) that the drum models in this package need. Python/numpy port for drumlab.
#
# Copyright 2012-2015 Emilie Gillet.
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
"""stmlib pieces for the drum ports: units, soft clip, one-pole, TPT state-variable filter, parameter ramp, LCG.

Differences from the C++ on purpose:
- Everything is float64. SemitonesToRatio is computed exactly (2 ** (s / 12)) instead of through the pitch LUTs.
- Svf.process_block runs a constant-coefficient filter through scipy.signal.lfilter, using the exact transfer
  function of the TPT SVF. tests/test_plaits.py checks it against the per-sample loop.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

# FrequencyApproximation (stmlib/dsp/filter.h)
FREQUENCY_EXACT = "exact"
FREQUENCY_ACCURATE = "accurate"
FREQUENCY_FAST = "fast"
FREQUENCY_DIRTY = "dirty"

# FilterMode
LOW_PASS = "lp"
BAND_PASS = "bp"
BAND_PASS_NORMALIZED = "bpn"
HIGH_PASS = "hp"

_PI = math.pi


def semitones_to_ratio(semitones):
    if np.ndim(semitones):
        return 2.0 ** (np.asarray(semitones, dtype=np.float64) / 12.0)
    return 2.0 ** (semitones / 12.0)


def constrain(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def soft_limit(x):
    return x * (27.0 + x * x) / (27.0 + 9.0 * x * x)


def soft_clip(x):
    """SoftLimit inside +-3, hard +-1 outside. Works on floats and arrays."""
    if np.ndim(x):
        x = np.asarray(x, dtype=np.float64)
        return np.where(x < -3.0, -1.0, np.where(x > 3.0, 1.0, soft_limit(x)))
    if x < -3.0:
        return -1.0
    if x > 3.0:
        return 1.0
    return soft_limit(x)


def one_pole(state: float, x: float, coefficient: float) -> float:
    """ONE_POLE(out, in, coefficient): returns the new state."""
    return state + coefficient * (x - state)


def one_pole_block(x: np.ndarray, coefficient: float, state: float = 0.0) -> np.ndarray:
    """ONE_POLE over a whole array with a constant coefficient: y[n] = y[n-1] + c * (x[n] - y[n-1])."""
    zi = np.array([state * (1.0 - coefficient)])
    y, _ = signal.lfilter([coefficient], [1.0, -(1.0 - coefficient)], np.asarray(x, dtype=np.float64), zi=zi)
    return y


def tan_approx(f: float, approximation: str = FREQUENCY_DIRTY) -> float:
    """OnePole::tan<approximation>(f): tan(pi * f) for f in cycles per sample."""
    if approximation == FREQUENCY_EXACT:
        f = f if f < 0.497 else 0.497
        return math.tan(_PI * f)
    if approximation == FREQUENCY_DIRTY:
        a = 3.736e-01 * _PI ** 3
        return f * (_PI + a * f * f)
    if approximation == FREQUENCY_FAST:
        a = 3.260e-01 * _PI ** 3
        b = 1.823e-01 * _PI ** 5
        f2 = f * f
        return f * (_PI + f2 * (a + b * f2))
    if approximation == FREQUENCY_ACCURATE:
        a = 3.333314036e-01 * _PI ** 3
        b = 1.333923995e-01 * _PI ** 5
        c = 5.33740603e-02 * _PI ** 7
        d = 2.900525e-03 * _PI ** 9
        e = 9.5168091e-03 * _PI ** 11
        f2 = f * f
        return f * (_PI + f2 * (a + f2 * (b + f2 * (c + f2 * (d + f2 * e)))))
    raise ValueError(approximation)


class Svf:
    """stmlib::Svf, the trapezoidal (TPT) state-variable filter. f is in cycles per sample."""

    def __init__(self):
        self.g = 0.0
        self.r = 0.0
        self.h = 0.0
        self.set_f_q(0.01, 100.0, FREQUENCY_DIRTY)
        self.reset()

    def reset(self):
        self.s1 = 0.0
        self.s2 = 0.0

    def set_f_q(self, f: float, resonance: float, approximation: str = FREQUENCY_DIRTY):
        self.g = tan_approx(f, approximation)
        self.r = 1.0 / resonance
        self.h = 1.0 / (1.0 + self.r * self.g + self.g * self.g)

    def process(self, x: float) -> tuple[float, float, float]:
        """One sample. Returns (hp, bp, lp)."""
        g, s1, s2 = self.g, self.s1, self.s2
        hp = (x - self.r * s1 - g * s1 - s2) * self.h
        bp = g * hp + s1
        self.s1 = g * hp + bp
        lp = g * bp + s2
        self.s2 = g * bp + lp
        return hp, bp, lp

    def process_loop(self, x: np.ndarray, mode: str) -> np.ndarray:
        """The per-sample loop over an array (reference for process_block)."""
        out = np.empty(len(x))
        idx = {HIGH_PASS: 0, BAND_PASS: 1, LOW_PASS: 2}
        for i, v in enumerate(x):
            hp, bp, lp = self.process(float(v))
            out[i] = bp * self.r if mode == BAND_PASS_NORMALIZED else (hp, bp, lp)[idx[mode]]
        return out

    def coefficients(self, mode: str) -> tuple[np.ndarray, np.ndarray]:
        """(b, a) of the filter's exact transfer function in z^-1."""
        g, r = self.g, self.r
        a = np.array([1.0 + r * g + g * g, 2.0 * g * g - 2.0, 1.0 - r * g + g * g])
        if mode == LOW_PASS:
            b = np.array([g * g, 2.0 * g * g, g * g])
        elif mode in (BAND_PASS, BAND_PASS_NORMALIZED):
            b = np.array([g, 0.0, -g]) * (r if mode == BAND_PASS_NORMALIZED else 1.0)
        elif mode == HIGH_PASS:
            b = np.array([1.0, -2.0, 1.0])
        else:
            raise ValueError(mode)
        return b / a[0], a / a[0]

    def process_block(self, x: np.ndarray, mode: str) -> np.ndarray:
        """Constant coefficients, from a reset state (s1 = s2 = 0). Leaves the state undefined, so reset after."""
        assert self.s1 == 0.0 and self.s2 == 0.0, "process_block starts from a reset filter"
        b, a = self.coefficients(mode)
        return signal.lfilter(b, a, np.asarray(x, dtype=np.float64))


class ParameterInterpolator:
    """stmlib::ParameterInterpolator: a linear ramp from the stored value to a new one over `size` samples."""

    def __init__(self, state: float, new_value: float, size: int):
        self.value = state
        self.increment = (new_value - state) / float(size)

    def next(self) -> float:
        self.value += self.increment
        return self.value


class Random:
    """stmlib::Random, the 32-bit LCG (state * 1664525 + 1013904223). The C++ starts at 0x21."""

    def __init__(self, seed: int = 0x21):
        self.state = seed & 0xFFFFFFFF

    def get_word(self) -> int:
        self.state = (self.state * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.state

    def get_float(self) -> float:
        return self.get_word() / 4294967296.0

    def floats(self, n: int) -> np.ndarray:
        """n successive get_float() values."""
        out = np.empty(n)
        s = self.state
        for i in range(n):
            s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
            out[i] = s
        self.state = s
        return out / 4294967296.0


def seed_state(seed: int) -> int:
    """drumlab seed -> LCG start state. Seed 0 gives the C++ default 0x21."""
    return (0x21 + (seed & 0xFFFFFFFF) * 0x9E3779B9) & 0xFFFFFFFF
