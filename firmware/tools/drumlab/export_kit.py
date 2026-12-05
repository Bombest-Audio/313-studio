"""Export the picked drum options as the box's drum kit: baked tables, kit.json and app previews.

    cd firmware/tools && python3 -m drumlab.export_kit [--kit DIR] [--preview DIR]

Writes (defaults):
  firmware/CIRCUITPY/sounds/kit/<table>.wav   every table a picked voice plays, stored once (deduped by content):
                                              mono 16-bit PCM at 22,050 Hz, exactly the baked int16 table
  firmware/CIRCUITPY/sounds/kit/kit.json      the kit contract (below)
  firmware/CIRCUITPY/sounds/kit/CREDITS.txt   the licence notices the ported code asks to travel with it
  firmware/sounds-preview/<drum>.wav          boxsim render of each voice at root pitch, full length, level applied
and prints a RAM table (bytes per table and in total) and a loudness table.

kit.json:
  {"version": 1, "rate": 22050,
   "tables": {"<table>": {"file": "<table>.wav", "length": N, "loop_start": a, "loop_end": b}},
   "voices": {"<drum>": {"root_hz": f, "length_ms": L, "choke": "hats" | null, "level": g,
       "notes": [{"table": "<table>", "frequency": hz, "level": x,
                  "amp": null | LFO, "bend": null | LFO, "gate_ms": g, "release_ms": r,
                  "filter": null | {"mode": "LOW_PASS" | "HIGH_PASS" | "BAND_PASS", "hz": h, "q": q},
                  "ring": null | {"table": "<table>", "hz": h}}]}}}
  LFO = {"table": [33 ints], "rate": Hz, "scale": s, "offset": o, "phase_offset": p}, played once and interpolated.

How a hit plays (what boxsim/run_box.py does, and what the engine must do):
  Note.frequency = note frequency * ratio; Note.waveform = the table, looped from loop_start to loop_end.
  Note.amplitude = A * (LFO with scale * A and offset * A when amp is set, else the constant A), where
  A = note level * voice level * volume. Note.bend = the bend LFO as stored (octaves).
  Envelope(attack_time=0, decay_time=gate_ms / 1000, sustain_level=0, release_time=release_ms / 1000).
  filter -> synthio.Biquad(mode, hz, q). ring -> ring_waveform = that table, ring_frequency = hz.
  phase_offset is stored as drumlab made it (common.lead_phase, slightly negative): it cancels synthio's one-block
  LFO read-ahead, and the first read stays at or above table position 0.

A project recipe {"wave": "kit", "kit": <drum>, "pitch", "decay_ms", "volume", "tone_hz"} changes a hit like this
(play_plan() below is the reference):
  ratio = clamp(pitch / root_hz, 0.5, 2) multiplies every note frequency (not ring hz).
  decay_ms < length_ms: every note is released at decay_ms with a 20 ms release. Longer plays as baked.
  tone_hz > 0: LOW_PASS at min(tone_hz, 9700) Q 0.7 on notes that have no filter of their own.
  volume multiplies the voice level and every note level.

Voice levels balance the kit against the kick, which plays at level 1.0 (its table peaks at -1 dBFS). Every other
voice gets the level that puts it on the kick's short-term loudness (EBU R128 style: K-weighting-like pre-filter,
3 s window), or 3 dB under it for hats, cymbal and maracas, capped at 1.0 (and at the level where it would peak over
-1 dBFS). A voice that cannot reach its target sits at the cap and the table reports how far under it falls. The kit
never comes down as a whole: a quiet voice must not make the box quiet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from scipy import signal

from drumlab import bake, common
from drumlab.common import AMP_MAX, BOX_RATE, MAX_FILTER_HZ

HERE = os.path.dirname(os.path.abspath(__file__))
FIRMWARE = os.path.dirname(os.path.dirname(HERE))
KIT_DIR = os.path.join(FIRMWARE, "CIRCUITPY", "sounds", "kit")
PREVIEW_DIR = os.path.join(FIRMWARE, "sounds-preview")
CREDITS_SRC = os.path.join(HERE, "CREDITS")
UPY = os.path.join(HERE, "out", "upy-build", "upy-box")
RUN_BOX = os.path.join(HERE, "boxsim", "run_box.py")

# one drumlab option per drum (the designer's picks)
PICKS = {
    "kick": "K2", "snare": "S2", "clap": "CP1", "hat_closed": "HC2", "hat_open": "HO1", "cymbal": "CY1",
    "tom_low": "T2", "tom_mid": "T2", "tom_high": "T2", "conga_low": "CG1", "conga_mid": "CG1", "conga_high": "CG1",
    "rim": "R2", "clave": "CL2", "cowbell": "CB2a", "maracas": "SH1",
}
QUIETER = {"hat_closed": -3.0, "hat_open": -3.0, "cymbal": -3.0, "maracas": -3.0}   # dB against the kick
ALWAYS_TABLES = ("dc16",)       # shared builtins kept on the drive even when no picked voice plays them
RAM_FLAG_BYTES = 110 * 1024
PEAK_CEILING_DB = -1.0
LEVEL_MAX = 1.0                 # the highest voice level set_levels gives
SHORT_TERM_S = 3.0
KIT_RELEASE_MS = 20.0           # the release when decay_ms cuts a hit short
TONE_Q = 0.7
PITCH_RATIO_MIN, PITCH_RATIO_MAX = 0.5, 2.0
LFO_KEYS = ("table", "rate", "scale", "offset", "phase_offset")
NOTE_KEYS = ("table", "frequency", "level", "amp", "bend", "gate_ms", "release_ms", "filter", "ring")
VOICE_KEYS = ("root_hz", "length_ms", "choke", "level", "notes")
TABLE_KEYS = ("file", "length", "loop_start", "loop_end")


# ---- building the kit -----------------------------------------------------------------------------------------------

def _option(drum: str, oid: str) -> common.Option:
    from drumlab import options
    for o in options.all_options():
        if o.drum == drum and o.id == oid:
            return o
    raise KeyError(f"no drumlab option {oid} for {drum}")


def root_hz(voice: common.Voice) -> float:
    """The pitch a recipe's "pitch" is measured against: the model's own fundamental when it has one (f0, first
    membrane mode, first bar mode, lower cowbell tone, lowest metal partial, first rim resonance), else the centre of
    the first note's filter (noise voices: maracas), else the band a baked noise voice was rendered in (clap)."""
    for t in voice.tables:
        p = dict(t.meta.get("params", {}))
        if t.meta.get("model") == "cowbell":
            from drumlab.models import cowbell
            p = {**cowbell.DEFAULTS, **p}
        for k in ("f0_hz", "f01", "f", "f1", "base_hz"):
            if isinstance(p.get(k), (int, float)) and p[k] > 0:
                return round(float(p[k]), 3)
        if p.get("res"):
            return round(float(p["res"][0][0]), 3)
    for n in voice.notes:
        if n.filter:
            return round(float(n.filter["hz"]), 3)
    for t in voice.tables:
        hz = t.meta.get("params", {}).get("band_hz")
        if isinstance(hz, (int, float)) and hz > 0:
            return round(float(hz), 3)      # a baked noise voice (clap): the centre of the band it was rendered in
    raise ValueError("voice has no pitch to measure against")


