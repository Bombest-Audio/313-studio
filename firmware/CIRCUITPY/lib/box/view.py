# What the OLED shows, as plain data. Pure Python: the engine builds a state dict, build() turns it into a View dict,
# display.py draws it on the box, and the simulator and the app draw the same dict. Layout: docs/box-ux.md B2 to B8.
# The cost model and plan() (docs/box-ux.md C) decide how much of a change fits in one screen send.
from .toast import display_name  # noqa: F401  (re-exported: the one place names are made fit for the screen)

# Pad tile codes: Blank, Dot, Outline, Solid, Mark (dot + outline), Hole, Centre, muted (X), Plus
GRID_CODES = "BDOSMHCXP"
# Step row flags (one int per step)
ON, HEAD = 1, 4

LABEL_COLS = 6        # the left strip: label and note line
TAKE_COLS = 10        # a takeover holds at most 10 characters
BIG_COLS = 6          # up to this many characters use the scale 3 value (5 when an arrow shows)
PLAIN, INV = "plain", "inv"


def fit(text, width, right=False):
    """Pad text with spaces to width. CircuitPython str has no ljust or rjust, so this does it by hand."""
    gap = " " * (width - len(text))
    return gap + text if right else text + gap


def note_text(text):
    """A note-line reply: capitals, underscores as spaces, cut to the strip's 6 columns."""
    return text.upper().replace("_", " ")[:LABEL_COLS]


# ---------- build: state in, View out ----------
def grid_mode(s):
    """Which grid the pads show. Demo lock and LIVE show the home grid, whatever mode is latched underneath."""
    if s.get("locked") or s.get("live"):
        return None
    return s.get("mode")


def label_for(s):
    """[text, style] for the left strip. Priority: demo, mic, LIVE, mode, home (empty). SHIFT never changes it."""
    if s.get("locked"):
        return ["DEMO", PLAIN]
    if s.get("mic"):
        return ["MIC", INV]
    if s.get("live"):
        return ["REC", INV] if s.get("playing") else ["LIVE", PLAIN]
    mode = s.get("mode")
    if not mode:
        return ["", PLAIN]
    style = PLAIN if s.get("held") else INV
    if mode == "PATTERN":
        return [("PAT %d" % s.get("pattern", 1))[:LABEL_COLS], style]
    if mode == "TEMPO":
        return [("%dBPM" % s.get("tempo", 120))[:LABEL_COLS], style]
    return [mode[:LABEL_COLS], style]


def grid_for(s):
    """16 tile codes, pad 1 first (bottom left; the renderer places them). docs/box-ux.md B4."""
    pads = s["pads"]
    sel = s.get("sel", 0)
    muted = s.get("muted", ())
    mode = grid_mode(s)
    out = []
    if mode == "SOUND":
        for n in range(16):
            out.append("S" if n == sel and pads[n] else ("O" if pads[n] else "B"))
    elif mode == "PATTERN":
        count, cur, queued = s.get("pattern_count", 1), s.get("pattern", 1) - 1, s.get("queued")
        chain = s.get("chain") or ()
        for n in range(16):
            if n < count:
                if chain:
                    out.append("H" if n == cur else ("S" if (n + 1) in chain else "O"))
                else:
                    out.append("S" if n == cur else "O")
            else:
                out.append("P" if n == count and count < 16 else "B")
        if queued is not None and 0 < queued <= count and s.get("blink"):
            out[queued - 1] = "S"
    elif mode == "TEMPO":
        taps = s.get("beat_count", 0)
        for n in range(16):
            out.append(("S" if n < taps else "O") if n < 4 else "B")
    elif mode == "STEP":
        steps = s.get("steps", ())
        head = s.get("head", -1) if s.get("playing") else -1
        for n in range(16):
            on = n < len(steps) and bool(steps[n])
            if n == head:
                out.append("H" if on else "C")
            else:
                out.append("S" if on else "O")
    elif mode == "MUTE":
        for n in range(16):
            name = pads[n]
            out.append("B" if not name else ("X" if name in muted else "O"))
    else:
        fired = s.get("fired", ())
        for n in range(16):
            name = pads[n]
            if not name:
                c = "B"
            elif name in muted:
                c = "X"
            elif n == sel:
                c = "M"
            else:
                c = "D"
            if n in fired and name:
                c = "S"
            out.append(c)
    return "".join(out)


def row_for(s):
    """16 ints: ON where any sound in the current pattern has a hit, HEAD on the playhead while playing."""
    hits = s.get("row_hits", ())
    head = s.get("head", -1) if s.get("playing") else -1
    out = []
    for i in range(16):
        v = ON if i < len(hits) and hits[i] else 0
        if i == head:
            v |= HEAD
        out.append(v)
    return out


