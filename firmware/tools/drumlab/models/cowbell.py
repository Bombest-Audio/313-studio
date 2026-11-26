"""Cowbell: two pulse oscillators at 540 and 800 Hz, a band-pass, and a two-stage envelope. Original code.

The tone numbers (540/800 Hz, 47.98 % duty) are published circuit values; the band centres (about 2.64 kHz at Q 1.4
and about 860 Hz at Q 1.5) are the two voicings the sources disagree on, so both get rendered.

Signal: osc(540) + osc(800) -> band-pass -> + pink halo -> x env1 -> soft clip -> x env2 -> fade.
- osc 'blep': polyBLEP pulses at `duty`. osc 'additive': band-limited 50 % squares (odd harmonics under `bl_hz`),
  the tier-A recipe the box can render with ulab sines.
- env1 is the first slope: g + (1 - g) e^(-t / tau1), g = undb(first_db). With hold_ms set, it freezes at hold_ms
  (the tier-A head+loop recipe).
- env2 is the second slope, e^(-t / tau2). tau2_ms None leaves it out: that is the table for a head+loop bake,
  where an amp LFO plays the second slope on the box.
- 540 and 800 Hz both hold whole cycles in 0.1 s, so the steady part repeats every 0.1 s exactly (loop at 10 Hz).
Pink noise uses Paul Kellett's refined filter (public domain).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common

LOOP_HZ = 10.0   # common period of 540 and 800 Hz

DEFAULTS = {
    "rate": common.MODEL_RATE,
    "length_ms": 600.0,
    "osc": "blep",          # 'blep' or 'additive'
    "f1": 540.0,
    "f2": 800.0,
    "duty": 0.4798,
    "level2_db": 0.0,       # level of the 800 Hz tone against the 540 Hz one
    "bl_hz": 10500.0,       # additive: highest harmonic
    "bp_hz": 2640.0,        # None: no band-pass
    "bp_q": 1.4,
    "first_db": -12.0,      # where the first slope lands
    "tau1_ms": 6.0,
    "hold_ms": None,        # freeze env1 here (tier-A head)
    "tau2_ms": 90.0,        # None: no second slope (head+loop table)
    "halo_db": -30.0,       # None: no pink halo
    "halo_ms": 10.0,
    "drive": 1.5,           # tanh soft clip; None: none
    "fade_ms": 3.0,         # end fade (only when tau2_ms is set)
}


def _phase(n: int, hz: float, rate: float) -> np.ndarray:
    """Phase in [0, 1). Exact for integer hz and rate (no drift over long renders)."""
    k = np.arange(n, dtype=np.int64)
    if float(hz).is_integer() and float(rate).is_integer():
        return ((k * int(hz)) % int(rate)) / float(rate)
    return np.mod(k * (hz / rate), 1.0)


def _blep(t: np.ndarray, dt: float) -> np.ndarray:
    out = np.zeros_like(t)
    a = t < dt
    u = t[a] / dt
    out[a] = u + u - u * u - 1.0
    b = t > 1.0 - dt
    u = (t[b] - 1.0) / dt
    out[b] = u * u + u + u + 1.0
    return out


def pulse_blep(n: int, hz: float, duty: float, rate: float) -> np.ndarray:
    """A polyBLEP pulse, +1 for `duty` of each cycle, -1 for the rest, DC removed."""
    ph = _phase(n, hz, rate)
    dt = hz / rate
    x = np.where(ph < duty, 1.0, -1.0)
    x += _blep(ph, dt)
    x -= _blep(np.mod(ph - duty + 1.0, 1.0), dt)
    return x - (2.0 * duty - 1.0)


def square_additive(n: int, hz: float, bl_hz: float, rate: float) -> np.ndarray:
    """A 50 % square from its odd harmonics below bl_hz (4/pi scaling)."""
    x = np.zeros(n)
    k = 1
    while k * hz < min(bl_hz, rate / 2.0):
        x += np.sin(2.0 * np.pi * _phase(n, k * hz, rate)) / k
        k += 2
    return x * 4.0 / np.pi


def band_pass(x: np.ndarray, hz: float, q: float, rate: float) -> np.ndarray:
    """RBJ band-pass with 0 dB peak gain (the same form as synthio's BAND_PASS)."""
    w0 = 2.0 * math.pi * hz / rate
    al = math.sin(w0) / (2.0 * q)
    return signal.lfilter([al, 0.0, -al], [1.0 + al, -2.0 * math.cos(w0), 1.0 - al], x)


def pink(n: int, seed: int) -> np.ndarray:
    """Kellett's refined pink filter over seeded white noise, peak 1."""
    w = np.random.default_rng(seed).uniform(-1.0, 1.0, n)
    poles = (0.99886, 0.99332, 0.96900, 0.86650, 0.55000, -0.7616)
    gains = (0.0555179, 0.0750759, 0.1538520, 0.3104856, 0.5329522, -0.0168980)
    y = w * 0.5362
    for p, g in zip(poles, gains):
        y += signal.lfilter([g], [1.0, -p], w)
    y[1:] += 0.115926 * w[:-1]
    return y / np.max(np.abs(y))


def _norm(x: np.ndarray) -> np.ndarray:
    m = np.max(np.abs(x))
    return x / m if m > 0 else x


def envelopes(p: dict, n: int) -> tuple[np.ndarray, np.ndarray]:
    t_ms = np.arange(n) * 1000.0 / p["rate"]
    g = common.undb(p["first_db"])
    te = t_ms if p["hold_ms"] is None else np.minimum(t_ms, p["hold_ms"])
    env1 = g + (1.0 - g) * np.exp(-te / p["tau1_ms"])
    env2 = np.ones(n) if p["tau2_ms"] is None else np.exp(-t_ms / p["tau2_ms"])
    return env1, env2


def render(params: dict, seed: int = 0) -> np.ndarray:
    """Float64 at params['rate'] (MODEL_RATE by default), peak 1. The seed only moves the pink halo."""
    p = {**DEFAULTS, **(params or {})}
    rate = p["rate"]
    n = int(round(p["length_ms"] * rate / 1000.0))
    if p["osc"] == "blep":
        a = pulse_blep(n, p["f1"], p["duty"], rate)
        b = pulse_blep(n, p["f2"], p["duty"], rate)
    else:
        a = square_additive(n, p["f1"], p["bl_hz"], rate)
        b = square_additive(n, p["f2"], p["bl_hz"], rate)
    x = a + common.undb(p["level2_db"]) * b
    if p["bp_hz"] is not None:
        x = band_pass(x, p["bp_hz"], p["bp_q"], rate)
    x = _norm(x)
    if p["halo_db"] is not None:
        k = int(round(p["halo_ms"] * rate / 1000.0))
        win = np.zeros(n)
        win[:k] = (1.0 - np.arange(k) / k) ** 2
        x = x + common.undb(p["halo_db"]) * pink(n, seed) * win
    env1, env2 = envelopes(p, n)
    x = x * env1
    if p["drive"]:
        x = np.tanh(p["drive"] * x) / math.tanh(p["drive"])
    x = x * env2
    if p["tau2_ms"] is not None and p["fade_ms"]:
        k = int(round(p["fade_ms"] * rate / 1000.0))
        x[-k:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(1, k + 1) / k))
    return _norm(x)