def _lfo(d: dict | None) -> dict | None:
    if d is None:
        return None
    assert d.get("once", True) and d.get("interpolate", True), "kit LFOs are played once and interpolated"
    return {"table": [int(v) for v in d["table"]], "rate": round(float(d["rate"]), 9),
            "scale": round(float(d["scale"]), 9), "offset": round(float(d.get("offset", 0.0)), 9),
            "phase_offset": round(float(d.get("phase_offset", 0.0)), 9)}


def _hash(q: np.ndarray, side: dict) -> str:
    h = hashlib.sha256(q.astype("<i2").tobytes())
    h.update(f"{side['loop_start']}:{side['loop_end']}".encode())
    return h.hexdigest()


def build_kit(picks: dict = PICKS) -> tuple[dict, dict]:
    """-> (kit dict with every voice level 1.0, {table name: int16 array}). Tables are deduped by content: the first
    name a content is baked under is the one the kit uses."""
    by_hash, data, tables, voices = {}, {}, {}, {}

    def add(t: common.Table) -> tuple[str, dict]:
        q, side = bake.bake(t)
        h = _hash(q, side)
        if h in by_hash:
            name = by_hash[h]
        else:
            name = t.name
            assert name not in data, f"two different tables are both called {name!r}"
            by_hash[h] = name
            data[name] = q
            tables[name] = {"file": name + ".wav", "length": int(len(q)), "loop_start": int(side["loop_start"]),
                            "loop_end": int(side["loop_end"])}
        return name, side

    for drum in common.DRUMS:
        o = _option(drum, picks[drum])
        v = o.build()
        own = {t.name: t for t in v.tables}
        names, sides = {}, {}
        for n in v.notes:
            for tn in [n.table] + ([n.ring["table"]] if n.ring else []):
                if tn not in names:
                    names[tn], sides[tn] = add(own[tn] if tn in own else common.BUILTINS[tn])
        notes = []
        for n in v.notes:
            s = sides[n.table]
            if s["pack"] == "headloop":
                freq = s["loop_hz"] * n.ratio
            else:
                freq = BOX_RATE / (s["loop_end"] - s["loop_start"]) * n.ratio
            notes.append({
                "table": names[n.table],
                "frequency": round(freq, 6),
                "level": round(float(n.level), 6),
                "amp": _lfo(n.amp),
                "bend": _lfo(n.bend),
                "gate_ms": round(float(n.gate_ms), 3),
                "release_ms": round(float(n.release_ms), 3),
                "filter": ({"mode": n.filter["mode"], "hz": float(n.filter["hz"]), "q": float(n.filter["q"])}
                           if n.filter else None),
                "ring": {"table": names[n.ring["table"]], "hz": round(float(n.ring["hz"]), 6)} if n.ring else None,
            })
        voices[drum] = {"root_hz": root_hz(v), "length_ms": int(math.ceil(max(n.gate_ms for n in v.notes))),
                        "choke": o.choke, "level": 1.0, "notes": notes}
    for b in ALWAYS_TABLES:
        add(common.BUILTINS[b])
    return {"version": 1, "rate": BOX_RATE, "tables": tables, "voices": voices}, data