def _take(label, value, style=PLAIN, arrow="", bar=None, glitch=False):
    return {"label": label[:TAKE_COLS], "value": value[:TAKE_COLS], "arrow": arrow, "style": style,
            "bar": None if bar is None else float(bar), "glitch": bool(glitch)}


def take_for(s):
    """The takeover, or None. Order: an error, the save bar, any other message, a knob turned in the last second.
    s["toast"] is (text, priority) from toast.Toasts.current(); s["knob"] is (label, value, arrow) or None."""
    toast = s.get("toast")
    if toast and toast[1] >= 3:
        return _take("", toast[0], INV)
    bar = s.get("save_bar")
    if bar is not None:
        return _take("SAVE", "", bar=bar)
    if toast:
        return _take("MIC" if s.get("mic") else "", toast[0], glitch=s.get("glitch"))
    knob = s.get("knob")
    if knob:
        return _take(str(knob[0]), str(knob[1]), arrow=knob[2] if len(knob) > 2 else "")
    return None


def note_for(s):
    note = s.get("note")
    return note_text(note) if note else ""


def build(s):
    """State dict in, View dict out (docs/box-ux.md B3). The engine must give pads (16 sound names or None)."""
    return {
        "label": label_for(s),
        "note": note_for(s),
        "marks": {"shift": bool(s.get("shift")), "hook": bool(s.get("hook_paused"))},
        "grid": grid_for(s),
        "row": row_for(s),
        "take": take_for(s),
    }


def fades(view):
    """True if this View's S tiles are hits the renderer fades out within the step (home, LIVE and DEMO grids).
    False for a screen still being drawn from blank, whose label has not been sent yet."""
    label = view["label"]
    return label is not None and label[0] in ("", "LIVE", "REC", "DEMO")


def playing(view):
    return any(f & HEAD for f in view["row"])


# ---------- cost model and plan (docs/box-ux.md C) ----------
# Measured on the first box with tools/bench_screen.py (2026-11-19, SH1106 on a 400 kHz bus): a 6 x 6 row cell 1.2 ms,
# a 12 x 12 pad tile 2.2 ms (2 pages) or 2.9 ms (3 pages), a one-page band across the screen 7.9 ms, a two-page band
# 12 to 15 ms, the whole takeover at once about 54 ms. Most of it is wire time: at 100 kHz the band takes 35 ms.
AREA_MS, PAGE_COL_MS = 0.8, 0.055
REFRESH_BUDGET_MS = 12
SEND_PYTHON_MS = 2.0               # the Python part of a send on the box (plan, merge, writing the tiles), measured
BAND_PAGES = (1, 1, 1, 1, 1, 1, 1)  # the takeover's seven bands, top down, one page each: y0-7, y8-15 ... y48-55
FADE_PRIORITY = 5


def cost(width_px, pages):
    """Milliseconds one changed rectangle takes to send: a fixed part per area plus a part per page-column."""
    return AREA_MS + PAGE_COL_MS * width_px * pages


