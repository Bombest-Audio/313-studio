"""Rimshot: a short resonant ping plus a click. Original code.

kind 'ping' (R2): two 2-pole resonators (455 Hz at Q 8, 1,700 Hz at Q 20) pinged by one short pulse, the 455 Hz one
  at -3 dB, chopped by a fast exponential VCA, then a 2nd-order high-pass and a soft clip. The seed jitters the pulse
  width by up to +-`jitter` (seed 0 keeps it exact), so two seeds give two slightly different hits.
kind 'crack' (R1, the tier-A recipe): damped sines at 1,700 Hz (tau 2.5 ms) and 455 Hz (tau 4 ms, -2 dB), a short
  Hann-windowed noise click, a 2nd-order high-pass and tanh(drive x) / tanh(drive). Uses only what ulab has on the box.
The 455/1,700 Hz pair is folklore, not a measured value; tune it by ear.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common

DEFAULTS = {
    "kind": "ping",
    "rate": common.MODEL_RATE,
    "fade_ms": 3.0,
    # ping
    "res": [[455.0, 8.0, -3.0], [1700.0, 20.0, 0.0]],   # [hz, Q, db]
    "pulse_ms": 0.3,
    "jitter": 0.1,
    "vca_tau_ms": 6.0,
    "hp_hz": 600.0,
    "drive": 1.5,
    "length_ms": 40.0,
    # crack
    "modes": [[1700.0, 2.5, 0.0], [455.0, 4.0, -2.0]],  # [hz, tau_ms, db]
    "click_db": -6.0,
    "click_ms": 0.4,
}


def _norm(x: np.ndarray) -> np.ndarray:
    m = np.max(np.abs(x))
    return x / m if m > 0 else x


def resonator(x: np.ndarray, hz: float, q: float, rate: float) -> np.ndarray:
    """y = 2 r cos(theta) y1 - r^2 y2 + (1 - r) x, with bandwidth hz / q (tau = q / (pi hz))."""
    r = math.exp(-math.pi * (hz / q) / rate)
    th = 2.0 * math.pi * hz / rate
    return signal.lfilter([1.0 - r], [1.0, -2.0 * r * math.cos(th), r * r], x)


def _high_pass(x: np.ndarray, hz: float, rate: float) -> np.ndarray:
    return signal.sosfilt(signal.butter(2, hz, "highpass", fs=rate, output="sos"), x)


def _render_ping(p: dict, n: int, seed: int) -> np.ndarray:
    rate = p["rate"]
    u = 0.0 if seed == 0 else np.random.default_rng(seed).uniform(-1.0, 1.0)
    w = max(1.0, p["pulse_ms"] * (1.0 + p["jitter"] * u) * rate / 1000.0)
    ping = np.zeros(n)
    whole = int(w)
    ping[:whole] = 1.0
    ping[whole] = w - whole   # fractional last sample, so sub-sample jitter still changes the hit
    x = np.zeros(n)
    for hz, q, level_db in p["res"]:
        x += common.undb(level_db) * _norm(resonator(ping, hz, q, rate))
    t_ms = np.arange(n) * 1000.0 / rate
    x *= np.exp(-t_ms / p["vca_tau_ms"])
    x = _norm(_high_pass(x, p["hp_hz"], rate))
    return np.tanh(p["drive"] * x) / math.tanh(p["drive"])


def _render_crack(p: dict, n: int, seed: int) -> np.ndarray:
    rate = p["rate"]
    t = np.arange(n) / rate
    x = np.zeros(n)
    for hz, tau_ms, level_db in p["modes"]:
        x += common.undb(level_db) * np.sin(2.0 * np.pi * hz * t) * np.exp(-t * 1000.0 / tau_ms)
    k = max(2, int(round(p["click_ms"] * rate / 1000.0)))
    noise = np.random.default_rng(seed).uniform(-1.0, 1.0, k)
    x[:k] += common.undb(p["click_db"]) * noise * np.hanning(k + 2)[1:-1]
    x = _norm(_high_pass(x, p["hp_hz"], rate))
    return np.tanh(p["drive"] * x) / math.tanh(p["drive"])


def render(params: dict, seed: int = 0) -> np.ndarray:
    """Float64 at params['rate'] (MODEL_RATE by default), peak 1. Deterministic for a given seed."""
    p = {**DEFAULTS, **(params or {})}
    n = int(round(p["length_ms"] * p["rate"] / 1000.0))
    x = _render_ping(p, n, seed) if p["kind"] == "ping" else _render_crack(p, n, seed)
    k = int(round(p["fade_ms"] * p["rate"] / 1000.0))
    if k > 1:
        x[-k:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(1, k + 1) / k))
    return _norm(x)