# ---- validation -----------------------------------------------------------------------------------------------------

def _check_lfo(d, where: str) -> None:
    if d is None:
        return
    assert isinstance(d, dict) and set(d) == set(LFO_KEYS), f"{where}: LFO keys"
    assert isinstance(d["table"], list) and len(d["table"]) >= 2, f"{where}: LFO table"
    assert all(isinstance(v, int) and -32768 <= v <= 32767 for v in d["table"]), f"{where}: LFO table values"
    assert d["rate"] > 0, f"{where}: LFO rate"
    for k in ("scale", "offset", "phase_offset"):
        assert isinstance(d[k], (int, float)), f"{where}: LFO {k}"
    # the first read is at phase rate * (1 block) + phase_offset; it must not fall below table position 0
    first = d["rate"] * common.BLOCK / BOX_RATE + d["phase_offset"]
    assert first >= 0, f"{where}: phase_offset {d['phase_offset']} reads before the table"


def note_peak(n: dict) -> float:
    """The largest Note.amplitude this note asks for at voice level 1 and volume 1."""
    a = n["amp"]
    if a is None:
        return abs(n["level"])
    return max(abs(v / 32768.0 * a["scale"] + a["offset"]) for v in a["table"]) * n["level"]


def validate_kit(kit: dict, kit_dir: str | None = None) -> None:
    """Raise AssertionError unless `kit` follows the contract exactly. With kit_dir, also check every table file."""
    assert set(kit) == {"version", "rate", "tables", "voices"}, sorted(kit)
    assert kit["version"] == 1 and kit["rate"] == BOX_RATE
    for name, t in kit["tables"].items():
        assert set(t) == set(TABLE_KEYS), (name, sorted(t))
        assert t["file"] == name + ".wav", name
        assert 0 < t["length"] <= common.MAX_TABLE, name
        assert 0 <= t["loop_start"] < t["loop_end"] <= t["length"], name
    assert list(kit["voices"]) == list(common.DRUMS), list(kit["voices"])
    for drum, v in kit["voices"].items():
        assert set(v) == set(VOICE_KEYS), (drum, sorted(v))
        assert v["root_hz"] > 0 and isinstance(v["length_ms"], int) and v["length_ms"] > 0, drum
        assert v["choke"] in (None, "hats"), drum
        assert 0 < v["level"] <= 4.0, drum
        assert 1 <= len(v["notes"]) <= 3, drum
        for i, n in enumerate(v["notes"]):
            w = f"{drum} note {i}"
            assert set(n) == set(NOTE_KEYS), (w, sorted(n))
            assert n["table"] in kit["tables"], w
            assert n["frequency"] > 0 and n["level"] > 0, w
            assert n["gate_ms"] > 0 and n["release_ms"] > 0, w
            assert n["gate_ms"] <= v["length_ms"], w
            _check_lfo(n["amp"], w + " amp")
            _check_lfo(n["bend"], w + " bend")
            f = n["filter"]
            if f is not None:
                assert set(f) == {"mode", "hz", "q"} and f["mode"] in common.FILTER_MODES, w
                assert 20 <= f["hz"] <= MAX_FILTER_HZ and 0.1 <= f["q"] <= 20, w
            r = n["ring"]
            if r is not None:
                assert set(r) == {"table", "hz"} and r["table"] in kit["tables"] and r["hz"] > 0, w
                # synthio skips a ring whose step passes half the main table's loop (plays the dry carrier)
                rt = kit["tables"][r["table"]]
                step = r["hz"] * (rt["loop_end"] - rt["loop_start"]) / BOX_RATE
                assert step <= kit["tables"][n["table"]]["loop_end"] / 2, w
            assert note_peak(n) * v["level"] <= AMP_MAX + 1e-9, f"{w}: amplitude over what synthio plays"
        if v["choke"] == "hats":
            assert drum in ("hat_closed", "hat_open"), drum
    if kit_dir is not None:
        for name, t in kit["tables"].items():
            q = read_table(os.path.join(kit_dir, t["file"]))
            assert len(q) == t["length"], (name, len(q), t["length"])


