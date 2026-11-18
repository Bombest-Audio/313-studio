# What the OLED shows, as plain data. Pure Python: the engine builds a state dict, build() turns it into a View dict,
# display.py draws it on the box and the simulator and the app draw the same dict. Layout: docs/box-ux.md B2 to B6.
# The cost model and plan() (spec C) decide how much of a change fits in one screen send.
from .toast import display_name  # noqa: F401  (re-exported: the one place names are made fit for the screen)

# Chip kinds
PLAIN, FILL, OUTLINE = "plain", "fill", "outline"
# Map tile codes: Blank, Dot, Outline, Solid, Mark, Hole, muted (X), Plus
MAP_CODES = "BDOSMHXP"
# Strip flags (one int per step). The beat marks (steps 1, 5, 9, 13) are drawn from the step number, not stored.
ON, DIM, HEAD, FLASH = 1, 2, 4, 8

EXIT_LATCHED = "TAP AGAIN=EXIT"
EXIT_HELD = "LET GO = BACK"
HINTS = {"SOUND": "PAD = PICK", "PATTERN": "PAD = PATTERN", "TEMPO": "TAP IN TIME", "STEP": "PAD = STEP",
         "MUTE": "PAD = MUTE"}
SHEET = ("PLAY=SAVE  LIVE=UNDO", "STEP=CLEAR PATRN=COPY", "MUTE=ALL ON PAD=PICK", "SOUND/TEMPO=RESET",
         "KNOBS PITCH LEVEL VOL")
LINE_COLS = 14
KNOB_LABEL_COLS, KNOB_VALUE_COLS = 5, 8


MODES = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE")
# The 15 chips the header can show: each is pre-drawn once as a 46 x 9 tile (display.py).
CHIPS = ([("HOME", PLAIN)] + [(m, k) for m in MODES for k in (FILL, OUTLINE)]
         + [("LIVE", OUTLINE), ("REC", FILL), ("DEMO", FILL), ("MIC", FILL)])


def strip_key(flags, beat):
    """The strip tile a step needs: its flags, minus what the tile art ignores. (flags, on_a_beat_mark)."""
    if flags & FLASH:
        return (FLASH, False)
    if flags & ON:
        return (flags & (ON | DIM | HEAD), False)
    return (flags & HEAD, bool(beat))


STRIP_KEYS = sorted(set(strip_key(f, b) for f in range(16) for b in (0, 1)))


def fit(text, width, right=False):
    """Pad text with spaces to width. CircuitPython str has no ljust or rjust, so this does it by hand."""
    gap = " " * (width - len(text))
    return gap + text if right else text + gap


_KLINES = {}          # (label, value, arrow) -> line. A draw makes the same few lines again and again, and each one costs ~1 ms on the box
CACHE_MAX = 48        # most results a memo keeps. When one fills it is emptied, so it can't grow without limit


def kline(label, value, arrow=""):
    """A knob line: LABEL(5) value(8, right-aligned) arrow(1). The arrow says which way to turn an uncaught knob."""
    key = (label, value, arrow)
    line = _KLINES.get(key)
    if line is None:
        if len(_KLINES) >= CACHE_MAX:
            _KLINES.clear()
        line = (fit(label[:KNOB_LABEL_COLS], KNOB_LABEL_COLS) + fit(str(value)[:KNOB_VALUE_COLS], KNOB_VALUE_COLS, True)
                + (arrow or " "))[:LINE_COLS]
        _KLINES[key] = line
    return line


def status_text(pattern, queued, tempo):
    """The header status, 10 columns. While a pattern waits for the bar to end the BPM suffix gives way to it."""
    if queued is not None:
        return ("P%d>%d %3d" % (pattern, queued, tempo))[:10]
    return "P%-2d %3dBPM" % (pattern, tempo)


def chip_for(s):
    """(text, kind) for the mode chip. Priority: demo, mic, LIVE, mode, home. SHIFT is only the badge."""
    if s.get("locked"):
        return "DEMO", FILL
    if s.get("mic"):
        return "MIC", FILL
    if s.get("live"):
        return ("REC", FILL) if s.get("playing") else ("LIVE", OUTLINE)
    mode = s.get("mode")
    if mode:
        return mode, OUTLINE if s.get("held") else FILL
    return "HOME", PLAIN


def transport_for(s):
    if s.get("live") and s.get("playing"):
        return "rec"
    if not s.get("playing"):
        return "stop"
    step = s.get("step", -1)
    return "playinv" if step >= 0 and step % 4 == 0 else "play"


