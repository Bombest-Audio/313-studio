"""Bake drum tables for the box: resample, clean, pack, normalise and dither to int16 at the box rate.

bake(table)            -> (int16 array at BOX_RATE, sidecar dict)
bake_voice(voice, dir) -> writes <name>.wav + <name>.json for every table the voice uses (builtins included) and
                          returns a plan fragment for boxsim/run_box.py (schema at the top of that file).
make_plan(...)         -> a whole plan: several voice fragments, events and a render length.

Steps for one table:
  1. rate MODEL_RATE -> BOX_RATE with resample_poly(x, 147, 320) (48,000 * 147 / 320 = 22,050).
  2. 20 Hz DC block (2nd-order Butterworth high-pass, run forward only so the attack stays causal). Only for
     tables rendered at another rate (model renders): tables authored at BOX_RATE are taken as meant, since tier-A
     envelope tables used as a main waveform are one-sided on purpose.
  3. 'oneshot' only: trim after the last sample above -60 dB of the peak, then a short raised-cosine fade-out.
  4. pack:
       oneshot   LEAD_ZEROS zeros + body + ZERO_TAIL zeros; the loop points sit on the zero tail.
       headloop  LEAD_ZEROS zeros + head_ms of render + exactly one cycle at loop_hz. The cycle length is rounded to
                 whole samples and loop_hz retuned to match (sidecar 'loop_hz' is the retuned value). The cycle is
                 read from the render at the head end, decay-compensated and tilt-corrected so it wraps cleanly, and
                 the last xfade_ms of the head crossfades into the cycle's periodic extension, so both seams are
                 continuous.
       loop      the whole table loops, as authored (already at BOX_RATE).
  5. assert the packed length <= MAX_TABLE.
  6. normalise the peak to peak_db (unless None).
  7. TPDF dither (+-1 LSB, seeded by the table name) to int16. Padding zeros stay exact zeros, and 'loop' tables
     are not dithered (they are authored at the box rate; dc16 must stay a true constant).
"""
from __future__ import annotations

import math
import os
import zlib

import numpy as np
from scipy import signal

from drumlab import common
from drumlab.common import BOX_RATE, LEAD_ZEROS, MAX_TABLE, MODEL_RATE, ZERO_TAIL

DC_HZ = 20.0
TRIM_DB = -60.0
FADE_MS = 3.0


# ---- steps ----------------------------------------------------------------------------------------------------------