def _tile_pages(n):
    """How many 8-row pages pad n's 12 x 12 tile touches."""
    y = 14 * (3 - n // 4)
    return (y + 11) // 8 - y // 8 + 1


TILE_MS = [2.3 if _tile_pages(n) == 2 else 4.0 for n in range(16)]   # measured: the model says 2.1 and 2.8
ROW_MS = cost(6, 1)
LABEL_MS = cost(36, 2)
NOTE_MS = cost(36, 2)
MARKS_MS = cost(6, 3)
TAKE_MS = cost(128, 7)
TAKE_TEXT_MS = cost(128, 5)        # a takeover's text changing while it shows: 37 ms measured
BAND_MS = [cost(128, p) for p in BAND_PAGES]
BANDS = len(BAND_PAGES)

# Area keys, made once: building "row.%d" strings for every send is a real cost on the box.
ROW_KEYS = ["row.%d" % n for n in range(16)]
GRID_KEYS = ["grid.%d" % n for n in range(16)]
TAKE_KEYS = ["take.%d" % b for b in range(BANDS)]
_WHERE = {}                          # key -> (part, index), for merge() and display.py
for _n in range(16):
    _WHERE[ROW_KEYS[_n]] = ("row", _n)
    _WHERE[GRID_KEYS[_n]] = ("grid", _n)
for _b in range(BANDS):
    _WHERE[TAKE_KEYS[_b]] = ("band", _b)


def where(key):
    """(part, index) for a row, grid or band key, or (key, None) for label, note, marks and take."""
    return _WHERE.get(key) or (key, None)


def blank():
    """The View of a screen nothing has been drawn on. Every area of a real View differs from it."""
    return {"label": None, "note": None, "marks": None, "grid": " " * 16, "row": [None] * 16, "take": None}


ALL, NONE = "1" * BANDS, "0" * BANDS


def bands(v):
    """Which takeover bands show, top down, as a mask of one character per band. A settled View: all with a takeover, none without.
    Only a View merged in the middle of a wipe carries its own "bands" key."""
    b = v.get("bands")
    if b is not None:
        return b
    return ALL if v["take"] is not None else NONE


def _take_change_ms(a, b):
    """A takeover changing while it shows. Any text change costs TAKE_TEXT_MS: on the box (2026-11-22) a new value or
    label took 37 ms however few characters changed, where counting only the changed width said 22 to 30 ms. The text
    is centred, so a new length moves it across the whole width."""
    if a.get("style") != b.get("style") or (a.get("bar") is None) != (b.get("bar") is None):
        return TAKE_MS
    ms = 0.0
    if (a["label"] != b["label"] or a["value"] != b["value"] or a["arrow"] != b["arrow"]
            or a["glitch"] != b["glitch"]):
        ms += TAKE_TEXT_MS
    if a["bar"] != b["bar"]:
        ms += cost(100, 2)
    return ms or AREA_MS


def areas(old, new, whole=False):
    """What differs between two Views, as (priority, key, ms) in send order. Lower priority numbers go first.
    Keys: row.n, take.b and marks (0), label and note (1), grid.n (2, or 5 for a hit fade on a home grid), take (3).
    take.b is one band of a takeover wiping in or out while the beat plays, top down. It goes right after the row
    cells so the busy screens (STEP, with tiles changing every step) cannot starve it. whole: no wipe, one hard cut.
    While a takeover covers the screen the grid, strips and marks under it are not sent: they go when it leaves.
    Runs on every step: it skips whole parts that did not change and fills one list per priority instead of sorting."""
    if old is None:
        old = blank()
    first, strips, tiles, take, fades_ = [], [], [], [], []
    orow, nrow = old["row"], new["row"]
    if orow != nrow:
        for n in range(16):
            if orow[n] != nrow[n]:
                first.append((0, ROW_KEYS[n], ROW_MS))
    shown, want = bands(old), bands(new)
    wipe = shown != want and not whole and playing(new)
    if wipe:
        b = shown.index("0" if want == ALL else "1")            # the top band still to change
        first.append((0, TAKE_KEYS[b], BAND_MS[b]))
    if not (want == ALL and shown == ALL):
        if old["marks"] != new["marks"]:
            first.append((0, "marks", MARKS_MS))
        same_label = old["label"] == new["label"]
        if not same_label:
            strips.append((1, "label", LABEL_MS))
        if old["note"] != new["note"]:
            strips.append((1, "note", NOTE_MS))
        og, ng = old["grid"], new["grid"]
        if og != ng:
            fade = same_label and fades(new)
            for n in range(16):
                a, b = og[n], ng[n]
                if a != b:
                    if fade and (a == "S" or b == "S"):
                        fades_.append((FADE_PRIORITY, GRID_KEYS[n], TILE_MS[n]))
                    else:
                        tiles.append((2, GRID_KEYS[n], TILE_MS[n]))
    if shown == want:
        if want == ALL and old["take"] != new["take"]:
            take.append((3, "take", _take_change_ms(old["take"], new["take"])))
    elif not wipe:
        take.append((3, "take", TAKE_MS))                        # stopped, or forced: a hard cut
    return first + strips + tiles + take + fades_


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


def merge(old, target, sent):
    """The View the screen holds after some areas were sent: old (or None for a blank screen), with the parts named
    in `sent` taken from target. sent: areas() entries. In a wipe the result has a "bands" mask (see bands())."""
    if old is None:
        old = blank()
    shown = dict(old)
    mask = None
    row = tiles = None
    for area in sent:
        part, n = where(area[1])
        if part == "row":
            if row is None:
                row = shown["row"] = list(old["row"])
            row[n] = target["row"][n]
        elif part == "grid":
            if tiles is None:
                tiles = list(old["grid"])
            tiles[n] = target["grid"][n]
        elif part == "take":
            shown["take"] = target["take"]
            mask = list(bands(target))
        elif part == "band":
            if mask is None:
                mask = list(bands(old))
            mask[n] = bands(target)[n]
            if target["take"] is not None:
                shown["take"] = target["take"]
        else:
            shown[part] = target[part]
    if tiles is not None:
        shown["grid"] = "".join(tiles)
    if mask is None:
        return shown                       # no band moved: old's mask (a "bands" key, if any) still holds
    mask = "".join(mask)
    shown.pop("bands", None)
    if mask == NONE:
        shown["take"] = None
    elif mask != ALL:
        shown["bands"] = mask              # mid-wipe: the View alone can't say which bands show
    return shown
