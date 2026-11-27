"""Build, bake and render every drum option, then write blind A/B files, variants, kit loops and metrics.

    cd firmware/tools && python3 -m drumlab.audition [--drums kick,snare] [--out DIR] [--pick kick=K2 ...]

Per drum (DIR/<drum>/):
  ab.wav, ab_small.wav    every version of every option, loudness-matched (RMS over the first 300 ms), 0.6 s apart,
                          in a seeded shuffled order, at 48 kHz. Versions: 'ref' (the option's ideal 48 kHz render,
                          when it has one), 'box' (boxsim at 22,050 Hz through the fork's synthio, resampled up), and
                          'pr72' (today's PR-72 starter-kit recipe through the same synthio, when it rendered).
                          ab_small.wav is the same through a small-speaker curve (HP 180 Hz 2nd order, +4 dB at 300 Hz).
  ab_key.json, ab_key.txt slot -> option id, tier, version, start time.
  variants/<id>_{pitch-3,pitch+0,pitch+3,len50}.wav   boxsim renders at 22,050 Hz.
  tables/                 the baked tables, sidecars and plans.
DIR/kit/                  starter and busy loops (box at 22,050 Hz; ref at 48 kHz from the references when present).
DIR/metrics.csv           per option and version: T60, attack, centroid, noise periodicity, block-step ripple, RAM.
DIR/pr72/                 PR-72's sound.py and project.json and their per-pad renders (skipped with a warning when
                          that branch or render is not available).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import zlib

import numpy as np
from scipy import signal

from drumlab import bake, common
from drumlab.common import BOX_RATE, GRID, MODEL_RATE

HERE = os.path.dirname(os.path.abspath(__file__))
UPY = os.path.join(HERE, "out", "upy-build", "upy-box")
RUN_BOX = os.path.join(HERE, "boxsim", "run_box.py")
PR72_REF = "origin/feature/noise-pads-and-pad-names"
GAP_S = 0.6
MATCH_MS = 300.0
TARGET_RMS_DB = -20.0
MAX_RENDER_S = 4.0
BPM = 100.0


# ---- rendering ------------------------------------------------------------------------------------------------------

def run_upy(plan: dict, workdir: str, tag: str) -> np.ndarray:
    """Render a plan through boxsim. Returns float samples at BOX_RATE (synthio output, int16 / 32768)."""
    os.makedirs(workdir, exist_ok=True)
    pp = os.path.join(workdir, tag + ".plan.json")
    raw = os.path.join(workdir, tag + ".raw")
    with open(pp, "w") as f:
        json.dump(plan, f)
    r = subprocess.run([UPY, "-X", "heapsize=64M", RUN_BOX, pp, raw], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"boxsim failed on {tag}: {r.stdout[-800:]} {r.stderr[-800:]}")
    y = np.fromfile(raw, "<i2").astype(np.float64) / 32768.0
    os.remove(raw)
    return y


def voice_seconds(fragment: dict) -> float:
    s = 0.0
    for v in fragment["voices"].values():
        for n in v["notes"]:
            s = max(s, n["envelope"]["attack"] + n["envelope"]["decay"] + n["envelope"]["release"])
    return min(MAX_RENDER_S, s + 0.1)


def render_hit(fragment: dict, workdir: str, tag: str, pitch_st: float = 0.0, length: float = 1.0) -> np.ndarray:
    fr = bake.vary(fragment, pitch_st, length) if (pitch_st or length != 1.0) else fragment
    vname = next(iter(fr["voices"]))
    n = int(voice_seconds(fr) * BOX_RATE)
    plan = bake.make_plan([fr], [{"sample": 0, "voice": vname}], n)
    return run_upy(plan, workdir, tag)


def up48(y: np.ndarray) -> np.ndarray:
    return signal.resample_poly(y, 320, 147)


# ---- analysis -------------------------------------------------------------------------------------------------------

def rms_head(x: np.ndarray, rate: int, ms: float = MATCH_MS) -> float:
    seg = x[: max(1, int(rate * ms / 1000.0))]
    return math.sqrt(float(np.mean(seg ** 2)) + 1e-20)


def envelope(x: np.ndarray, rate: int) -> np.ndarray:
    """Amplitude envelope: |analytic signal|, low-passed at 400 Hz (keeps the 86 Hz block steps, drops the carrier
    ripple of anything but the lowest kicks)."""
    if len(x) < 64:
        return np.abs(x)
    env = np.abs(signal.hilbert(x))
    return np.maximum(signal.sosfiltfilt(signal.butter(2, 400, "lowpass", fs=rate, output="sos"), env), 0.0)


def metrics(x: np.ndarray, rate: int) -> dict:
    """T60_ms: 5 ms RMS envelope peak to the first point 60 dB under it. attack_ms: envelope 10% to 90% of its peak.
    centroid_hz: spectral centroid of the first 200 ms. noise_periodicity: highest normalised autocorrelation of the
    2 kHz high-passed first 500 ms at lags 5-100 ms (fresh noise ~0; a short noise table read in a repeating order
    shows a peak). block_ripple_db: the envelope's component at the 256-sample control rate (86.13 Hz) relative to
    the de-trended envelope, from the peak down to -40 dB (stepped gain shows here; a smooth decay does not)."""
    env = envelope(x, rate)
    if not len(env) or float(np.max(env)) <= 0:
        return {"T60_ms": float("nan"), "attack_ms": float("nan"), "centroid_hz": float("nan"),
                "noise_periodicity": float("nan"), "block_ripple_db": float("nan")}
    ip = int(np.argmax(env))
    pk = float(env[ip])
    # T60 from a 5 ms RMS envelope: sparse sounds (shaker collisions, clap bursts) dip under -60 dB between
    # impulses in the 400 Hz envelope long before the sound is over. A render that stops early counts as silent
    # after its end, so a reference cut short still gets a T60 (its own length).
    w = max(1, int(0.005 * rate))
    xe = np.concatenate([x, np.zeros(int(0.1 * rate))])
    re = np.sqrt(np.convolve(xe ** 2, np.ones(w) / w, "same"))
    jp = int(np.argmax(re))
    below = np.nonzero(re[jp:] < float(re[jp]) * 1e-3)[0]
    t60 = below[0] * 1000.0 / rate if len(below) else float("nan")
    i10 = int(np.nonzero(env[: ip + 1] >= 0.1 * pk)[0][0])
    i90 = int(np.nonzero(env[: ip + 1] >= 0.9 * pk)[0][0])
    attack = (i90 - i10) * 1000.0 / rate
    seg = x[: int(0.2 * rate)]
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    fr = np.fft.rfftfreq(len(seg), 1.0 / rate)
    centroid = float(np.sum(fr * sp) / max(float(np.sum(sp)), 1e-20))
    hp = signal.sosfilt(signal.butter(4, 2000, "highpass", fs=rate, output="sos"), x[: int(0.5 * rate)])
    hp = hp - np.mean(hp)
    nn = len(hp)
    if nn > int(0.11 * rate) and np.sum(hp ** 2) > 1e-12:
        f = np.fft.rfft(hp, 2 * nn)
        ac = np.fft.irfft(f * np.conj(f))[:nn]
        ac = ac / ac[0]
        lo, hi = int(0.005 * rate), int(0.1 * rate)
        lags = np.arange(lo, hi)
        period = float(np.max(ac[lo:hi] / (1.0 - lags / nn)))     # unbias the shrinking overlap
    else:
        period = float("nan")
    blk = BOX_RATE / common.BLOCK
    end = np.nonzero(env[ip:] < pk * 0.01)[0]
    seg = env[ip: ip + (int(end[0]) if len(end) else len(env) - ip)]
    if len(seg) > 3 * rate / blk:
        t = np.arange(len(seg)) / rate
        trend = np.exp(np.polyval(np.polyfit(t, np.log(np.maximum(seg, pk * 1e-4)), 2), t))
        r = seg / trend - 1.0
        ripple = common.db(float(np.abs(np.sum(r * np.exp(-2j * np.pi * blk * t)))) * 2 / len(r))
    else:
        ripple = float("nan")
    return {"T60_ms": round(t60, 1), "attack_ms": round(attack, 2), "centroid_hz": round(centroid, 1),
            "noise_periodicity": round(period, 3), "block_ripple_db": round(ripple, 1)}


def small_speaker(x: np.ndarray, rate: int) -> np.ndarray:
    sos = signal.butter(2, 180, "highpass", fs=rate, output="sos")
    y = signal.sosfilt(sos, x)
    # RBJ peaking EQ, 300 Hz, +4 dB, Q 1
    A = 10 ** (4.0 / 40)
    w0 = 2 * np.pi * 300 / rate
    al = np.sin(w0) / 2.0
    b = [1 + al * A, -2 * np.cos(w0), 1 - al * A]
    a = [1 + al / A, -2 * np.cos(w0), 1 - al / A]
    y = signal.lfilter(b, a, y)
    pk = np.max(np.abs(y)) if len(y) else 0
    return y * (0.97 / pk) if pk > 0.97 else y


# ---- PR-72 ----------------------------------------------------------------------------------------------------------

PR72_DRIVER = r'''
import sys, json, array, random
random.seed(313)
sys.path.insert(0, sys.argv[1])
import synthio, audiocore
import sound
proj = json.load(open(sys.argv[1] + "/project.json"))
for name, rec in proj["sounds"].items():
    if rec.get("wave") == "clip":
        continue
    r = {"attack_ms": 0, "tone_hz": 0, "resonance": 0.7}
    r.update(rec)
    synth = synthio.Synthesizer(sample_rate=22050, channel_count=1)
    synth.press(sound.notes_for(r, synth))
    secs = min(3.0, max(r["decay_ms"], (r.get("layer") or {}).get("decay_ms", 0)) / 1000.0 * 2 + 0.1)
    out = open(sys.argv[1] + "/" + name + ".raw", "wb")
    for b in range(int(secs * 22050) // 256 + 1):
        out.write(bytes(audiocore.get_buffer(synth)[1]))
    out.close()
    print("rendered", name)
'''


def pr72(outdir: str) -> dict:
    """Render PR-72's starter-kit pads through upy-box. Returns {drum: float array at BOX_RATE}; {} on any failure."""
    d = os.path.join(outdir, "pr72")
    os.makedirs(d, exist_ok=True)
    try:
        root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, capture_output=True, text=True,
                              check=True).stdout.strip()
        for src, dst in (("firmware/CIRCUITPY/lib/box/sound.py", "sound.py"),
                         ("firmware/CIRCUITPY/project.json", "project.json")):
            r = subprocess.run(["git", "show", f"{PR72_REF}:{src}"], cwd=root, capture_output=True, check=True)
            with open(os.path.join(d, dst), "wb") as f:
                f.write(r.stdout)
        drv = os.path.join(d, "render_pr72.py")
        with open(drv, "w") as f:
            f.write(PR72_DRIVER)
        r = subprocess.run([UPY, "-X", "heapsize=64M", drv, d], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise RuntimeError(r.stdout[-500:] + r.stderr[-500:])
        out = {}
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".raw"):
                y = np.fromfile(os.path.join(d, fn), "<i2").astype(np.float64) / 32768.0
                out[fn[:-4]] = y
                common.write_wav(os.path.join(d, fn[:-4] + ".wav"), y, BOX_RATE)
                os.remove(os.path.join(d, fn))
        return out
    except Exception as e:      # never block the audition on PR-72
        print(f"warning: PR-72 comparison skipped: {e}", file=sys.stderr)
        return {}