def read_table(path: str) -> np.ndarray:
    """A kit table WAV -> its int16 samples. Asserts mono 16-bit 22,050 Hz."""
    import wave
    with wave.open(path, "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, BOX_RATE), path
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int16)


# ---- playing a recipe through boxsim --------------------------------------------------------------------------------

def play_plan(kit: dict, kit_dir: str, drum: str, pitch: float | None = None, decay_ms: float | None = None,
              volume: float = 1.0, tone_hz: float = 0.0, length_ms: float | None = None) -> dict:
    """A boxsim plan (boxsim/run_box.py schema) for one hit of a kit recipe, built from kit.json and its WAVs only.
    The reference for the recipe semantics in the module docstring."""
    v = kit["voices"][drum]
    ratio = 1.0 if pitch is None else min(PITCH_RATIO_MAX, max(PITCH_RATIO_MIN, pitch / v["root_hz"]))
    a_voice = v["level"] * volume
    cut = decay_ms is not None and decay_ms < v["length_ms"]
    notes, used = [], set()
    for n in v["notes"]:
        a = n["level"] * a_voice
        amp = a
        if n["amp"] is not None:
            amp = dict(n["amp"], scale=n["amp"]["scale"] * a, offset=n["amp"]["offset"] * a, once=True,
                       interpolate=True)
        bend = dict(n["bend"], once=True, interpolate=True) if n["bend"] is not None else None
        filt = n["filter"]
        if filt is None and tone_hz and tone_hz > 0:
            filt = {"mode": "LOW_PASS", "hz": min(float(tone_hz), MAX_FILTER_HZ), "q": TONE_Q}
        notes.append({"table": n["table"], "frequency": n["frequency"] * ratio, "amplitude": amp, "bend": bend,
                      "envelope": common.gate(n["gate_ms"], KIT_RELEASE_MS if cut else n["release_ms"]),
                      "filter": filt, "ring": dict(n["ring"]) if n["ring"] else None})
        used.add(n["table"])
        if n["ring"]:
            used.add(n["ring"]["table"])
    tables = {}
    for name in used:
        t = kit["tables"][name]
        tables[name] = {"path": os.path.abspath(os.path.join(kit_dir, t["file"])), "loop_start": t["loop_start"],
                        "loop_end": t["loop_end"], "length": t["length"]}
    event = {"sample": 0, "voice": drum}
    if cut:
        event["release_after"] = int(round(decay_ms * BOX_RATE / 1000.0))
    n = int(math.ceil((length_ms if length_ms is not None else v["length_ms"]) * BOX_RATE / 1000.0))
    return {"rate": BOX_RATE, "length": n, "tables": tables,
            "voices": {drum: {"notes": notes, "choke": v["choke"]}}, "chokes": {}, "events": [event]}


