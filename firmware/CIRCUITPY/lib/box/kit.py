# The drum kit: sounds/kit/kit.json and its WAV tables. Pure Python, so it runs on CircuitPython and on CPython for
# tests. sound.py turns the plain dicts that notes() returns into synthio objects. The file format is in
# docs/project-format.md ("Kit drums"); firmware/tools/drumlab writes it, and boxsim/run_box.py plays the same dicts.
#
# A kit recipe in project.json: {"wave": "kit", "kit": "snare", "pitch": Hz, "decay_ms": ms, "volume": 0-1,
# "tone_hz": Hz}. What each setting does to the baked voice:
#   pitch     ratio = pitch / the voice's root_hz, held to 0.5-2, multiplies every note's frequency (not the ring's)
#   decay_ms  only shortens: under the voice's length_ms, every note of the hit is let go at decay_ms (RELEASE_MS)
#   tone_hz   above 0, a low-pass at tone_hz (at most TONE_MAX) on each note that has no filter of its own
#   volume    multiplies the voice's level and each note's level
import array

DIR = "/sounds/kit/"
INDEX = DIR + "kit.json"
RATE = 22050                 # the tables' sample rate, and the synth's
BLOCK = 256                  # synthio's control block: an LFO reads one block ahead on its first tick
RATIO_MIN, RATIO_MAX = 0.5, 2.0
RELEASE_MS = 20              # how fast a shortened hit is let go
TONE_MAX = 9700              # synthio's Biquad cannot place a filter higher at 22,050 Hz
TONE_Q = 0.7
MODES = ("LOW_PASS", "HIGH_PASS", "BAND_PASS")
MIN_RING_MAIN = 4            # synthio skips the ring when the main table is shorter than this


class KitError(ValueError):
    """kit.json or a table is broken. The message says which part."""


# ---------- reading kit.json ----------
def _need(cond, text):
    if not cond:
        raise KitError(text)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf"))


def _lfo(d, where):
    if d is None:
        return None
    _need(isinstance(d, dict), where + " should be a group or null")
    t = d.get("table")
    _need(isinstance(t, list) and len(t) >= 2 and all(isinstance(v, int) and -32768 <= v <= 32767 for v in t),
          where + ".table should be 2 or more whole numbers from -32768 to 32767")
    for key in ("rate", "scale"):
        _need(_is_num(d.get(key)), where + "." + key + " should be a number")
    for key in ("offset", "phase_offset"):
        _need(_is_num(d.get(key, 0.0)), where + "." + key + " should be a number")
    _need(d["rate"] > 0, where + ".rate should be above 0")
    # an array('h'): it still takes heap, but the garbage collector does not scan its items for pointers
    return {"table": array.array("h", t), "rate": float(d["rate"]), "scale": float(d["scale"]),
            "offset": float(d.get("offset", 0.0)), "phase_offset": float(d.get("phase_offset", 0.0))}


def _note(n, where, tables):
    _need(isinstance(n, dict), where + " should be a group")
    _need(isinstance(n.get("table"), str) and n["table"] in tables, where + ".table names no table in kit.json")
    for key in ("frequency", "gate_ms", "release_ms"):
        _need(_is_num(n.get(key)) and n[key] > 0, where + "." + key + " should be a number above 0")
    level = n.get("level", 1.0)
    _need(_is_num(level) and level >= 0, where + ".level should be a number, 0 or more")
    f = n.get("filter")
    if f is not None:
        _need(isinstance(f, dict) and f.get("mode") in MODES, where + ".filter.mode should be one of " + ", ".join(MODES))
        _need(_is_num(f.get("hz")) and f["hz"] > 0 and _is_num(f.get("q")) and f["q"] > 0,
              where + ".filter needs hz and q above 0")
        f = {"mode": f["mode"], "hz": min(float(f["hz"]), TONE_MAX), "q": float(f["q"])}
    r = n.get("ring")
    if r is not None:
        _need(isinstance(r, dict) and isinstance(r.get("table"), str) and r["table"] in tables and _is_num(r.get("hz"))
              and r["hz"] > 0,
              where + ".ring needs a table from kit.json and hz above 0")
        r = {"table": r["table"], "hz": float(r["hz"])}
    return {"table": n["table"], "frequency": float(n["frequency"]), "level": float(level),
            "amp": _lfo(n.get("amp"), where + ".amp"), "bend": _lfo(n.get("bend"), where + ".bend"),
            "gate_ms": float(n["gate_ms"]), "release_ms": float(n["release_ms"]), "filter": f, "ring": r}


