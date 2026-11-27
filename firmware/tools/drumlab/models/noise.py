"""Noise sources and the small filters the noise/metal family shares.

white():  seeded uniform white noise, peak 1.
pinked(): white noise through a pinking filter fitted here from scratch: a ladder of real first-order pole/zero
          pairs, one pole every two octaves from 5 Hz up, each zero half way (geometrically) to the next pole. A pole
          bends the response down 6 dB/oct and its zero straightens it again, so the average slope is -3 dB/oct.
          Mapped to z with the matched-z rule (s = -a -> z = exp(-a T)). Within 1 dB of -3 dB/oct from 40 Hz to
          0.4 x the sample rate (tests/test_noisy.py measures it).
lowpass/highpass/bandpass(): RBJ biquads. bandpass has a 0 dB peak, the same shape as synthio's BAND_PASS.

render(params, seed) returns a one-second noise burst for auditioning: {'color': 'white'|'pink', 'ms': 1000}.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from drumlab import common

PINK_FIRST_POLE_HZ = 5.0
PINK_POLE_RATIO = 4.0        # one pole every two octaves; tighter spacing buys nothing above 0.4 dB ripple


def white(n: int, seed: int = 0) -> np.ndarray:
    """n samples of uniform white noise, peak exactly 1."""
    rng = np.random.default_rng(seed)
    x = rng.uniform(-1.0, 1.0, int(n))
    return x / max(1e-12, float(np.max(np.abs(x))))


def pink_sos(rate: int = common.MODEL_RATE) -> np.ndarray:
    """Second-order sections of the pinking filter at `rate`, gain 0 dB at 1 kHz."""
    poles = []
    f = PINK_FIRST_POLE_HZ
    while f < rate / 2.0:
        poles.append(f)
        f *= PINK_POLE_RATIO
    zeros = [p * math.sqrt(PINK_POLE_RATIO) for p in poles]
    zp = np.exp(-2.0 * math.pi * np.array(poles) / rate)
    zz = np.exp(-2.0 * math.pi * np.array(zeros) / rate)
    sos = signal.zpk2sos(zz, zp, 1.0)
    _, h = signal.sosfreqz(sos, worN=[1000.0], fs=rate)
    sos[0, :3] /= abs(h[0])
    return sos


def pinked(n: int, seed: int = 0, rate: int = common.MODEL_RATE) -> np.ndarray:
    """n samples of pink noise (-3 dB/oct), peak exactly 1. A 0.5 s warm-up is discarded so the slow poles settle."""
    warm = int(0.5 * rate)
    x = signal.sosfilt(pink_sos(rate), white(int(n) + warm, seed))[warm:]
    x = x - np.mean(x)
    return x / max(1e-12, float(np.max(np.abs(x))))


# ---- RBJ biquads -----------------------------------------------------------------------------------------------------

def _rbj(mode: str, hz: float, q: float, rate: int) -> tuple[np.ndarray, np.ndarray]:
    w0 = 2.0 * math.pi * hz / rate
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    if mode == "LOW_PASS":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    elif mode == "HIGH_PASS":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
    elif mode == "BAND_PASS":
        b = [alpha, 0.0, -alpha]          # 0 dB peak, as synthio's BAND_PASS
    else:
        raise ValueError(mode)
    a = [1 + alpha, -2 * cw, 1 - alpha]
    return np.array(b) / a[0], np.array(a) / a[0]


def biquad(x: np.ndarray, mode: str, hz: float, q: float, rate: int = common.MODEL_RATE) -> np.ndarray:
    b, a = _rbj(mode, hz, q, rate)
    return signal.lfilter(b, a, x)


def lowpass(x, hz, q=0.7071, rate=common.MODEL_RATE):
    return biquad(x, "LOW_PASS", hz, q, rate)


def highpass(x, hz, q=0.7071, rate=common.MODEL_RATE):
    return biquad(x, "HIGH_PASS", hz, q, rate)


def bandpass(x, hz, q=1.0, rate=common.MODEL_RATE):
    return biquad(x, "BAND_PASS", hz, q, rate)


def exp_env(n: int, t60_ms: float, rate: int = common.MODEL_RATE, delay_ms: float = 0.0) -> np.ndarray:
    """0 before delay_ms, then 1 falling exponentially to -60 dB t60_ms later."""
    t_ms = np.arange(int(n)) * 1000.0 / rate - delay_ms
    return np.where(t_ms < 0, 0.0, 10.0 ** (-3.0 * np.maximum(t_ms, 0.0) / t60_ms))


def normalise(x: np.ndarray, peak_db: float = -1.0) -> np.ndarray:
    return x * (common.undb(peak_db) / max(1e-12, float(np.max(np.abs(x)))))


DEFAULTS = {"color": "white", "ms": 1000.0}


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    p = {**DEFAULTS, **(params or {})}
    n = int(p["ms"] * common.MODEL_RATE / 1000.0)
    x = pinked(n, seed) if p["color"] == "pink" else white(n, seed)
    return normalise(x)