# ---- per drum -------------------------------------------------------------------------------------------------------

def loudness_match(clips: list[np.ndarray], rate: int) -> list[np.ndarray]:
    g = common.undb(TARGET_RMS_DB)
    out = [c * (g / rms_head(c, rate)) for c in clips]
    pk = max((float(np.max(np.abs(c))) for c in out if len(c)), default=0.0)
    if pk > 0.97:
        out = [c * (0.97 / pk) for c in out]
    return out


def write_ab(drum: str, entries: list[dict], ddir: str) -> None:
    """entries: [{'option', 'tier', 'version', 'audio' (48 kHz float)}]."""
    if not entries:
        return
    rng = np.random.default_rng(zlib.crc32(drum.encode()))
    order = rng.permutation(len(entries))
    clips = loudness_match([entries[i]["audio"] for i in order], MODEL_RATE)
    gap = np.zeros(int(GAP_S * MODEL_RATE))
    parts, key, t = [], [], 0.0
    for slot, (i, c) in enumerate(zip(order, clips), start=1):
        e = entries[i]
        key.append({"slot": slot, "option": e["option"], "tier": e["tier"], "version": e["version"],
                    "start_s": round(t, 3)})
        parts += [c, gap]
        t += (len(c) + len(gap)) / MODEL_RATE
    mix = np.concatenate(parts)
    common.write_wav(os.path.join(ddir, "ab.wav"), mix, MODEL_RATE)
    common.write_wav(os.path.join(ddir, "ab_small.wav"), small_speaker(mix, MODEL_RATE), MODEL_RATE)
    common.write_json(os.path.join(ddir, "ab_key.json"), {"drum": drum, "slots": key})
    with open(os.path.join(ddir, "ab_key.txt"), "w") as f:
        f.write(f"{drum}: blind A/B, {GAP_S} s gaps, loudness-matched on the first {MATCH_MS:.0f} ms\n")
        for k in key:
            f.write(f"slot {k['slot']:2d} at {k['start_s']:7.3f} s: {k['option']:6s} tier {k['tier']:5s} "
                    f"{k['version']}\n")


