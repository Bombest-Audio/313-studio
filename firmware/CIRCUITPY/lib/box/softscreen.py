# Draws a View (view.py) into a 128 x 64 grid of pixels, in plain Python. The box draws with TileGrids instead
# (display.py); this is the reference picture. Tests use it to check where things land, and tools/make_pixfont_ts.py
# ships the same tables to the app, whose oledRender.ts draws the same layout. Pure Python.
from . import pixfont as F
from . import view as V

W, H = 128, 64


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


BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
GRID_X, GRID_PITCH, TILE = 37, 14, 12      # docs/box-ux.md B2
ROW_Y = 58


def dither(fb, x, y, w, h, level):
    """Hide the pixels of an area whose Bayer value is below level (0, 4, 8, 12 or 16)."""
    for j in range(h):
        for i in range(w):
            if BAYER[(y + j) & 3][(x + i) & 3] < level:
                px(fb, x + i, y + j, 0)


def pad_tile(fb, x, y, code, fade=0):
    """One 12 x 12 pad tile with its top-left at (x, y). fade 1 to 3 dithers a solid tile (Bayer 4, 8, 12)."""
    if code == "D":
        rect(fb, x + 5, y + 5, 2, 2)
    elif code == "O":
        rect_outline(fb, x, y, TILE, TILE)
    elif code == "S":
        rect(fb, x, y, TILE, TILE)
        if fade:
            dither(fb, x, y, TILE, TILE, fade * 4)
    elif code == "M":
        rect_outline(fb, x, y, TILE, TILE)
        rect(fb, x + 5, y + 5, 2, 2)
    elif code == "H":
        rect(fb, x, y, TILE, TILE)
        rect(fb, x + 4, y + 4, 4, 4, 0)
    elif code == "C":
        rect_outline(fb, x, y, TILE, TILE)
        rect(fb, x + 4, y + 4, 4, 4)
    elif code == "X":
        for i in range(5):
            px(fb, x + 3 + i, y + 3 + i)
            px(fb, x + 7 - i, y + 3 + i)
    elif code == "P":
        rect(fb, x + 3, y + 6, 7, 1)
        rect(fb, x + 6, y + 3, 1, 7)


def map_xy(n):
    """Top-left of pad n's tile: pad 1 (n = 0) is bottom left."""
    return GRID_X + GRID_PITCH * (n % 4), GRID_PITCH * (3 - n // 4)


def row_cell(fb, k, flags, y=ROW_Y):
    """Step k of the step row: the playhead solid, a step with hits an outline, an empty step a line at the bottom."""
    x = 1 + 8 * k
    if flags & V.HEAD:
        rect(fb, x, y, 6, 6)
    elif flags & V.ON:
        rect_outline(fb, x, y, 6, 6)
    else:
        rect(fb, x, y + 5, 6, 1)


def take_layout(take):
    """Where a takeover's parts go: (label_x, value_scale, value_x, value_y, arrow_x or None)."""
    label, value, arrow = take["label"][:10], take["value"][:10], take["arrow"]
    lx = (W - len(label) * 6 + 1) // 2
    scale = 3 if len(value) <= (V.BIG_COLS - 1 if arrow else V.BIG_COLS) else 2
    vx = (W - len(value) * 6 * scale + 1) // 2
    vy = 20 if scale == 3 else 24
    ax = None if not arrow else (3 if arrow == "<" else 113)
    return lx, scale, vx, vy, ax


def draw_take(fb, take):
    inv = take["style"] == V.INV
    v = 0 if inv else 1
    dx = 2 if take["glitch"] else 0
    if inv:
        rect(fb, 0, 4, W, 40)
    lx, scale, vx, vy, ax = take_layout(take)
    for i, ch in enumerate(take["label"][:10]):
        glyph(fb, ch, lx + i * 6 + dx, 9, 1, v)
    if take["bar"] is not None:
        rect_outline(fb, 14, 24, 100, 12)
        rect(fb, 16, 26, int(96 * min(1.0, max(0.0, take["bar"])) + 0.5), 8)
    if take["value"]:
        text57b(fb, take["value"][:10], vx + dx, vy, scale, v)
    if ax is not None:
        text57b(fb, take["arrow"], ax, 24, 2, v)
    if take["glitch"]:
        xor_row(fb, 0, W, 15)


def draw_label(fb, label):
    text, style = label[0][:V.LABEL_COLS], label[1]
    if not text:
        return
    inv = style == V.INV
    if inv:
        rect(fb, 0, 0, 36, 9)               # an inverted label is always six columns wide
    for i, ch in enumerate(text):
        glyph(fb, ch, i * 6, 1, 1, 0 if inv else 1)


def render(view, fade=0):
    """The View as a frame: a list of 64 bytearrays of 128 pixels (1 = lit). fade 0 to 3 ages the hit tiles of a
    home grid within their step (docs/box-ux.md B8); the View itself never says how old a hit is."""
    fb = new_frame()
    for k in range(16):
        row_cell(fb, k, view["row"][k])
    take = view["take"]
    if take is not None:
        draw_take(fb, take)
        return fb
    for n in range(16):
        x, y = map_xy(n)
        pad_tile(fb, x, y, view["grid"][n], fade)
    draw_label(fb, view["label"])
    for i, ch in enumerate(view["note"][:V.LABEL_COLS]):
        glyph(fb, ch, i * 6, 11)
    marks = view["marks"]
    if marks["shift"]:
        rect(fb, 122, 0, 6, 9)
        glyph(fb, "S", 122, 1, 1, 0)
    if marks["hook"]:
        glyph(fb, "!", 122, 11)
    return fb


def ascii_art(fb, y0=0, y1=H, x0=0, x1=W):
    """The frame as text, for failing-test messages and quick looks."""
    return "\n".join("".join("#" if fb[y][x] else "." for x in range(x0, x1)) for y in range(y0, y1))