def _table(name, t):
    where = "tables." + name
    _need(isinstance(t, dict) and isinstance(t.get("file"), str) and t["file"].endswith(".wav")
          and "/" not in t["file"] and ".." not in t["file"], where + ".file should be a .wav name in the kit folder")
    for key in ("length", "loop_start", "loop_end"):
        _need(isinstance(t.get(key), int) and not isinstance(t[key], bool), where + "." + key + " should be a whole number")
    n = t["length"]
    _need(2 <= n <= 16384, where + ".length should be 2 to 16384 samples")
    _need(0 <= t["loop_start"] < t["loop_end"] <= n, where + " loop points should sit inside the table")
    return {"file": t["file"], "length": n, "loop_start": t["loop_start"], "loop_end": t["loop_end"]}


def parse(text):
    """kit.json text -> {"rate", "tables": {name: {...}}, "voices": {name: {...}}}, plain dicts with every number
    checked. Raises KitError with a plain message if any part is wrong: a half-read kit is never used."""
    import json
    try:
        raw = json.loads(text)
    except ValueError as e:
        raise KitError("kit.json is not valid JSON (%s)" % e)
    _need(isinstance(raw, dict), "kit.json should hold one group")
    _need(raw.get("version") == 1, "kit.json version should be 1")
    _need(raw.get("rate") == RATE, "kit.json rate should be %d" % RATE)
    _need(isinstance(raw.get("tables"), dict) and raw["tables"], "kit.json has no tables")
    _need(isinstance(raw.get("voices"), dict) and raw["voices"], "kit.json has no voices")
    tables = {}
    for name, t in raw["tables"].items():
        tables[name] = _table(name, t)
    voices = {}
    for name, v in raw["voices"].items():
        where = "voices." + name
        _need(isinstance(v, dict), where + " should be a group")
        for key in ("root_hz", "length_ms"):
            _need(_is_num(v.get(key)) and v[key] > 0, where + "." + key + " should be a number above 0")
        level = v.get("level", 1.0)
        _need(_is_num(level) and level >= 0, where + ".level should be a number, 0 or more")
        choke = v.get("choke")
        _need(choke is None or isinstance(choke, str), where + ".choke should be text or null")
        notes = v.get("notes")
        _need(isinstance(notes, list) and 1 <= len(notes) <= 4, where + ".notes should hold 1 to 4 notes")
        voices[name] = {"root_hz": float(v["root_hz"]), "length_ms": float(v["length_ms"]), "level": float(level),
                        "choke": choke,
                        "notes": [_note(n, "%s.notes[%d]" % (where, i), tables) for i, n in enumerate(notes)]}
        for i, n in enumerate(voices[name]["notes"]):
            if n["ring"]:
                _need(tables[n["table"]]["loop_end"] >= MIN_RING_MAIN,
                      "%s.notes[%d]: a ring needs a main table of %d samples or more" % (where, i, MIN_RING_MAIN))
    return {"rate": RATE, "tables": tables, "voices": voices}


# ---------- names (the closed list) ----------
def names(voices):
    """The drum names a kit recipe may use, in a fixed order."""
    return sorted(voices) if voices else []