def run_boxsim(plan: dict) -> np.ndarray:
    """Render a plan through the fork's synthio. -> float samples at BOX_RATE, exactly plan["length"] long."""
    with tempfile.TemporaryDirectory() as d:
        pp, raw = os.path.join(d, "plan.json"), os.path.join(d, "out.raw")
        with open(pp, "w") as f:
            json.dump(plan, f)
        r = subprocess.run([UPY, "-X", "heapsize=64M", RUN_BOX, pp, raw], capture_output=True, text=True,
                           timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"boxsim failed: {r.stdout[-800:]} {r.stderr[-800:]}")
        y = np.fromfile(raw, "<i2").astype(np.float64) / 32768.0
    return y[: plan["length"]]


# ---- loudness -------------------------------------------------------------------------------------------------------

def _biquad(kind: str, fc: float, q: float, gain_db: float, rate: int) -> tuple[np.ndarray, np.ndarray]:
    a_ = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc / rate
    al = math.sin(w0) / (2.0 * q)
    c = math.cos(w0)
    if kind == "high_shelf":
        s = 2.0 * math.sqrt(a_) * al
        b = [a_ * ((a_ + 1) + (a_ - 1) * c + s), -2 * a_ * ((a_ - 1) + (a_ + 1) * c), a_ * ((a_ + 1) + (a_ - 1) * c - s)]
        a = [(a_ + 1) - (a_ - 1) * c + s, 2 * ((a_ - 1) - (a_ + 1) * c), (a_ + 1) - (a_ - 1) * c - s]
    else:
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
        a = [1 + al, -2 * c, 1 - al]
    return np.array(b) / a[0], np.array(a) / a[0]


K_HIGH_PASS_HZ = 60.0           # the K-weighting-like pre-filter's high-pass (BS.1770's RLB sits at 38 Hz)


def k_weight(x: np.ndarray, rate: int = BOX_RATE) -> np.ndarray:
    """A K-weighting-like pre-filter: the BS.1770 shelf (+4 dB above about 1.5 kHz), then a 2nd-order Butterworth
    high-pass at 60 Hz instead of BS.1770's 38 Hz, so a kick's sub energy (which small speakers barely play) does not
    set the whole kit's balance."""
    b, a = _biquad("high_shelf", 1500.0, 1 / math.sqrt(2), 4.0, rate)
    y = signal.lfilter(b, a, x)
    b, a = _biquad("high_pass", K_HIGH_PASS_HZ, 1 / math.sqrt(2), 0.0, rate)
    return signal.lfilter(b, a, y)


