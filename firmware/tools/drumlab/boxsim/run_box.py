# boxsim: render a voice plan through the fork's real synthio, sample for sample.
#
# Runs under the fork's unix micropython (out/upy-build/upy-box), NOT CPython:
#     upy-box -X heapsize=32M run_box.py plan.json out.raw
# Writes mono int16 little-endian at plan["rate"] (22,050 Hz), plan["length"] samples rounded up to 256.
#
# Plan schema (JSON, written by drumlab.bake.make_plan):
# {
#   "rate": 22050,
#   "length": <samples to render>,
#   "tables": {                                   # every waveform a note or ring uses
#     "<key>": {"path": "/abs/x.wav",             # mono 16-bit PCM, 44-byte header (bake writes these)
#               "loop_start": int, "loop_end": int, "length": int}
#   },
#   "voices": {
#     "<voice>": {
#       "choke": "<group>" | null,
#       "notes": [                                # 1-3 synthio.Notes pressed together on every hit
#         {"table": "<key>",
#          "frequency": float,                    # oneshot: 22050/(loop_end-loop_start)*ratio; headloop: loop_hz*ratio
#          "amplitude": float | LFO,              # Note.amplitude
#          "bend": LFO | null,                    # Note.bend (octaves)
#          "envelope": {"attack", "decay", "sustain", "release"},   # seconds; common.gate()
#          "filter": {"mode": "LOW_PASS"|"HIGH_PASS"|"BAND_PASS", "hz", "q"} | null,
#          "ring": {"table": "<key>", "hz": float} | null}
#       ]}
#   },
#   "chokes": {"<group>": ["<voice>", ...]},      # a hit on any voice in a group releases every sounding note in it
#   "events": [{"sample": int, "voice": "<voice>", "release_after": int?}]   # sorted, snapped to 512 (GRID)
# }
# LFO = {"table": [int16...], "rate": Hz, "scale": float, "offset": float, "once": true, "interpolate": true,
#        "phase_offset": float}   # common.lead_phase(): cancels synthio's one-block read-ahead; the engine must pass it
#
# Behaviour: every hit builds fresh Notes and LFOs (as the engine does). A re-hit of a voice releases that voice's
# previous notes first; a choke releases the whole group. release_after releases the hit's notes that many samples
# later. Presses and releases land on 256-sample block edges (events on the 512 grid always do).
import array
import json
import sys

import audiocore
import synthio

BLOCK = 256


def read_wav(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[0:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("not a WAV: " + path)
    # bake writes the canonical 44-byte header; still find the data chunk properly
    pos = 12
    while pos + 8 <= len(raw):
        cid = raw[pos:pos + 4]
        size = raw[pos + 4] | (raw[pos + 5] << 8) | (raw[pos + 6] << 16) | (raw[pos + 7] << 24)
        if cid == b"data":
            return array.array("h", raw[pos + 8:pos + 8 + size])   # micropython: bytes init copies raw int16 LE
        pos += 8 + size + (size & 1)
    raise ValueError("no data chunk: " + path)


def make_lfo(d):
    if d is None:
        return None
    if not isinstance(d, dict):
        return float(d)
    return synthio.LFO(waveform=array.array("h", d["table"]), rate=d["rate"], scale=d["scale"],
                       offset=d.get("offset", 0.0), phase_offset=d.get("phase_offset", 0.0), once=d.get("once", True),
                       interpolate=d.get("interpolate", True))


MODES = {"LOW_PASS": synthio.FilterMode.LOW_PASS, "HIGH_PASS": synthio.FilterMode.HIGH_PASS,
         "BAND_PASS": synthio.FilterMode.BAND_PASS}


def make_note(spec, waves, tables):
    t = tables[spec["table"]]
    e = spec["envelope"]
    env = synthio.Envelope(attack_time=e["attack"], decay_time=e["decay"], sustain_level=e["sustain"],
                           release_time=e["release"])
    kw = {"frequency": spec["frequency"], "waveform": waves[spec["table"]],
          "waveform_loop_start": t["loop_start"], "waveform_loop_end": t["loop_end"], "envelope": env,
          "amplitude": make_lfo(spec["amplitude"])}
    if spec.get("bend"):
        kw["bend"] = make_lfo(spec["bend"])
    if spec.get("filter"):
        f = spec["filter"]
        kw["filter"] = synthio.Biquad(MODES[f["mode"]], f["hz"], f["q"])
    if spec.get("ring"):
        kw["ring_waveform"] = waves[spec["ring"]["table"]]
        kw["ring_frequency"] = spec["ring"]["hz"]
    return synthio.Note(**kw)


def main(plan_path, out_path):
    with open(plan_path) as f:
        plan = json.load(f)
    rate = plan.get("rate", 22050)
    tables = plan["tables"]
    waves = {}
    for k in tables:
        waves[k] = read_wav(tables[k]["path"])
    voices = plan["voices"]
    group_of = {}
    for g, members in plan.get("chokes", {}).items():
        for v in members:
            group_of[v] = g
    events = sorted(plan["events"], key=lambda e: e["sample"])
    synth = synthio.Synthesizer(sample_rate=rate, channel_count=1)
    sounding = {}      # voice -> list of Notes
    releases = []      # [sample, [notes]]
    nblocks = (plan["length"] + BLOCK - 1) // BLOCK
    ei = 0
    out = open(out_path, "wb")
    for b in range(nblocks):
        t0 = b * BLOCK
        t1 = t0 + BLOCK
        keep = []
        for r in releases:
            if r[0] < t1:
                synth.release(r[1])
            else:
                keep.append(r)
        releases = keep
        while ei < len(events) and events[ei]["sample"] < t1:
            ev = events[ei]
            ei += 1
            v = ev["voice"]
            g = group_of.get(v)
            cut = [w for w in voices if (w == v or (g is not None and group_of.get(w) == g)) and w in sounding]
            for w in cut:
                synth.release(sounding.pop(w))
            notes = [make_note(n, waves, tables) for n in voices[v]["notes"]]
            synth.press(notes)
            sounding[v] = notes
            if ev.get("release_after") is not None:
                releases.append([ev["sample"] + ev["release_after"], notes])
        r, mv = audiocore.get_buffer(synth)
        out.write(bytes(mv))
    out.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: upy-box run_box.py plan.json out.raw")
        sys.exit(2)
    main(sys.argv[1], sys.argv[2])
