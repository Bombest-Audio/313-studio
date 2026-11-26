"""Struck circular membrane models for toms and congas, rendered at MODEL_RATE (float64, peak <= 1).

render(params, seed) picks a recipe with params["kind"]:

  "membrane" (default)  Modal circular membrane (option T2). The lowest `n_modes` modes of an ideal membrane, at the
                        ratios of the Bessel zeros alpha_mn / alpha_01 (1, 1.593, 2.136, 2.295, 2.653, 2.917, 3.156,
                        3.500). Mode gain = |J_m(alpha_mn * strike)| for a strike at `strike` * R, times the spectrum
                        of a raised-cosine force `force_ms` long. Decay tau_mn = tau01 * f01 / f_mn, tau01 = T60 / 6.9.
                        Every mode glides with tension: f_mn(t) = f_mn * sqrt(1 + beta * exp(-2 t / tau01)), so beta
                        0.07 starts about +58 cents sharp and settles as the energy goes. A short band-passed noise
                        burst adds the stick.
  "sine_tom"            The ideal render of the live sine tom (option T1): a sine at f with the same flick the box's
                        drop_lfo plays, an exponential tail, mode (1,1) at 1.593 f with its own fast decay, and a 1 ms
                        low-passed noise click.
  "conga"               A conga hit (option CG1): the fundamental with a short upward flick and an exponential decay,
                        mode (1,1) at 1.59 f, and a band-passed noise slap.

Every render ends with a raised-cosine fade over `fade_ms`, so the last sample is silent. All randomness comes from
np.random.default_rng(seed). Written from the published membrane equations; no code was copied.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal
from scipy.special import jn, jn_zeros

from drumlab import common

FS = common.MODEL_RATE
PEAK = common.undb(-1.0)      # renders are normalised to -1 dBFS
T60_PER_TAU = 3.0 * math.log(10.0)   # 6.908: an exponential falls 60 dB in this many time constants


def bessel_modes(n: int = 8) -> list[tuple[float, int, float]]:
    """The n lowest circular-membrane modes as (ratio to f01, m, alpha_mn), from the zeros of J_m."""
    zeros = []
    for m in range(n):
        for a in jn_zeros(m, n):
            zeros.append((float(a), m))
    zeros.sort()
    a01 = zeros[0][0]
    return [(a / a01, m, a) for a, m in zeros[:n]]


def force_spectrum(f, force_ms: float):
    """|F(f)| / F(0) for a raised-cosine (Hann) force pulse force_ms long."""
    x = np.asarray(f, dtype=np.float64) * force_ms / 1000.0
    return np.abs(np.sinc(x) + 0.5 * np.sinc(x - 1.0) + 0.5 * np.sinc(x + 1.0))


def glide_ratio(t, beta: float, tau01_s: float):
    """Frequency multiplier of the tension glide at time t (seconds)."""
    return np.sqrt(1.0 + beta * np.exp(-2.0 * np.asarray(t) / tau01_s))


def _phase(freq: np.ndarray) -> np.ndarray:
    """Phase (radians) of a sine with instantaneous frequency freq (Hz per sample), starting at 0."""
    ph = np.empty_like(freq)
    ph[0] = 0.0
    np.cumsum(freq[:-1], out=ph[1:])
    return 2.0 * np.pi * ph / FS


def _fade(x: np.ndarray, fade_ms: float) -> np.ndarray:
    n = min(len(x), int(round(fade_ms * FS / 1000.0)))
    if n > 1:
        x[-n:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(1, n + 1) / n))
    return x


def _burst(rng, ms: float, sos) -> np.ndarray:
    """Hann-windowed white noise `ms` long through `sos`, peak 1."""
    n = max(4, int(round(ms * FS / 1000.0)))
    x = rng.uniform(-1.0, 1.0, n) * np.hanning(n)
    y = signal.sosfilt(sos, np.concatenate([x, np.zeros(n * 4)]))
    return y / max(1e-12, np.max(np.abs(y)))


def _bandpass(lo: float, hi: float):
    return signal.butter(2, [lo, hi], btype="bandpass", fs=FS, output="sos")


def _bandpass_q(hz: float, q: float):
    """Band edges for a band-pass centred (geometrically) on hz with quality q."""
    k = 1.0 / (2.0 * q)
    lo = hz * (math.sqrt(1.0 + k * k) - k)
    return _bandpass(lo, lo + hz / q)


def _finish(x: np.ndarray, fade_ms: float) -> np.ndarray:
    x = _fade(x, fade_ms)
    return x * (PEAK / max(1e-12, np.max(np.abs(x))))


def _length(params: dict, default_ms: float) -> int:
    return int(round(params.get("length_ms", default_ms) * FS / 1000.0))


# ---- recipes --------------------------------------------------------------------------------------------------------

def render_membrane(p: dict, seed: int = 0) -> np.ndarray:
    f01 = float(p["f01"])
    t60 = float(p.get("t60_ms", 380.0))
    beta = float(p.get("beta", 0.07))
    strike = float(p.get("strike", 0.35))
    force_ms = float(p.get("force_ms", 2.0))
    tau01 = t60 / 1000.0 / T60_PER_TAU
    n = _length(p, t60 + 30.0)
    t = np.arange(n) / FS
    g = glide_ratio(t, beta, tau01)

    body = np.zeros(n)
    for ratio, m, alpha in bessel_modes(int(p.get("n_modes", 8))):
        f = f01 * ratio
        if f * 1.05 >= FS / 2:
            continue
        gain = abs(jn(m, alpha * strike)) * float(force_spectrum(f, force_ms))
        tau = tau01 / ratio
        body += gain * np.exp(-t / tau) * np.sin(_phase(f * g))
    body /= max(1e-12, np.max(np.abs(body)))

    stick_db = p.get("stick_db", -18.0)
    if stick_db is not None:
        rng = np.random.default_rng(seed)
        b = _burst(rng, float(p.get("stick_ms", 2.0)), _bandpass(p.get("stick_lo", 2000.0), p.get("stick_hi", 4000.0)))
        k = min(n, len(b))
        body[:k] += common.undb(stick_db) * b[:k]
    return _finish(body, float(p.get("fade_ms", 20.0)))


def flick_octaves(t_ms, octaves: float, tau_ms: float):
    """The pitch offset (octaves) common.drop_lfo draws, as a smooth curve: falls from `octaves` to 0 over 5 tau."""
    t_ms = np.asarray(t_ms, dtype=np.float64)
    v = np.log2(1.0 + (2.0 ** octaves - 1.0) * np.exp(-t_ms / tau_ms))
    return np.where(t_ms < 5.0 * tau_ms, v, 0.0)


def render_sine_tom(p: dict, seed: int = 0) -> np.ndarray:
    f = float(p["f"])
    t60 = float(p.get("t60_ms", 380.0))
    n = _length(p, t60 + 30.0)
    t = np.arange(n) / FS
    bend = 2.0 ** flick_octaves(t * 1000.0, float(p.get("flick_oct", 0.35)), float(p.get("flick_ms", 15.0)))
    x = 10.0 ** (-3.0 * t * 1000.0 / t60) * np.sin(_phase(f * bend))
    r2 = float(p.get("mode2_ratio", 1.593))
    m2_t60 = float(p.get("mode2_tau_ms", 30.0)) * T60_PER_TAU
    x += common.undb(p.get("mode2_db", -8.0)) * 10.0 ** (-3.0 * t * 1000.0 / m2_t60) * np.sin(_phase(f * r2 * bend))
    click_db = p.get("click_db", -16.0)
    if click_db is not None:
        rng = np.random.default_rng(seed)
        sos = signal.butter(2, float(p.get("click_lp", 4000.0)), btype="lowpass", fs=FS, output="sos")
        b = _burst(rng, float(p.get("click_ms", 1.0)), sos)
        k = min(n, len(b))
        x[:k] += common.undb(click_db) * b[:k]
    return _finish(x, float(p.get("fade_ms", 20.0)))


def render_conga(p: dict, seed: int = 0) -> np.ndarray:
    f = float(p["f"])
    t60 = float(p.get("t60_ms", 220.0))
    n = _length(p, 200.0)
    t = np.arange(n) / FS
    flick = 2.0 ** (float(p.get("flick_oct", 0.2)) * np.exp(-t * 1000.0 / float(p.get("flick_ms", 6.0))))
    x = np.exp(-t * 1000.0 * T60_PER_TAU / t60) * np.sin(_phase(f * flick))
    r2 = float(p.get("mode2_ratio", 1.59))
    x += (common.undb(p.get("mode2_db", -10.0)) * np.exp(-t * 1000.0 / float(p.get("mode2_tau_ms", 18.0)))
          * np.sin(_phase(f * r2 * flick)))
    slap = float(p.get("slap", 0.3))
    if slap > 0:
        rng = np.random.default_rng(seed)
        b = _burst(rng, float(p.get("slap_ms", 3.0)), _bandpass_q(float(p.get("slap_hz", 3000.0)),
                                                                   float(p.get("slap_q", 1.0))))
        k = min(n, len(b))
        x[:k] += common.undb(p.get("slap_db", -10.0)) * slap * b[:k]
    return _finish(x, float(p.get("fade_ms", 20.0)))


RECIPES = {"membrane": render_membrane, "sine_tom": render_sine_tom, "conga": render_conga}


def render(params: dict, seed: int = 0) -> np.ndarray:
    """Render one hit. params["kind"] picks the recipe (default "membrane"); see the module docstring."""
    return RECIPES[params.get("kind", "membrane")](params, seed)


if __name__ == "__main__":
    for r, m, a in bessel_modes(8):
        print(f"m={m} alpha={a:.4f} ratio={r:.3f}")