def short_term_lufs(x: np.ndarray, rate: int = BOX_RATE) -> float:
    """The loudest 3 s window (100 ms steps) of x, in LUFS (-0.691 + 10 log10 of the K-weighted mean square). A hit
    shorter than 3 s gets its whole energy over 3 s."""
    w = int(SHORT_TERM_S * rate)
    y = k_weight(np.concatenate([np.asarray(x, dtype=np.float64), np.zeros(w)]), rate) ** 2
    cs = np.concatenate([[0.0], np.cumsum(y)])
    starts = np.arange(0, max(1, len(y) - w + 1), int(0.1 * rate))
    e = float(np.max(cs[starts + w] - cs[starts])) / w
    return -0.691 + 10.0 * math.log10(max(e, 1e-20))


def set_levels(kit: dict, loud_at_1: dict, peak_at_1: dict) -> tuple[dict, dict]:
    """Every voice's level from its loudness and peak at level 1. -> (levels, shortfall in dB under target).

    The kick stays at 1.0. Every other voice wants the gain that puts it on its target (the kick's loudness, or
    QUIETER under it), capped at LEVEL_MAX and at the gain that would peak it over PEAK_CEILING_DB. A capped voice
    sits under its target by the shortfall; nothing else moves to make up for it. Levels at or under 1.0 never ask
    synthio for more amplitude than the notes' own levels already do (NoteSpec checks those)."""
    levels, short = {}, {}
    for d in kit["voices"]:
        if d == "kick":
            want = 1.0
        else:
            want = common.undb(loud_at_1["kick"] + QUIETER.get(d, 0.0) - loud_at_1[d])
        cap = min(LEVEL_MAX, common.undb(PEAK_CEILING_DB) / max(peak_at_1[d], 1e-9))
        g = math.floor(min(want, cap) * 10000) / 10000.0
        levels[d] = g
        short[d] = common.db(want / cap) if want > cap else 0.0
    return levels, short


# ---- files ----------------------------------------------------------------------------------------------------------

def kit_json_text(kit: dict) -> str:
    """kit.json with one table or one voice per line: small to parse on the box, still readable in a diff."""
    c = lambda o: json.dumps(o, separators=(",", ":"))   # noqa: E731
    lines = ['{"version":%d,"rate":%d,' % (kit["version"], kit["rate"]), '"tables":{']
    tn = list(kit["tables"])
    lines += [f"{c(k)}:{c(kit['tables'][k])}" + ("," if i < len(tn) - 1 else "") for i, k in enumerate(tn)]
    lines += ["},", '"voices":{']
    vn = list(kit["voices"])
    lines += [f"{c(k)}:{c(kit['voices'][k])}" + ("," if i < len(vn) - 1 else "") for i, k in enumerate(vn)]
    lines += ["}}"]
    return "\n".join(lines) + "\n"


def credits_text(src: str = CREDITS_SRC) -> str:
    """The licence notices from drumlab's CREDITS (copyright line and permission text of each), with no file lists."""
    with open(src) as f:
        parts = f.read().split("-" * 96)
    notices = []
    for p in parts[1:]:
        lines = p.strip("\n").splitlines()
        i = next(j for j, ln in enumerate(lines) if ln.startswith("Copyright"))
        notices.append("\n".join(lines[i:]).strip())
    head = ("The drum sounds in this folder were made with code that is partly ported from the open-source software\n"
            "under the notices below. Their licences ask that these notices go with the sounds.\n")
    return head + "".join("\n" + "-" * 72 + "\n" + n + "\n" for n in notices)


def _clear(d: str, ext: tuple) -> None:
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith(ext):
                os.remove(os.path.join(d, f))