def map_for(s):
    """16 tile codes, pad 1 first (bottom left; the display places them)."""
    pads, sel = s["pads"], s.get("sel", 0)
    muted = s.get("muted", ())
    mode = None if (s.get("locked") or s.get("live")) else s.get("mode")
    steps = s.get("steps", ())
    out = []
    if mode == "SOUND":
        for n in range(16):
            out.append("S" if n == sel else ("D" if not pads[n] else "O"))
    elif mode == "PATTERN":
        count, cur, queued = s.get("pattern_count", 1), s.get("pattern", 1) - 1, s.get("queued")
        for n in range(16):
            if n < count:
                out.append("S" if n == cur else "O")
            else:
                out.append("P" if n == count and count < 16 else "B")
        if queued is not None and s.get("blink"):
            out[queued - 1] = "S"
    elif mode == "TEMPO":
        taps = s.get("beat_count", 0)
        for n in range(16):
            out.append("S" if n < 4 and n < taps else "O")
    elif mode == "STEP":
        head = s.get("head", -1)
        for n in range(16):
            on = bool(steps[n]) if n < len(steps) else False
            if head == n:
                out.append("H" if on else "M")
            else:
                out.append("S" if on else "O")
    elif mode == "MUTE":
        for n in range(16):
            name = pads[n]
            out.append("D" if not name else ("X" if name in muted else "O"))
    else:
        fired = s.get("fired", ())
        for n in range(16):
            name = pads[n]
            c = "D" if not name else "O"
            if name and name in muted:
                c = "X"
            elif n == sel and name:
                c = "M"
            if n in fired:
                c = "S"
            out.append(c)
    return "".join(out)


def strip_for(s):
    """16 ints of ON / DIM / HEAD / FLASH flags: the selected sound's steps (or the last LIVE hit's), and the playhead."""
    steps = s.get("steps", ())
    dim = bool(s.get("sel_muted"))
    head = s.get("head", -1) if s.get("playing") else -1
    flash = s.get("flash", -1)
    out = []
    for i in range(16):
        v = 0
        if i < len(steps) and steps[i]:
            v |= ON | (DIM if dim else 0)
        if i == head:
            v |= HEAD
        if i == flash:
            v |= FLASH
        out.append(v)
    return out


def lines_for(s):
    """The four info lines. s["knobs"] is three (label, value, arrow) tuples for what the knobs do right now."""
    knobs = [kline(*k) if k else "" for k in s.get("knobs", ((), (), ()))]
    knobs += [""] * (3 - len(knobs))
    if s.get("locked"):
        return ["PADS + PLAY", "", "KNOBS LOCKED", ""]
    if s.get("shift"):
        return ["SHIFT=2ND JOB", knobs[0], knobs[1], knobs[2]]
    if s.get("live"):
        return ["HITS RECORD" if s.get("playing") else "PLAY TO REC", knobs[0], knobs[1], knobs[2]]
    mode = s.get("mode")
    if mode is None:
        return ["PADS PLAY", knobs[0], knobs[1], knobs[2]]
    exit_line = EXIT_HELD if s.get("held") else EXIT_LATCHED
    last = knobs[2] if (s.get("show_fx") and mode != "TEMPO") else exit_line
    return [HINTS[mode], knobs[0], knobs[1], last]


def build(s):
    """State dict in, View dict out. Keys the engine must give: pads (16 sound names or None). The rest default."""
    chip = chip_for(s)
    toast = s.get("toast")                       # (text, priority) or None
    big = (toast[0] if toast else s.get("resting", ""))[:10]
    inv = bool(toast and toast[1] >= 3)
    bar = s.get("save_bar")
    return {
        "chip": [chip[0], chip[1]],
        "status": status_text(s.get("pattern", 1), s.get("queued"), s.get("tempo", 120)),
        "shift": bool(s.get("shift")),
        "hook": bool(s.get("hook_paused")),
        "transport": transport_for(s),
        "big": big,
        "bigStyle": "bar" if bar is not None else ("inv" if inv else "plain"),
        "bar": 0.0 if bar is None else float(bar),
        "glitch": bool(s.get("glitch")),
        "lines": [t[:LINE_COLS] for t in lines_for(s)],
        "map": map_for(s),
        "strip": strip_for(s),
        "sheet": bool(s.get("sheet")) and not s.get("locked"),
    }


# ---------- cost model and plan (docs/box-ux.md C) ----------
AREA_MS, PAGE_COL_MS = 0.2, 0.042
REFRESH_BUDGET_MS = 12


def cost(width_px, pages):
    """Milliseconds one changed rectangle takes to send: a fixed part per area plus a part per page-column."""
    return AREA_MS + PAGE_COL_MS * width_px * pages