def audition_drum(drum: str, opts: list, outdir: str, pr72_audio: dict, rows: list) -> dict:
    """Returns {option id: (option, fragment)} for the kit."""
    ddir = os.path.join(outdir, drum)
    tdir = os.path.join(ddir, "tables")
    vdir = os.path.join(ddir, "variants")
    os.makedirs(vdir, exist_ok=True)
    entries, built = [], {}
    for o in opts:
        try:
            v = o.build()
        except Exception as e:
            print(f"warning: {o.id}/{drum} build failed: {e}", file=sys.stderr)
            continue
        vname = f"{drum}_{o.id}"
        try:
            fr = bake.bake_voice(v, tdir, name=vname, choke=o.choke, prefix=f"{o.id}_")
        except AssertionError as e:
            print(f"warning: {o.id}/{drum} bake failed: {e}", file=sys.stderr)
            continue
        built[o.id] = (o, fr, v)
        box = render_hit(fr, tdir, vname)
        common.write_wav(os.path.join(vdir, f"{o.id}_box.wav"), box, BOX_RATE)
        entries.append({"option": o.id, "tier": o.tier, "version": "box", "audio": up48(box)})
        rows.append({"option": o.id, "drum": drum, "tier": o.tier, "version": "box", **metrics(box, BOX_RATE),
                     "ram_bytes": fr["ram_bytes"], "name": o.name})
        if v.reference is not None and len(v.reference):
            ref = np.asarray(v.reference, dtype=np.float64)
            entries.append({"option": o.id, "tier": o.tier, "version": "ref", "audio": ref})
            common.write_wav(os.path.join(vdir, f"{o.id}_ref.wav"), np.clip(ref, -1, 1), MODEL_RATE)
            rows.append({"option": o.id, "drum": drum, "tier": o.tier, "version": "ref",
                         **metrics(ref, MODEL_RATE), "ram_bytes": "", "name": o.name})
        for tag, st, ln in (("pitch-3", -3, 1.0), ("pitch+0", 0, 1.0), ("pitch+3", 3, 1.0), ("len50", 0, 0.5)):
            y = box if tag == "pitch+0" else render_hit(fr, tdir, f"{vname}_{tag}", st, ln)
            common.write_wav(os.path.join(vdir, f"{o.id}_{tag}.wav"), y, BOX_RATE)
    if drum in pr72_audio:
        y = pr72_audio[drum]
        entries.append({"option": "PR72", "tier": "today", "version": "pr72", "audio": up48(y)})
        rows.append({"option": "PR72", "drum": drum, "tier": "today", "version": "pr72", **metrics(y, BOX_RATE),
                     "ram_bytes": "", "name": "PR-72 starter kit"})
    write_ab(drum, entries, ddir)
    return built


