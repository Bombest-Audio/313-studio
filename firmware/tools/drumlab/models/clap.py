"""Hand clap: four noise bursts through a band-pass, then a delayed band-passed tail.

Bursts at 0, 9.5, 19.5 and 31 ms (peaks 0.85, 0.8, 0.9, 1.0), each a 0.4 ms linear rise then exp(-t / 3.5 ms),
through BAND_PASS 1,100 Hz Q 2. Tail: separate noise through BAND_PASS 1,100 Hz Q 1.5, silent until 34.8 ms, then
-7 dB falling to -60 dB over T60 300 ms. Event spacing and band follow the published hand-clap analysis
(Jylha and Erkut, DAFx 2008, after Peltola et al. 2007). Numbers only; no code from any clap implementation.
The 34.8 ms tail delay is exactly three synthio control blocks, so the box recipe can start its tail on a block edge.

burst_envelope() is shared with the box recipe (options/noisy.py), which plays it as the main waveform of a
ring-noise note.
"""
from __future__ import annotations

import numpy as np

from drumlab import common
from drumlab.models import noise

DEFAULTS = {
    "times_ms": [0.0, 9.5, 19.5, 31.0],
    "peaks": [0.85, 0.8, 0.9, 1.0],
    "rise_ms": 0.4,
    "tau_ms": 3.5,
    "jitter_ms": 0.0,          # +- uniform per-burst jitter (seeded); 0 keeps the published spacing
    "band_hz": 1100.0,
    "burst_q": 2.0,
    "tail_q": 1.5,
    "tail_delay_ms": 34.8,
    "tail_t60_ms": 300.0,
    "tail_db": -7.0,
    "burst_level": 1.0,
    "ms": 400.0,
}


def burst_envelope(rate: int, length_ms: float, times_ms, peaks, rise_ms: float, tau_ms: float) -> np.ndarray:
    """Unipolar sum of bursts: each a linear rise over rise_ms then exp(-t / tau). Peak <= 1."""
    n = int(round(length_ms * rate / 1000.0))
    t_ms = np.arange(n) * 1000.0 / rate
    env = np.zeros(n)
    for t0, pk in zip(times_ms, peaks):
        d = t_ms - t0
        rise = np.clip(d / rise_ms, 0.0, 1.0)
        fall = np.exp(-np.maximum(d - rise_ms, 0.0) / tau_ms)
        env += np.where(d < 0, 0.0, pk * rise * fall)
    return env / max(1.0, float(np.max(env)))


def parts(params: dict | None = None, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(bursts, tail) at MODEL_RATE, unnormalised, so tests can look at each."""
    p = {**DEFAULTS, **(params or {})}
    rate = common.MODEL_RATE
    n = int(round(p["ms"] * rate / 1000.0))
    rng = np.random.default_rng(seed)
    times = np.asarray(p["times_ms"], dtype=np.float64)
    if p["jitter_ms"] > 0:
        times = np.maximum(0.0, times + rng.uniform(-p["jitter_ms"], p["jitter_ms"], len(times)))
    env = burst_envelope(rate, p["ms"], times, p["peaks"], p["rise_ms"], p["tau_ms"])[:n]
    bursts = noise.bandpass(noise.white(n, seed * 2 + 11) * env, p["band_hz"], p["burst_q"]) * p["burst_level"]
    tail_env = common.undb(p["tail_db"]) * noise.exp_env(n, p["tail_t60_ms"], delay_ms=p["tail_delay_ms"])
    tail = noise.bandpass(noise.white(n, seed * 2 + 12), p["band_hz"], p["tail_q"]) * tail_env
    return bursts, tail


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    bursts, tail = parts(params, seed)
    return noise.normalise(bursts + tail)