def _distance(a, b):
    """How many letters to add, drop or change to turn a into b."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        cur = [i + 1]
        for j, cb in enumerate(b):
            cur.append(min(prev[j + 1] + 1, cur[j] + 1, prev[j] + (ca != cb)))
        prev = cur
    return prev[-1]


def closest(name, voices):
    """The valid drum name nearest to name (a typo, other letter case, spaces for underscores)."""
    want = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    best = None
    for n in names(voices):
        d = _distance(want, n)
        if best is None or d < best[0]:
            best = (d, n)
    return best[1] if best else None


def name_error(name, voices, where):
    """None when name is a drum in the kit, else a message a student can act on."""
    if not voices or (isinstance(name, str) and name in voices):
        return None
    if not isinstance(name, str) or not name:
        return '%s should name a drum, like "%s"' % (where, closest("kick", voices))
    return '%s "%s" is not a drum in the kit. Did you mean "%s"?' % (where, name, closest(name, voices))


# ---------- the recipe math ----------
def ratio(pitch, root_hz):
    """How much faster than baked the hit plays: pitch / root_hz, held to 0.5-2 (an octave either way)."""
    if not _is_num(pitch) or pitch <= 0:
        return 1.0
    r = pitch / root_hz
    return RATIO_MIN if r < RATIO_MIN else RATIO_MAX if r > RATIO_MAX else r


def cut_ms(decay_ms, length_ms):
    """When to let go of every note of a hit, or None to play it as baked. decay_ms only shortens."""
    if _is_num(decay_ms) and decay_ms < length_ms:
        return max(0, decay_ms)
    return None


def tone_filter(note_filter, tone_hz):
    """The filter a note plays through: its own, else a low-pass for the tone setting (0 = none)."""
    if note_filter is not None:
        return note_filter
    if _is_num(tone_hz) and tone_hz > 0:
        return {"mode": "LOW_PASS", "hz": float(min(tone_hz, TONE_MAX)), "q": TONE_Q}
    return None


def level(voice, note, volume):
    """The level a note plays at: the voice's trim, the note's own level and the recipe's volume."""
    v = volume if _is_num(volume) else 1.0
    return voice["level"] * note["level"] * max(0.0, min(1.0, v))


def first_read_phase(lfo):
    """A phase_offset that is safe to give synthio. A fresh once-LFO moves one block before its first read; a
    phase_offset of minus that block puts the first read at the table's start (drumlab common.lead_phase). Anything
    more negative would read before the start, which synthio does not check, so it is held there."""
    lead = lfo["rate"] * BLOCK / RATE * (1.0 - 1e-4)
    po = lfo.get("phase_offset", 0.0)
    return -lead if po < -lead else po


def scaled_lfo(lfo, by):
    """An LFO dict with its output multiplied by `by` (scale and offset), and a safe phase_offset."""
    if lfo is None:
        return None
    return {"table": lfo["table"], "rate": lfo["rate"], "scale": lfo["scale"] * by, "offset": lfo["offset"] * by,
            "phase_offset": first_read_phase(lfo)}


def notes(index, recipe):
    """The notes for one hit of a kit recipe, as plain dicts:
    {"table", "frequency", "amplitude" (a number or an LFO dict), "bend" (LFO dict or None), "gate_ms",
     "release_ms", "filter" (dict or None), "ring" (dict or None)}.
    None when the kit has no such drum."""
    voice = index["voices"].get(recipe.get("kit")) if index else None
    if voice is None:
        return None
    r = ratio(recipe.get("pitch"), voice["root_hz"])
    out = []
    for n in voice["notes"]:
        g = level(voice, n, recipe.get("volume", 1.0))
        out.append({"table": n["table"], "frequency": n["frequency"] * r,
                    "amplitude": scaled_lfo(n["amp"], g) if n["amp"] else g,
                    "bend": scaled_lfo(n["bend"], 1.0),
                    "gate_ms": n["gate_ms"], "release_ms": n["release_ms"],
                    "filter": tone_filter(n["filter"], recipe.get("tone_hz", 0)), "ring": n["ring"]})
    return out


def hit_cut_ms(index, recipe):
    """When the engine should let go of this hit (ms after the press), or None."""
    voice = index["voices"].get(recipe.get("kit")) if index else None
    if voice is None:
        return None
    return cut_ms(recipe.get("decay_ms"), voice["length_ms"])