# ---- kit loops ------------------------------------------------------------------------------------------------------

STEP_S = 60.0 / BPM / 4.0      # one 16th


def patterns() -> dict:
    """Two bars of 16 steps each: {name: [(step, drum), ...]}."""
    starter = []
    for bar in (0, 16):
        starter += [(bar + s, "kick") for s in (0, 8, 10)]
        starter += [(bar + s, "snare") for s in (4, 12)]
        starter += [(bar + s, "hat_closed") for s in range(0, 16, 2)]
    busy = []
    for bar in (0, 16):
        busy += [(bar + s, "kick") for s in (0, 3, 8, 11)]
        busy += [(bar + s, "snare") for s in (4, 12)]
        busy += [(bar + 12, "clap")]
        for s in range(16):
            if bar == 16 and s >= 12:
                break
            busy.append((bar + s, "hat_open" if s in (6, 14) else "hat_closed"))
    busy += [(28, "tom_high"), (29, "tom_high"), (30, "tom_mid"), (31, "tom_low"), (32, "kick"), (32, "cymbal")]
    return {"starter": sorted(starter), "busy": sorted(busy)}


def render_kit(picks: dict, outdir: str) -> None:
    kdir = os.path.join(outdir, "kit")
    os.makedirs(kdir, exist_ok=True)
    for pname, pat in patterns().items():
        drums = sorted({d for _, d in pat if d in picks})
        if not drums:
            continue
        frs = []
        for d in drums:
            o, fr, v = picks[d]
            if d in ("hat_closed", "hat_open"):
                for vv in fr["voices"].values():
                    vv["choke"] = vv.get("choke") or "hats"
            frs.append(fr)
        events = [{"sample": s * STEP_S * BOX_RATE, "voice": f"{d}_{picks[d][0].id}"} for s, d in pat if d in picks]
        n = int((33 * STEP_S + 2.0) * BOX_RATE)
        plan = bake.make_plan(frs, events, n)
        y = run_upy(plan, kdir, pname)
        common.write_wav(os.path.join(kdir, f"{pname}_box.wav"), np.clip(y, -1, 1), BOX_RATE)
        # the ideal: references at exact (unsnapped) times; a hat cuts the other hat with a 20 ms fade
        mix = np.zeros(int((33 * STEP_S + 2.5) * MODEL_RATE))
        hats_end = None
        ok = False
        for s, d in sorted(pat):
            if d not in picks or picks[d][2].reference is None:
                continue
            ok = True
            ref = np.asarray(picks[d][2].reference, dtype=np.float64)
            i = int(round(s * STEP_S * MODEL_RATE))
            seg = ref[: len(mix) - i].copy()
            if d.startswith("hat_"):
                if hats_end is not None and hats_end[0] < i:
                    j0, j1 = hats_end[0], i
                    fade = int(0.02 * MODEL_RATE)
                    k = min(fade, len(mix) - j1)
                    tail = hats_end[1][j1 - j0: j1 - j0 + k] if j1 - j0 < len(hats_end[1]) else np.zeros(0)
                    rest = hats_end[1][j1 - j0:]
                    mix[j1: j1 + len(rest)] -= rest[: len(mix) - j1]
                    if len(tail):
                        mix[j1: j1 + len(tail)] += tail * np.linspace(1, 0, len(tail))
                hats_end = (i, seg)
            mix[i: i + len(seg)] += seg
        if ok:
            pk = np.max(np.abs(mix))
            common.write_wav(os.path.join(kdir, f"{pname}_ref.wav"), mix * (0.9 / pk if pk > 0.9 else 1.0),
                             MODEL_RATE)
    with open(os.path.join(kdir, "picks.json"), "w") as f:
        json.dump({d: picks[d][0].id for d in picks}, f, indent=1)