def _span(a, b, width):
    """(first, last) changed index of two equal-length texts, or None if the same."""
    a, b = fit(a, width), fit(b, width)
    idx = [i for i in range(width) if a[i] != b[i]]
    return (idx[0], idx[-1]) if idx else None


def blank():
    """The View of a screen nothing has been drawn on. Every area of a real View differs from it."""
    return {"chip": None, "status": "", "shift": None, "hook": None, "transport": None, "big": "", "bigStyle": None,
            "bar": None, "glitch": None, "lines": ["", "", "", ""], "map": " " * 16, "strip": [None] * 16,
            "sheet": False}


def areas(old, new):
    """What differs between two Views, as (priority, key, ms) in send order. Lower priority numbers go first.
    Keys: chip, status, flags, transport, line.0..3, map.n, strip.n, big. Map flashes get the last priority."""
    out = []
    if old is None:
        old = blank()
    if old["chip"] != new["chip"]:
        out.append((0, "chip", cost(46, 2)))
    sp = _span(old["status"], new["status"], 10)
    if sp:
        out.append((0, "status", cost((sp[1] - sp[0] + 1) * 6, 1)))
    if (old["shift"], old["hook"]) != (new["shift"], new["hook"]):
        out.append((0, "flags", cost(12, 1)))
    if old["transport"] != new["transport"]:
        out.append((0, "transport", cost(6, 1)))
    if old["lines"][0] != new["lines"][0]:
        sp = _span(old["lines"][0], new["lines"][0], 14)
        out.append((1, "line.0", cost((sp[1] - sp[0] + 1) * 6, 1)))
    for n in range(16):
        a, b = old["map"][n], new["map"][n]
        if a != b:
            flash = "S" in (a, b) and new["chip"][0] in ("HOME", "LIVE", "REC", "DEMO", "MIC")
            out.append((5 if flash else 2, "map.%d" % n, cost(8, 1)))
        if old["strip"][n] != new["strip"][n]:
            out.append((2, "strip.%d" % n, cost(8, 1)))
    if (old["big"], old["bigStyle"], old["bar"], old["glitch"]) != (new["big"], new["bigStyle"], new["bar"], new["glitch"]):
        if old["bigStyle"] != new["bigStyle"] or old["bigStyle"] == "bar" or new["bigStyle"] == "bar":
            width = 120
        else:
            sp = _span(old["big"], new["big"], 10)
            width = 12 * (sp[1] - sp[0] + 1) if sp else 120
        out.append((3, "big", cost(width, 2)))
    for i in (1, 2, 3):
        if old["lines"][i] != new["lines"][i]:
            sp = _span(old["lines"][i], new["lines"][i], 14)
            out.append((4, "line.%d" % i, cost((sp[1] - sp[0] + 1) * 6, 1)))
    if old["sheet"] != new["sheet"]:
        out.append((3, "sheet", 3 * cost(128, 2)))
    out.sort(key=lambda a: a[0])
    return out


def plan(old, new, budget=REFRESH_BUDGET_MS):
    """Split a change into (send now, send next time): areas in priority order until the budget is used.
    Always sends at least the first one, so a change bigger than the budget still goes out, one piece per refresh."""
    todo = areas(old, new)
    now, later, spent = [], [], 0.0
    for a in todo:
        if not now or spent + a[2] <= budget:
            now.append(a)
            spent += a[2]
        else:
            later.append(a)
    return now, later


BIG_KEYS = ("big", "bigStyle", "bar", "glitch")


def merge(old, target, sent, sheet_done=True):
    """The View the screen holds after some areas were sent: old (or None for a blank screen), with the parts named
    in `sent` taken from target. sent: areas() entries. sheet_done: False while the help sheet is still wiping."""
    if old is None:
        old = blank()
    shown = dict(old)
    lines = shown["lines"] = list(old["lines"])
    strip = shown["strip"] = list(old["strip"])
    tiles = list(old["map"])
    for area in sent:
        key = area[1]
        if key == "flags":
            shown["shift"], shown["hook"] = target["shift"], target["hook"]
        elif key == "big":
            for k in BIG_KEYS:
                shown[k] = target[k]
        elif key == "sheet":
            if sheet_done:
                shown["sheet"] = target["sheet"]
        elif key.startswith("line."):
            i = int(key[5:])
            lines[i] = target["lines"][i]
        elif key.startswith("map."):
            n = int(key[4:])
            tiles[n] = target["map"][n]
        elif key.startswith("strip."):
            n = int(key[6:])
            strip[n] = target["strip"][n]
        elif key in ("chip", "status", "transport"):
            shown[key] = target[key]
    shown["map"] = "".join(tiles)
    return shown