def resample_to_box(x: np.ndarray, rate: int) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if rate == BOX_RATE:
        return x.copy()
    if rate == MODEL_RATE:
        return signal.resample_poly(x, 147, 320)
    g = math.gcd(BOX_RATE, int(rate))
    return signal.resample_poly(x, BOX_RATE // g, int(rate) // g)


def dc_block(x: np.ndarray, rate: int = BOX_RATE, hz: float = DC_HZ) -> np.ndarray:
    sos = signal.butter(2, hz, "highpass", fs=rate, output="sos")
    return signal.sosfilt(sos, x)


def trim(x: np.ndarray, floor_db: float = TRIM_DB) -> np.ndarray:
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if peak <= 0:
        return x[:1] * 0
    idx = np.nonzero(np.abs(x) >= peak * common.undb(floor_db))[0]
    return x[: int(idx[-1]) + 1]


def fade_out(x: np.ndarray, ms: float = FADE_MS, rate: int = BOX_RATE) -> np.ndarray:
    n = min(len(x), max(1, int(round(ms * rate / 1000.0))))
    w = 0.5 * (1.0 + np.cos(np.pi * (np.arange(1, n + 1) / n)))   # ends at exactly 0
    y = x.copy()
    y[-n:] *= w
    return y


def _interp(x: np.ndarray, pos: np.ndarray) -> np.ndarray:
    """Cubic (Catmull-Rom) read of x at fractional positions."""
    i = np.floor(pos).astype(int)
    f = pos - i
    xp = np.concatenate([[x[0]], x, [x[-1], x[-1]]])
    i = i + 1
    p0, p1, p2, p3 = xp[i - 1], xp[i], xp[i + 1], xp[i + 2]
    return p1 + 0.5 * f * (p2 - p0 + f * (2 * p0 - 5 * p1 + 4 * p2 - p3 + f * (3 * (p1 - p2) + p3 - p0)))


def make_cycle(x: np.ndarray, start: int, loop_hz: float) -> tuple[np.ndarray, float]:
    """One cycle of x (at BOX_RATE) beginning at `start`, `L` whole samples long, made to wrap cleanly.
    Returns (cycle, retuned loop_hz)."""
    period = BOX_RATE / loop_hz
    L = max(2, int(round(period)))
    need = int(math.ceil(2 * period)) + 4
    if start + need > len(x):
        x = np.concatenate([x, np.zeros(start + need - len(x))])
    seg0 = x[start: start + int(round(period))]
    seg1 = x[start + int(round(period)): start + 2 * int(round(period))]
    r0 = math.sqrt(float(np.mean(seg0 ** 2)) + 1e-30)
    r1 = math.sqrt(float(np.mean(seg1 ** 2)) + 1e-30)
    decay = min(1.0, r1 / r0) if r0 > 1e-9 and r1 > 1e-9 else 1.0      # per-period amplitude ratio
    pos = start + np.arange(L + 1) * (period / L)                          # one true period squeezed into L samples
    c = _interp(x, pos)
    c *= decay ** (-np.arange(L + 1) / L)                                  # undo the decay across the period
    c = c[:L] - (c[L] - c[0]) * np.arange(L) / L                           # remove what is left of the wrap step
    return c, BOX_RATE / L


def pack(x: np.ndarray, t: common.Table) -> tuple[np.ndarray, int, int, float]:
    """-> (packed float table, loop_start, loop_end, root_hz). Includes the lead zeros."""
    lead = np.zeros(LEAD_ZEROS)
    if t.pack == "oneshot":
        body = fade_out(trim(x))
        y = np.concatenate([lead, body, np.zeros(ZERO_TAIL)])
        return y, len(y) - ZERO_TAIL, len(y), BOX_RATE / ZERO_TAIL
    if t.pack == "headloop":
        head_n = max(1, int(round(t.head_ms * BOX_RATE / 1000.0)))
        cyc, hz = make_cycle(x, head_n, t.loop_hz)
        L = len(cyc)
        head = np.concatenate([x[:head_n], np.zeros(max(0, head_n - len(x)))])[:head_n].copy()
        xf = min(head_n, max(1, int(round(t.xfade_ms * BOX_RATE / 1000.0))))
        # the cycle's periodic extension over the crossfade region: sample head_n - xf + j has phase (j - xf) mod L
        ext = cyc[np.mod(np.arange(xf) - xf, L)]
        w = (np.arange(1, xf + 1) / xf)                                      # reaches 1 on the last head sample
        head[-xf:] = head[-xf:] * (1.0 - w) + ext * w
        y = np.concatenate([lead, head, cyc])
        return y, LEAD_ZEROS + head_n, len(y), hz
    # 'loop'
    return x.copy(), 0, len(x), BOX_RATE / len(x)


def tpdf_dither(y: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    d = rng.uniform(-0.5, 0.5, len(y)) + rng.uniform(-0.5, 0.5, len(y))   # +-1 LSB triangular
    q = np.round(y * common.INT16_MAX + d)
    return np.clip(q, -32768, common.INT16_MAX).astype(np.int16)


def _seed(name: str) -> int:
    return zlib.crc32(name.encode()) & 0x7FFFFFFF


# ---- one table ------------------------------------------------------------------------------------------------------

def bake(table: common.Table) -> tuple[np.ndarray, dict]:
    x = resample_to_box(table.data, table.rate)
    if table.rate != BOX_RATE:
        # model renders only: tables authored at BOX_RATE (tier-A envelope tables used as a main waveform, loops)
        # can be deliberately one-sided, and a DC block would bend them
        x = dc_block(x)
    y, ls, le, root = pack(x, table)
    assert len(y) <= MAX_TABLE, (f"table {table.name!r} packs to {len(y)} samples at {BOX_RATE} Hz, over MAX_TABLE "
                                 f"{MAX_TABLE}; shorten the render or use 'headloop'")
    if table.peak_db is not None:
        pk = float(np.max(np.abs(y)))
        if pk > 0:
            y = y * (common.undb(table.peak_db) / pk)
    if table.pack == "loop":
        q = common.to_int16(y)
    else:
        q = tpdf_dither(y, _seed(table.name))
        q[:LEAD_ZEROS] = 0
        if table.pack == "oneshot":
            q[ls:] = 0
    f = q.astype(np.float64) / 32768.0
    body = f[LEAD_ZEROS:ls] if table.pack == "oneshot" else f
    side = {
        "name": table.name,
        "pack": table.pack,
        "rate": BOX_RATE,
        "root_hz": root,
        "loop_hz": root if table.pack == "headloop" else None,
        "loop_hz_asked": table.loop_hz if table.pack == "headloop" else None,
        "loop_start": int(ls),
        "loop_end": int(le),
        "length": int(len(q)),
        "ram_bytes": int(2 * len(q)),
        "peak_db": round(common.db(float(np.max(np.abs(f))) if len(f) else 0.0), 2),
        "rms_db": round(common.db(math.sqrt(float(np.mean(body ** 2))) if len(body) else 0.0), 2),
        "model": {k: v for k, v in table.meta.items() if k != "licence"},
        "licence": table.meta.get("licence", "original"),
    }
    return q, side


# ---- a voice --------------------------------------------------------------------------------------------------------

def _lfo(d: dict | None, level: float = 1.0) -> dict | None:
    if d is None:
        return None
    o = dict(d)
    o["scale"] = float(d["scale"]) * level
    o["offset"] = float(d.get("offset", 0.0)) * level
    o["table"] = [int(v) for v in d["table"]]
    return o


def note_plan(n: common.NoteSpec, tables: dict) -> dict:
    t = tables[n.table]
    if t["pack"] == "headloop":
        freq = t["loop_hz"] * n.ratio
    else:
        freq = BOX_RATE / (t["loop_end"] - t["loop_start"]) * n.ratio
    return {
        "table": n.table,
        "frequency": freq,
        "amplitude": _lfo(n.amp, n.level) if n.amp else float(n.level),
        "bend": _lfo(n.bend),
        "envelope": common.gate(n.gate_ms, n.release_ms),
        "filter": dict(n.filter) if n.filter else None,
        "ring": ({"table": n.ring["table"], "hz": float(n.ring["hz"])} if n.ring else None),
    }


def bake_voice(voice: common.Voice, outdir: str, name: str = "voice", choke: str | None = None,
               prefix: str = "") -> dict:
    """Bake every table of `voice` (and every builtin its notes use) into outdir. Returns a plan fragment:
    {'tables': {...}, 'voices': {name: {'notes': [...], 'choke': choke}}}. `prefix` namespaces table files so
    several voices can share one directory."""
    os.makedirs(outdir, exist_ok=True)
    own = {t.name: t for t in voice.tables}
    used = {n.table for n in voice.notes} | {n.ring["table"] for n in voice.notes if n.ring}
    todo = dict(own)
    for u in used:
        if u not in todo:
            assert u in common.BUILTINS, f"note uses unknown table {u!r}"
            todo[u] = common.BUILTINS[u]
    tables, sides = {}, {}
    for tname, t in todo.items():
        q, side = bake(t)
        key = tname if tname in common.BUILTINS and tname not in own else prefix + tname
        path = os.path.join(outdir, key + ".wav")
        common.write_wav(path, q, BOX_RATE)
        common.write_json(os.path.join(outdir, key + ".json"), side)
        tables[tname] = {"key": key, "path": os.path.abspath(path), "loop_start": side["loop_start"],
                         "loop_end": side["loop_end"], "length": side["length"], "pack": side["pack"],
                         "loop_hz": side["loop_hz"]}
        sides[tname] = side
    notes = []
    for n in voice.notes:
        p = note_plan(n, tables)
        p["table"] = tables[n.table]["key"]
        if p["ring"]:
            p["ring"]["table"] = tables[n.ring["table"]]["key"]
        notes.append(p)
    out_tables = {v["key"]: {k: v[k] for k in ("path", "loop_start", "loop_end", "length")} for v in tables.values()}
    ram = sum(sides[t]["ram_bytes"] for t in own)
    return {"tables": out_tables, "voices": {name: {"notes": notes, "choke": choke}},
            "sidecars": {tables[k]["key"]: s for k, s in sides.items()}, "ram_bytes": ram}


def vary(fragment: dict, pitch_st: float = 0.0, length: float = 1.0) -> dict:
    """A copy of a plan fragment played `pitch_st` semitones away and `length` times as long: every note frequency
    scales by 2**(st/12); the gate, release and LFO durations scale by `length` (LFO rates and phase offsets by
    1/length)."""
    import copy
    f = copy.deepcopy(fragment)
    r = 2.0 ** (pitch_st / 12.0)
    for v in f["voices"].values():
        for n in v["notes"]:
            n["frequency"] *= r
            n["envelope"]["decay"] *= length
            n["envelope"]["release"] *= length
            for k in ("amplitude", "bend"):
                if isinstance(n[k], dict):
                    n[k]["rate"] /= length
                    n[k]["phase_offset"] = n[k].get("phase_offset", 0.0) / length   # one block of a longer LFO
    return f


def make_plan(fragments: list[dict], events: list[dict], length: int, chokes: dict | None = None) -> dict:
    """Merge voice fragments into one plan. events: [{'sample', 'voice', 'release_after'?}] (snapped to GRID here).
    Choke groups come from each voice's 'choke' unless `chokes` is given."""
    tables, voices = {}, {}
    for fr in fragments:
        tables.update(fr["tables"])
        voices.update(fr["voices"])
    if chokes is None:
        chokes = {}
        for vn, v in voices.items():
            if v.get("choke"):
                chokes.setdefault(v["choke"], []).append(vn)
    ev = []
    for e in events:
        s = int(round(e["sample"] / common.GRID)) * common.GRID
        d = {"sample": s, "voice": e["voice"]}
        if e.get("release_after") is not None:
            d["release_after"] = int(e["release_after"])
        ev.append(d)
    ev.sort(key=lambda d: d["sample"])
    return {"rate": BOX_RATE, "length": int(length), "tables": tables, "voices": voices, "chokes": chokes,
            "events": ev}