# ---- main -----------------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--drums", default="", help="comma-separated drums (default: every drum with options)")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "audition"))
    ap.add_argument("--pick", action="append", default=[], help="drum=ID for the kit loops (repeatable)")
    ap.add_argument("--no-pr72", action="store_true")
    a = ap.parse_args(argv)
    if not os.access(UPY, os.X_OK):
        print(f"upy-box not found at {UPY}; build it first", file=sys.stderr)
        return 1
    from drumlab import options
    allo = options.all_options()
    want = [d for d in a.drums.split(",") if d] or [d for d in common.DRUMS if any(o.drum == d for o in allo)]
    for d in want:
        assert d in common.DRUMS, f"unknown drum {d!r}"
    os.makedirs(a.out, exist_ok=True)
    pr = {} if a.no_pr72 else pr72(a.out)
    rows, built = [], {}
    for d in want:
        opts = [o for o in allo if o.drum == d]
        if not opts:
            print(f"warning: no options for {d}", file=sys.stderr)
            continue
        print(f"{d}: {', '.join(o.id for o in opts)}")
        built[d] = audition_drum(d, opts, a.out, pr, rows)
    # kit picks: --pick, else the first tier-B option, else the first option
    asked = dict(p.split("=", 1) for p in a.pick)
    picks = {}
    for d, b in built.items():
        if not b:
            continue
        if d in asked:
            if asked[d] not in b:
                print(f"warning: --pick {d}={asked[d]} not built; using the default", file=sys.stderr)
            else:
                picks[d] = b[asked[d]]
                continue
        tb = [i for i, t in b.items() if t[0].tier == "B"]
        picks[d] = b[tb[0] if tb else next(iter(b))]
    if picks:
        render_kit(picks, a.out)
    cols = ["option", "drum", "tier", "version", "name", "T60_ms", "attack_ms", "centroid_hz", "noise_periodicity",
            "block_ripple_db", "ram_bytes"]
    with open(os.path.join(a.out, "metrics.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
