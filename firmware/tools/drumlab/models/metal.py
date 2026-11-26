"""METAL: six square waves at inharmonic ("metallic") ratios, the shared source of the hats and the cymbal.

The ratios {1, 1.304, 1.466, 1.787, 1.932, 2.536} over a 414 Hz base are the square-bank ratios of the hi-hat in
Plaits (MIT, (c) Emilie Gillet). Numbers only; the synthesis below is written here.

The box plays METAL as one looping table at BOX_RATE (pack 'loop', note at 1:1). A loop is seamless only if every
partial makes a whole number of cycles in it, so each square's frequency is quantised to k x BOX_RATE / LOOP_LEN.
With LOOP_LEN 4,410 samples (0.2 s) the grid is 5 Hz, which moves no square by more than 2.5 Hz. Each square is
band-limited (odd harmonics below 0.95 x Nyquist), and every harmonic of a whole-cycle square is itself whole-cycle,
so the table loops with no step. Seeded start phases (also whole-cycle safe) keep the six squares from lining up
into one spike at sample 0.

render(params, seed) gives the same quantised bank at MODEL_RATE (for references); loop_table() gives the box table.
"""
from __future__ import annotations

import math

import numpy as np

from drumlab import common

RATIOS = (1.0, 1.304, 1.466, 1.787, 1.932, 2.536)
BASE_HZ = 414.0
LOOP_LEN = 4410                              # samples at BOX_RATE: 0.2 s, a 5 Hz grid, 8.8 KB as int16
GRID_HZ = common.BOX_RATE / LOOP_LEN         # 5.0
TABLE_NAME = "metal"

DEFAULTS = {"base_hz": BASE_HZ, "ms": 200.0}


def frequencies(base_hz: float = BASE_HZ) -> list[float]:
    """The six square frequencies, each a whole number of cycles per LOOP_LEN samples at BOX_RATE."""
    out = []
    for r in RATIOS:
        k = max(1, int(round(base_hz * r / GRID_HZ)))
        out.append(k * GRID_HZ)
    assert len(set(out)) == len(out), "two squares landed on the same grid step"
    return out


def _phases(seed: int) -> np.ndarray:
    return np.random.default_rng(seed).uniform(0.0, 2.0 * math.pi, len(RATIOS))


def bank(n: int, rate: int, base_hz: float = BASE_HZ, seed: int = 0) -> np.ndarray:
    """n samples of the six band-limited squares at `rate`, summed and scaled to peak 1."""
    t = np.arange(int(n), dtype=np.float64) / rate
    top = 0.95 * rate / 2.0
    out = np.zeros(int(n))
    for f, ph in zip(frequencies(base_hz), _phases(seed)):
        h = 1
        while h * f < top:
            out += (4.0 / math.pi) * np.sin(h * (2.0 * math.pi * f * t + ph)) / h
            h += 2
    return out


def _peak(x: np.ndarray) -> float:
    return max(1e-12, float(np.max(np.abs(x))))


def render(params: dict | None = None, seed: int = 0) -> np.ndarray:
    """The METAL bank at MODEL_RATE, `ms` long, peak -1 dBFS."""
    p = {**DEFAULTS, **(params or {})}
    n = int(round(p["ms"] * common.MODEL_RATE / 1000.0))
    x = bank(n, common.MODEL_RATE, p["base_hz"], seed)
    return x * (common.undb(-1.0) / _peak(x))


def loop_samples(base_hz: float = BASE_HZ, seed: int = 0, extra: int = 0) -> np.ndarray:
    """The loop at BOX_RATE, peak -1 dBFS. extra > 0 continues the waveform past the loop (for the seam test)."""
    x = bank(LOOP_LEN + extra, common.BOX_RATE, base_hz, seed)
    return x * (common.undb(-1.0) / _peak(x[:LOOP_LEN]))


def loop_table(base_hz: float = BASE_HZ, seed: int = 0) -> common.Table:
    return common.Table(TABLE_NAME, loop_samples(base_hz, seed), rate=common.BOX_RATE, pack="loop", peak_db=None,
                        meta={"model": "metal", "params": {"base_hz": base_hz, "loop_len": LOOP_LEN,
                                                           "freqs": frequencies(base_hz)},
                              "seed": seed, "licence": "MIT port of Plaits (c) Emilie Gillet"})