def tables_for(index, drums):
    """The table names the given drums play (rings included): only these are loaded."""
    used = set()
    for d in drums:
        v = index["voices"].get(d)
        for n in (v["notes"] if v else ()):
            used.add(n["table"])
            if n["ring"]:
                used.add(n["ring"]["table"])
    return used


def drums_in(sounds):
    """The kit drums a project's sounds use."""
    return set(s.get("kit") for s in sounds.values() if isinstance(s, dict) and s.get("wave") == "kit")


# ---------- reading the tables ----------
def zeros(n):
    """An array('h') of n zeros in one allocation of 2*n bytes (no list of n numbers, no bytes copied in)."""
    return array.array("h", [0]) * n


def _u32(b, at):
    return b[at] | (b[at + 1] << 8) | (b[at + 2] << 16) | (b[at + 3] << 24)


def read_table(path, length, into=None):
    """A mono 16-bit 22,050 Hz WAV -> array('h') of exactly `length` samples, read straight into the array.
    into: a memoryview of `length` samples (a slice of a pool) to read into instead of a new array."""
    with open(path, "rb") as f:
        head = f.read(12)
        _need(len(head) == 12 and head[0:4] == b"RIFF" and head[8:12] == b"WAVE", path + " is not a WAV file")
        left = _u32(head, 4) - 4     # RIFF size includes the four bytes of the WAVE tag
        fmt_ok = False
        while True:
            _need(left >= 8, path + " has no sound data")
            ch = f.read(8)
            _need(len(ch) == 8, path + " has no sound data")
            size = _u32(ch, 4)
            padded = size + (size & 1)
            _need(padded <= left - 8, path + " has a chunk outside the RIFF data")
            left -= 8 + padded
            if ch[0:4] == b"fmt ":
                _need(size >= 16, path + " has a short format part")
                fmt = f.read(16)
                _need(len(fmt) == 16, path + " has a short format part")
                fmt_ok = (fmt[0] | fmt[1] << 8) == 1 and (fmt[2] | fmt[3] << 8) == 1 and _u32(fmt, 4) == RATE \
                    and (fmt[14] | fmt[15] << 8) == 16
                _need(fmt_ok, path + " should be mono 16-bit PCM at %d Hz" % RATE)
                if size != 16:
                    f.seek(padded - 16, 1)
            elif ch[0:4] == b"data":
                _need(fmt_ok, path + " has its sound data before its format")
                _need(size == 2 * length, path + " holds %d samples; kit.json says %d" % (size // 2, length))
                out = zeros(length) if into is None else into
                got = f.readinto(out)
                _need(got == 2 * length, path + " is cut short")
                return out
            else:
                f.seek(padded, 1)


def load_pool(index, folder, names_wanted, have=None):
    """Read the named tables into ONE array('h'), made in one allocation, and hand out memoryview slices of it.
    Call it early, before the rest of the engine breaks the heap into small pieces: on the box the heap soon has
    no free stretch as big as one 12 KB table, though plenty of memory is free in total. Returns have (added to)."""
    out = have if have is not None else {}
    names = [n for n in sorted(names_wanted) if n not in out]
    total = 0
    for name in names:
        total += index["tables"][name]["length"]
    if not total:
        return out
    view = memoryview(zeros(total))
    at = 0
    for name in names:
        t = index["tables"][name]
        n = t["length"]
        out[name] = read_table(folder + t["file"], n, view[at:at + n])
        at += n
    return out


def load_tables(index, folder, names_wanted, have=None):
    """Read the named tables that are not in `have` yet. Returns {name: array('h')} (have, added to).
    folder ends in "/". Raises KitError or OSError; tables already read stay in `have`."""
    out = have if have is not None else {}
    for name in sorted(names_wanted):
        if name not in out:
            t = index["tables"][name]
            out[name] = read_table(folder + t["file"], t["length"])
    return out
