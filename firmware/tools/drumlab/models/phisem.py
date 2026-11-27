"""PhISEM shaker (maraca and cabasa presets), a Python port of STK's Shakers class.

Source: https://github.com/thestk/stk/blob/master/src/Shakers.cpp and include/Shakers.h, fetched 2026-11-26.
Shakers.cpp reads "by Perry R. Cook with updates by Gary Scavone, 1995--2023". The preset constants, noteOn, tick,
tickResonance, setResonance and tickEqualize below follow that code. The STK licence notice is kept here in full, as
its licence requires; the same notice belongs in CREDITS.

    The Synthesis ToolKit in C++ (STK)

    Copyright (c) 1995-2023 Perry R. Cook and Gary P. Scavone

    Permission is hereby granted, free of charge, to any person obtaining
    a copy of this software and associated documentation files (the
    "Software"), to deal in the Software without restriction, including
    without limitation the rights to use, copy, modify, merge, publish,
    distribute, sublicense, and/or sell copies of the Software, and to
    permit persons to whom the Software is furnished to do so, subject to
    the following conditions:

    The above copyright notice and this permission notice shall be
    included in all copies or substantial portions of the Software.

    Any person wishing to distribute modifications to the Software is
    asked to send the modifications to the original developer so that they
    can be incorporated into the canonical version.  This is, however, not
    a binding provision of this license.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
    EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
    MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
    ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
    CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
    WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

How it works (per sample, at STK's 44.1 kHz, since every constant is per sample at that rate):
- Each stroke (noteOn) adds amplitude * 0.1 to shakeEnergy, capped at 1.
- While shakeEnergy >= 0.001: shakeEnergy *= systemDecay. With probability nObjects / 1024 a bean collides:
  sndLevel += shakeEnergy and the resonator input is sndLevel for that sample (0 on other samples).
  Then sndLevel *= soundDecay.
- Each resonance is a two-pole filter (a1 = -2 r cos(2 pi f / fs), a2 = r^2) with gain gain_i * currentGain,
  currentGain = log(nObjects) * baseGain / nObjects. The sum goes through the FIR equaliser (maraca: 1 - z^-1).
- Once shakeEnergy falls under 0.001 the output is exactly 0 and the filter states freeze, as in STK.

Note for readers of the research: this version of Shakers.cpp drives the resonator with the collision impulses
themselves (no noise multiply), and the maraca equaliser is 1 - z^-1, not 1 - z^-2.

The render runs at 44.1 kHz and is resampled to MODEL_RATE (48 kHz) with resample_poly(160, 147).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common

STK_RATE = 44100
MIN_ENERGY = 0.001
MAX_SHAKE = 1.0

# Preset constants from Shakers.cpp (maraca is STK's default type 0, cabasa is type 1).
PRESETS = {
    "maraca": {"n_objects": 25.0, "system_decay": 0.999, "sound_decay": 0.95, "base_gain": 4.0,
               "freqs": (3200.0,), "radii": (0.96,), "gains": (1.0,), "eq": (1.0, -1.0, 0.0)},
    "cabasa": {"n_objects": 512.0, "system_decay": 0.997, "sound_decay": 0.96, "base_gain": 8.0,
               "freqs": (3000.0,), "radii": (0.7,), "gains": (1.0,), "eq": (1.0, -1.0, 0.0)},
}

DEFAULTS = {
    "preset": "maraca",
    # (time_ms, amplitude) strokes: the shake, then a back stroke 70 ms later at -6 dB (research SH2)
    "strokes": ((0.0, 1.0), (70.0, 0.5011872336272722)),
    "length_ms": 250.0,
    "peak_db": -1.0,
    # optional overrides of the preset's numbers
    "n_objects": None, "system_decay": None, "sound_decay": None, "freqs": None, "radii": None,
}


def _settings(p: dict) -> dict:
    s = dict(PRESETS[p["preset"]])
    for k in ("n_objects", "system_decay", "sound_decay", "freqs", "radii"):
        if p.get(k) is not None:
            s[k] = p[k]
    return s


def render_stk_rate(params: dict | None = None, seed: int = 0) -> np.ndarray:
    """The shaker at 44.1 kHz, unnormalised (STK's own output level)."""
    p = dict(DEFAULTS)
    p.update(params or {})
    s = _settings(p)
    fs = STK_RATE
    n = int(round(p["length_ms"] * fs / 1000.0))
    rng = np.random.default_rng(seed)
    draws = rng.random(n) * 1024.0           # randomFloat(1024.0) for every sample

    strokes = {}
    for t_ms, amp in p["strokes"]:
        i = int(round(t_ms * fs / 1000.0))
        if 0 <= i < n:
            strokes[i] = strokes.get(i, 0.0) + amp

    n_obj = float(s["n_objects"])
    sys_decay = float(s["system_decay"])
    snd_decay = float(s["sound_decay"])
    current_gain = math.log(n_obj) * s["base_gain"] / n_obj
    res = []
    for f, r, g in zip(s["freqs"], s["radii"], s["gains"]):
        res.append([-2.0 * r * math.cos(2.0 * math.pi * f / fs), r * r, g * current_gain, 0.0, 0.0])  # a1 a2 g y1 y2
    b0, b1, b2 = s["eq"]
    x1 = x2 = 0.0

    energy = 0.0
    snd = 0.0
    out = np.zeros(n)
    for i in range(n):
        if i in strokes:                      # noteOn
            energy = min(MAX_SHAKE, energy + strokes[i] * MAX_SHAKE * 0.1)
        if energy < MIN_ENERGY:
            continue                          # STK returns 0 and ticks nothing
        energy *= sys_decay
        inp = 0.0
        if draws[i] < n_obj:
            snd += energy
            inp = snd
        snd *= snd_decay
        y = 0.0
        for st in res:
            y0 = inp * st[2] - (st[0] * st[3] + st[1] * st[4])
            st[4] = st[3]
            st[3] = y0
            y += y0
        out[i] = b0 * y + b1 * x1 + b2 * x2
        x2 = x1
        x1 = y
    return out


def render(params: dict, seed: int = 0) -> np.ndarray:
    p = dict(DEFAULTS)
    p.update(params or {})
    x = render_stk_rate(p, seed)
    y = signal.resample_poly(x, 160, 147)    # 44,100 -> 48,000 (common.MODEL_RATE)
    assert common.MODEL_RATE == 48000
    peak = np.max(np.abs(y))
    if peak > 0:
        y = y * (common.undb(p["peak_db"]) / peak)
    return y.astype(np.float64)


if __name__ == "__main__":
    import os
    os.makedirs("drumlab/out", exist_ok=True)
    common.write_wav("drumlab/out/phisem_maraca.wav", render({}), common.MODEL_RATE)
    print("wrote drumlab/out/phisem_maraca.wav")