def write_kit(kit: dict, data: dict, kit_dir: str) -> None:
    os.makedirs(kit_dir, exist_ok=True)
    _clear(kit_dir, (".wav", ".json", ".txt"))
    for name, t in kit["tables"].items():
        common.write_wav(os.path.join(kit_dir, t["file"]), data[name], BOX_RATE)
    with open(os.path.join(kit_dir, "kit.json"), "w") as f:
        f.write(kit_json_text(kit))
    with open(os.path.join(kit_dir, "CREDITS.txt"), "w") as f:
        f.write(credits_text())


def ram_report(kit: dict) -> tuple[list, int]:
    rows = [(name, 2 * t["length"]) for name, t in kit["tables"].items()]
    return rows, sum(b for _, b in rows)


# ---- main -----------------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--kit", default=KIT_DIR, help="the box drive's kit folder")
    ap.add_argument("--preview", default=PREVIEW_DIR, help="where the app previews go")
    a = ap.parse_args(argv)
    if not os.access(UPY, os.X_OK):
        print(f"upy-box not found at {UPY}; build it first", file=sys.stderr)
        return 1
    kit, data = build_kit()
    with tempfile.TemporaryDirectory() as tmp:
        write_kit(kit, data, tmp)
        loud1, peak1 = {}, {}
        for d in kit["voices"]:
            y = run_boxsim(play_plan(kit, tmp, d))
            loud1[d], peak1[d] = short_term_lufs(y), float(np.max(np.abs(y)))
    levels, short = set_levels(kit, loud1, peak1)
    for d, g in levels.items():
        kit["voices"][d]["level"] = g
    validate_kit(kit)
    write_kit(kit, data, a.kit)
    validate_kit(json.load(open(os.path.join(a.kit, "kit.json"))), a.kit)

    os.makedirs(a.preview, exist_ok=True)
    _clear(a.preview, (".wav",))
    final = json.load(open(os.path.join(a.kit, "kit.json")))
    print(f"{'drum':12s} {'option':6s} {'level':>7s} {'LUFS-S':>7s} {'vs kick':>8s} {'target':>7s} {'short':>6s} "
          f"{'peak dBFS':>9s} {'length':>7s}")
    kick = None
    worst = 0.0
    for d in final["voices"]:
        y = run_boxsim(play_plan(final, a.kit, d))
        common.write_wav(os.path.join(a.preview, d + ".wav"), y, BOX_RATE)
        lu = short_term_lufs(y)
        kick = lu if d == "kick" else kick
        off = lu - kick - QUIETER.get(d, 0.0)
        capped = final["voices"][d]["level"] >= LEVEL_MAX or short[d] > 0
        # a capped voice may sit under its target (that is the shortfall); no voice may sit over it
        worst = max(worst, off if capped else abs(off))
        print(f"{d:12s} {PICKS[d]:6s} {final['voices'][d]['level']:7.4f} {lu:7.2f} {lu - kick:+8.2f} "
              f"{QUIETER.get(d, 0.0):+7.1f} {-short[d]:+6.2f} {common.db(float(np.max(np.abs(y)))):9.2f} "
              f"{final['voices'][d]['length_ms']:5d}ms")
    print(f"worst miss against the loudness target (voices that can reach it) {worst:.2f} dB")

    rows, total = ram_report(final)
    print(f"\n{'table':20s} {'samples':>8s} {'bytes':>8s}")
    for name, b in sorted(rows, key=lambda r: -r[1]):
        print(f"{name:20s} {b // 2:8d} {b:8d}")
    flag = "  OVER the 110 KB target" if total > RAM_FLAG_BYTES else ""
    print(f"{'total':20s} {total // 2:8d} {total:8d}  ({total / 1024:.1f} KB){flag}")
    print(f"\nwrote {a.kit} and {a.preview}")
    if worst > 3.0:
        print("a voice misses its loudness target by more than 3 dB", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
