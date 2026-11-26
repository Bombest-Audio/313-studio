"""Sine kick with an exponential pitch sweep and a beater click (original).

The classic analog-machine kick: a resonant body that starts well above its pitch and falls back to it within a few
milliseconds, decays exponentially, and carries a short click on top. This is the ideal 48 kHz render that the tier-A
"deep kick" (options/classic.py, K1) is compared against.

Sweep law: f(t) = pitch * (1 + (2^sweep_oct - 1) * e^(-t / sweep_ms)). That is the same law as common.drop_lfo, so the
box's bend LFO aims at exactly this curve and only the 11.6 ms block steps differ.

Body: tanh(drive * sin(phase)) / tanh(drive). drive 2 puts the 3rd harmonic about 15 dB down, which lets a small
speaker carry a 49 Hz pitch. drive 0 gives a pure sine.
Amplitude: 10^(-3 t / t60), so the body is at -60 dB exactly at t60_ms. The render runs 20 ms past that and ends in a
10 ms raised-cosine fade.
Click: a Hann-windowed white-noise burst, low-passed, at click_db against the body's full scale.
"""
from __future__ import annotations

import numpy as np
from scipy import signal

from drumlab import common

DEFAULTS = {
    "pitch_hz": 49.0,       # body pitch the sweep lands on
    "sweep_oct": 1.6,       # sweep start, octaves above pitch (49 Hz -> about 148 Hz)
    "sweep_ms": 12.0,       # sweep time constant
    "drive": 2.0,           # tanh shaper amount; 0 = pure sine
    "t60_ms": 700.0,        # body decay to -60 dB
    "click_db": -14.0,      # click level against body full scale; None or <= -120 = no click
    "click_ms": 1.5,        # click burst length
    "click_lp_hz": 5000.0,  # click low-pass corner
    "length_ms": None,      # None = t60_ms + 20
    "peak_db": -1.0,        # normalise the peak to this
}


def sweep_hz(t_s: np.ndarray, pitch_hz: float, sweep_oct: float, sweep_ms: float) -> np.ndarray:
    """Instantaneous frequency of the body at times t_s (seconds)."""
    if sweep_oct <= 0 or sweep_ms <= 0:
        return np.full_like(t_s, pitch_hz, dtype=np.float64)
    return pitch_hz * (1.0 + (2.0 ** sweep_oct - 1.0) * np.exp(-t_s * 1000.0 / sweep_ms))


def shaper(x: np.ndarray, drive: float) -> np.ndarray:
    """tanh(drive * x) / tanh(drive), unity at full scale; identity when drive is 0."""
    if drive <= 1e-6:
        return np.asarray(x, dtype=np.float64)
    return np.tanh(drive * x) / np.tanh(drive)


def render(params: dict, seed: int = 0) -> np.ndarray:
    p = dict(DEFAULTS)
    p.update(params or {})
    fs = common.MODEL_RATE
    length_ms = p["length_ms"] if p["length_ms"] is not None else p["t60_ms"] + 20.0
    n = int(round(length_ms * fs / 1000.0))
    t = np.arange(n) / fs

    f = sweep_hz(t, p["pitch_hz"], p["sweep_oct"], p["sweep_ms"])
    phase = 2.0 * np.pi * (np.cumsum(f) - f[0]) / fs          # phase[0] = 0, so the body starts at 0
    body = shaper(np.sin(phase), p["drive"])
    out = body * 10.0 ** (-3.0 * t * 1000.0 / p["t60_ms"])

    click_db = p["click_db"]
    if click_db is not None and click_db > -120.0:
        m = max(2, int(round(p["click_ms"] * fs / 1000.0)))
        rng = np.random.default_rng(seed)
        burst = rng.uniform(-1.0, 1.0, m) * np.hanning(m + 2)[1:-1]
        sos = signal.butter(2, min(p["click_lp_hz"], 0.45 * fs), btype="low", fs=fs, output="sos")
        burst = signal.sosfilt(sos, burst)
        burst *= common.undb(click_db) / max(np.max(np.abs(burst)), 1e-12)
        out[: min(m, n)] += burst[: min(m, n)]

    fade = min(n, int(round(0.010 * fs)))
    if fade > 1:
        out[n - fade:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(fade) / (fade - 1)))

    peak = np.max(np.abs(out))
    if peak > 0:
        out *= common.undb(p["peak_db"]) / peak
    return out.astype(np.float64)


if __name__ == "__main__":
    import os
    os.makedirs("drumlab/out", exist_ok=True)
    common.write_wav("drumlab/out/kick_sweep.wav", render({}), common.MODEL_RATE)
    print("wrote drumlab/out/kick_sweep.wav")
