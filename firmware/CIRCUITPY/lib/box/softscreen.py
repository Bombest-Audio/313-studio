# Draws a View (view.py) into a 128 x 64 grid of pixels, in plain Python. The box draws with TileGrids instead
# (display.py); this is the reference picture. Tests use it to check where things land, and tools/make_pixfont_ts.py
# ships the same tables to the app, whose oledRender.ts draws the same layout. Pure Python.
from . import pixfont as F
from . import view as V

W, H = 128, 64
BAND_Y = ((9, 24), (24, 40), (40, 56))          # the help sheet covers these rows, one band at a time
SHEET_Y = (16, 24, 32, 40, 48)
SHEET_BAND = (0, 1, 1, 2, 2)


def new_frame():
    return [bytearray(W) for _ in range(H)]


def px(fb, x, y, v=1):
    if 0 <= x < W and 0 <= y < H:
        fb[y][x] = v


def xor_row(fb, x0, x1, y):
    for x in range(x0, x1):
        if 0 <= x < W and 0 <= y < H:
            fb[y][x] ^= 1


def rect(fb, x, y, w, h, v=1):
    for j in range(h):
        for i in range(w):
            px(fb, x + i, y + j, v)


def rect_outline(fb, x, y, w, h):
    for i in range(w):
        px(fb, x + i, y)
        px(fb, x + i, y + h - 1)
    for j in range(h):
        px(fb, x, y + j)
        px(fb, x + w - 1, y + j)


def glyph(fb, ch, x, y, scale=1, v=1):
    rows = F.glyph57(ch)
    for r in range(F.F57_H):
        line = rows[r]
        for c in range(F.F57_W):
            if line[c] == "#":
                rect(fb, x + c * scale, y + r * scale, scale, scale, v)


def text57(fb, text, x, y, inverted=False):
    """F57 text in 6 x 8 tiles with the tile's top-left at (x, y). Inverted: a white tile with dark letters."""
    if inverted:
        rect(fb, x, y, len(text) * F.F57_ADVANCE, 8, 1)
    for i, ch in enumerate(text):
        glyph(fb, ch, x + i * F.F57_ADVANCE, y + 1, 1, 0 if inverted else 1)


def text57b(fb, text, x, y, scale=2, v=1):
    """F57B: the same glyphs at scale 2 or 3 in 6 x 7 tiles, top-left at (x, y)."""
    for i, ch in enumerate(text):
        glyph(fb, ch, x + i * F.F57_ADVANCE * scale, y, scale, v)


def map_tile(fb, x, y, code):
    """One map tile: art is 7 x 7 inside the 8 x 8 cell."""
    if code == "D":
        rect(fb, x + 2, y + 2, 3, 3)
    elif code == "O":
        rect_outline(fb, x, y, 7, 7)
    elif code == "S":
        rect(fb, x, y, 7, 7)
    elif code == "M":
        rect_outline(fb, x, y, 7, 7)
        rect(fb, x + 2, y + 2, 3, 3)
    elif code == "H":
        rect(fb, x, y, 7, 7)
        rect(fb, x + 2, y + 2, 3, 3, 0)
    elif code == "X":
        rect_outline(fb, x, y, 7, 7)
        for i in range(1, 6):
            px(fb, x + i, y + i)
            px(fb, x + i, y + 6 - i)
    elif code == "P":
        rect_outline(fb, x, y, 7, 7)
        for k in range(1, 6):
            px(fb, x + 3, y + k)
            px(fb, x + k, y + 3)


def map_xy(n):
    """Top-left of pad n's tile: pad 1 (n = 0) is bottom left."""
    return 2 + 8 * (n % 4), 24 + 8 * (3 - n // 4)


def strip_tile(fb, x, y, flags, beat):
    if flags & V.FLASH:
        rect(fb, x + 1, y, 6, 8)
        return
    if flags & V.ON:
        for j in range(3, 8):
            for i in range(6):
                if not flags & V.DIM or (i + j) % 2 == 0:
                    px(fb, x + 1 + i, y + j)
    else:
        rect(fb, x + 1, y + 7, 6, 1)
        if beat:
            rect(fb, x + 1, y + 6, 6, 1)
    if flags & V.HEAD:
        rect(fb, x + 1, y, 6, 2)


def draw_chip(fb, text, kind, dx=0):
    text = text[:7]
    if kind == V.FILL:
        rect(fb, dx, 0, 46, 9)
        for i, ch in enumerate(text):
            glyph(fb, ch, 2 + dx + i * 6, 1, 1, 0)
    elif kind == V.OUTLINE:
        rect_outline(fb, dx, 0, 46, 9)
        text57(fb, text, 2 + dx, 0)
    else:
        text57(fb, text, 2 + dx, 0)


def render(view, bands=(True, True, True), chip_dx=0, chip_glitch=False):
    """The View as a frame: a list of 64 bytearrays of 128 pixels (1 = lit). bands: which help-sheet bands are in."""
    fb = new_frame()
    draw_chip(fb, view["chip"][0], view["chip"][1], chip_dx)
    if chip_glitch:
        xor_row(fb, 0, 46, 4)
    text57(fb, view["status"], 48, 0)
    if view["shift"]:
        text57(fb, "S", 108, 0, True)
    if view["hook"]:
        text57(fb, "!", 114, 0)
    t = view["transport"]
    text57(fb, {"rec": F.REC, "stop": F.STOP}.get(t, F.PLAY), 122, 0, t == "playinv")
    big = view["big"][:10]
    style = view["bigStyle"]
    if style == "bar":
        rect_outline(fb, 4, 9, 120, 14)
        text57b(fb, big, (W - len(big) * 12) // 2, 9)
        for y in range(10, 22):
            xor_row(fb, 5, 5 + int(round(118 * view["bar"])), y)
    elif style == "inv":
        rect(fb, 4, 9, 120, 14)
        text57b(fb, big, 4, 9, 2, 0)
    else:
        text57b(fb, big, 4 + (2 if view["glitch"] else 0), 9)
    if view["glitch"]:
        xor_row(fb, 4, 124, 15)
    rect(fb, 0, 23, W, 1)
    for n in range(16):
        x, y = map_xy(n)
        map_tile(fb, x, y, view["map"][n])
    for i in range(4):
        text57(fb, view["lines"][i], 40, 24 + 8 * i)
    for s in range(16):
        strip_tile(fb, 8 * s, 56, view["strip"][s], s % 4 == 0)
    if view["sheet"]:
        for b in range(3):
            if bands[b]:
                rect(fb, 0, BAND_Y[b][0], W, BAND_Y[b][1] - BAND_Y[b][0], 0)
        for i in range(5):
            if bands[SHEET_BAND[i]]:
                text57(fb, V.SHEET[i], 1, SHEET_Y[i])
    return fb


def ascii_art(fb, y0=0, y1=H, x0=0, x1=W):
    """The frame as text, for failing-test messages and quick looks."""
    return "\n".join("".join("#" if fb[y][x] else "." for x in range(x0, x1)) for y in range(y0, y1))
