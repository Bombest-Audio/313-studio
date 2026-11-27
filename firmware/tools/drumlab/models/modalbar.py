"""Modal bar: a bank of two-pole resonators struck by a short mallet pulse, in the style of STK ModalBar.

The preset table (ratios, radii, gains, stick hardness / strike position / direct gain) and the strike-position gain
formula come from STK's src/ModalBar.cpp. Everything else here is written fresh:
- The mallet is a procedural raised-cosine pulse, not STK's sampled mallet file (marmstk1.raw is not used).
- STK's radii are pole radii at 44,100 Hz. They are converted to decay times and back, so a mode keeps its T60 at
  any render rate. `tau_scale` stretches every decay (the clave design uses 1.5).
- A mode above `max_mode_hz` is dropped. STK halves its ratio until it fits under Nyquist instead.
- The modal sum is normalised to peak 1 before the direct stick is mixed in at `direct` (so 0.1 means 10 %).

Each resonator is STK's BiQuad with equal-gain zeros: b = g * [1, 0, -1], a = [1, -2 r cos(theta), r^2].

kind 'modes' renders plain damped sines instead (the tier-A clave recipe, CL1): [hz, tau_ms, db] per mode with a
raised-cosine onset. That part is original.

STK licence notice (kept with this port; the full text is also in CREDITS):

    The Synthesis ToolKit in C++ (STK)
    Copyright (c) 1995--2023 Perry R. Cook and Gary P. Scavone

    Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
    documentation files (the "Software"), to deal in the Software without restriction, including without limitation
    the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
    to permit persons to whom the Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all copies or substantial portions
    of the Software.

    Any person wishing to distribute modifications to the Software is asked to send the modifications to the
    original developer so that they can be incorporated into the canonical version. This is, however, not a
    binding provision of this license.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
    THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
    CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
    IN THE SOFTWARE.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common

LICENCE = "STK (c) Perry Cook and Gary Scavone, notice in CREDITS"
STK_RATE = 44100.0   # the rate STK's preset radii are written for

# name: (ratios, radii, gains, (stick hardness, strike position, direct gain)). A negative ratio is a fixed mode in Hz.
PRESETS = {
    "marimba": ((1.0, 3.99, 10.65, -2443.0), (0.9996, 0.9994, 0.9994, 0.999), (0.04, 0.01, 0.01, 0.008),
                (0.429688, 0.445312, 0.093750)),
    "vibraphone": ((1.0, 2.01, 3.9, 14.37), (0.99995, 0.99991, 0.99992, 0.9999), (0.025, 0.015, 0.015, 0.015),
                   (0.390625, 0.570312, 0.078125)),
    "agogo": ((1.0, 4.08, 6.669, -3725.0), (0.999, 0.999, 0.999, 0.999), (0.06, 0.05, 0.03, 0.02),
              (0.609375, 0.359375, 0.140625)),
    "wood1": ((1.0, 2.777, 7.378, 15.377), (0.996, 0.994, 0.994, 0.99), (0.04, 0.01, 0.01, 0.008),
              (0.460938, 0.375000, 0.046875)),
    "reso": ((1.0, 2.777, 7.378, 15.377), (0.99996, 0.99994, 0.99994, 0.9999), (0.02, 0.005, 0.005, 0.004),
             (0.453125, 0.250000, 0.101562)),
    "wood2": ((1.0, 1.777, 2.378, 3.377), (0.996, 0.994, 0.994, 0.99), (0.04, 0.01, 0.01, 0.008),
              (0.312500, 0.445312, 0.109375)),
    "beats": ((1.0, 1.004, 1.013, 2.377), (0.9999, 0.9999, 0.9999, 0.999), (0.02, 0.005, 0.005, 0.004),
              (0.398438, 0.296875, 0.070312)),
    "2fix": ((1.0, 4.0, -1320.0, -3960.0), (0.9996, 0.999, 0.9994, 0.999), (0.04, 0.01, 0.01, 0.008),
             (0.453125, 0.453125, 0.070312)),
    "clump": ((1.0, 1.217, 1.475, 1.729), (0.999, 0.999, 0.999, 0.999), (0.03, 0.03, 0.03, 0.03),
              (0.390625, 0.570312, 0.078125)),
}

DEFAULTS = {
    "kind": "bar",          # 'bar' (STK-style modal bar) or 'modes' (plain damped sines)
    "rate": common.MODEL_RATE,
    "length_ms": 80.0,
    "fade_ms": 3.0,         # raised-cosine fade over the last fade_ms
    # bar
    "preset": "wood1",
    "f": 2500.0,
    "tau_scale": 1.0,
    "gains": None,          # None: the preset's gains with STK's strike-position formula
    "strike_position": None,
    "direct": None,         # None: the preset's direct stick gain
    "mallet_ms": None,      # None: from the preset's stick hardness (2 ms / 4^h)
    "max_mode_hz": None,    # None: 0.45 * rate
    # modes
    "modes": [[2500.0, 9.0, 0.0], [6900.0, 3.0, -12.0]],
    "onset_ms": 0.3,
}


def tau_from_radius(radius: float, rate: float = STK_RATE) -> float:
    """Decay time constant (seconds) of a pole of this radius at `rate`."""
    return -1.0 / (rate * math.log(radius))


def t60_ms(radius: float, tau_scale: float = 1.0) -> float:
    """T60 (ms) of an STK preset radius, stretched by tau_scale."""
    return 1000.0 * tau_from_radius(radius) * tau_scale * math.log(1000.0)


def strike_gains(position: float) -> tuple[float, float, float]:
    """STK ModalBar.setStrikePosition: the gains of modes 0-2 for a strike at `position` (0..1)."""
    p = position * math.pi
    return 0.12 * math.sin(p), -0.03 * math.sin(0.05 + 3.9 * p), 0.11 * math.sin(-0.05 + 11.0 * p)


def mode_list(p: dict) -> list[tuple[float, float, float]]:
    """[(hz, tau_s, gain)] for a 'bar' render, with modes above max_mode_hz removed."""
    ratios, radii, gains, misc = PRESETS[p["preset"]]
    if p["gains"] is not None:
        g = list(p["gains"])
    else:
        g = list(gains)
        pos = misc[1] if p["strike_position"] is None else p["strike_position"]
        g[0], g[1], g[2] = strike_gains(pos)
    top = p["max_mode_hz"] or 0.45 * p["rate"]
    out = []
    for ratio, radius, gain in zip(ratios, radii, g):
        hz = -ratio if ratio < 0 else ratio * p["f"]
        if hz <= top:
            out.append((hz, tau_from_radius(radius) * p["tau_scale"], gain))
    return out


def _mallet(p: dict, n: int) -> np.ndarray:
    misc = PRESETS[p["preset"]][3]
    ms = p["mallet_ms"] if p["mallet_ms"] is not None else 2.0 / (4.0 ** misc[0])
    w = max(2, int(round(ms * p["rate"] / 1000.0)))
    x = np.zeros(n)
    k = np.arange(w)
    x[:w] = 0.5 * (1.0 - np.cos(2.0 * np.pi * (k + 0.5) / w))
    return x


def _end_fade(x: np.ndarray, fade_ms: float, rate: float) -> np.ndarray:
    k = int(round(fade_ms * rate / 1000.0))
    if k > 1:
        x[-k:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(1, k + 1) / k))
    return x


def _norm(x: np.ndarray) -> np.ndarray:
    m = np.max(np.abs(x))
    return x / m if m > 0 else x


def _render_bar(p: dict, n: int) -> np.ndarray:
    rate = p["rate"]
    exc = _mallet(p, n)
    modal = np.zeros(n)
    for hz, tau, gain in mode_list(p):
        r = math.exp(-1.0 / (tau * rate))
        th = 2.0 * math.pi * hz / rate
        modal += signal.lfilter([gain, 0.0, -gain], [1.0, -2.0 * r * math.cos(th), r * r], exc)
    direct = PRESETS[p["preset"]][3][2] if p["direct"] is None else p["direct"]
    return (1.0 - direct) * _norm(modal) + direct * exc


def _render_modes(p: dict, n: int) -> np.ndarray:
    rate = p["rate"]
    t = np.arange(n) / rate
    x = np.zeros(n)
    for hz, tau_ms, level_db in p["modes"]:
        x += common.undb(level_db) * np.sin(2.0 * np.pi * hz * t) * np.exp(-t * 1000.0 / tau_ms)
    on = p["onset_ms"] / 1000.0
    if on > 0:
        ramp = t < on
        x[ramp] *= 0.5 * (1.0 - np.cos(np.pi * t[ramp] / on))
    return x


def render(params: dict, seed: int = 0) -> np.ndarray:
    """Float64 at params['rate'] (MODEL_RATE by default), peak 1. Deterministic; seed is unused."""
    p = {**DEFAULTS, **(params or {})}
    n = int(round(p["length_ms"] * p["rate"] / 1000.0))
    x = _render_bar(p, n) if p["kind"] == "bar" else _render_modes(p, n)
    return _norm(_end_fade(x, p["fade_ms"], p["rate"]))
