# Fixed-width text for the OLED: one tile per character, so changing one letter redraws only that letter.
# Pure Python: display.py passes in the displayio TileGrid and the font, so CPython tests can use fakes.
#
# Why not adafruit_display_text's Label (measured on the box with lessons/01_screen/probe_text.py):
# a Label rebuilds its whole line on every change and the whole line is redrawn. Changing the last digit of a
# 13-character line stopped the main loop ~12 ms with a Label and ~2 ms with a grid (scale 2: ~10 ms vs ~3 ms).


def fit(text, cols):
    """Cut or pad text with spaces to exactly cols characters."""
    text = text[:cols]
    return text + " " * (cols - len(text))


UNKNOWN = 255                     # a code not looked up in the font yet


def _lut(font):
    """One table per font: ASCII code -> tile number. A bytearray index costs far less than a dict lookup on the box,
    and 128 bytes per font is cheap where a list per grid was not (about 0.5 KB each)."""
    lut = getattr(font, "_textgrid_lut", None)
    if lut is None:
        lut = bytearray([UNKNOWN] * 128)
        try:
            font._textgrid_lut = lut
        except AttributeError:            # a font that takes no attributes (a built-in one): this grid keeps its own
            pass
    return lut


class TextGrid:
    def __init__(self, tiles, font, cols):
        """tiles: a TileGrid cols wide and 1 tall, cut from font.bitmap. font: has get_glyph(code) -> .tile_index."""
        self.tiles = tiles
        self.font = font
        self.cols = cols
        self._index = {}          # character -> tile number, so the font is only searched once per character
        self._lut = _lut(font)    # the same for ASCII, by code, shared by every grid on this font
        self._drawn = [None] * cols   # the tile each column shows now. None: nothing drawn yet
        self._raw = None          # the last text passed in, before fitting: the cheap "nothing changed" check
        self._shift = 0
        self.set("")

    def _tile(self, ch):
        t = self._index.get(ch)
        if t is None:
            glyph = self.font.get_glyph(ord(ch))
            if glyph is not None:
                t = glyph.tile_index
            elif ch != "?":
                t = self._tile("?")           # a character the font doesn't have shows as ?
            else:
                t = 0
            self._index[ch] = t
        return t

    @property
    def text(self):
        return None if self._raw is None else fit(self._raw, self.cols)

    def set(self, text, shift=0):
        """Show text. shift is added to every tile number: a font that keeps an inverted copy of each glyph after the
        plain ones is drawn inverted with shift = its glyph count. Returns True if anything on screen changed.
        Measured on the box, Python is slow and making new strings is slower: this touches no string but `text`
        itself on the usual (ASCII) path, and writes only the tiles that change."""
        if text == self._raw and shift == self._shift:   # the usual case: the engine redraws 10 times a second
            return False
        self._raw, self._shift = text, shift
        codes = text.encode()
        if len(codes) != len(text):                      # not plain ASCII: one character at a time
            return self._set_chars(text, shift)
        lut, drawn, tiles = self._lut, self._drawn, self.tiles   # locals are faster than attribute lookups
        n = len(codes)
        changed = False
        for i in range(self.cols):
            c = codes[i] if i < n else 32
            t = lut[c]
            if t == UNKNOWN:
                t = self._tile(chr(c))
                if t < UNKNOWN:
                    lut[c] = t
            t += shift
            if drawn[i] != t:                            # only touch the tiles that change
                tiles[i] = t
                drawn[i] = t
                changed = True
        return changed

    def _set_chars(self, text, shift):
        text = fit(text, self.cols)
        drawn, tiles = self._drawn, self.tiles
        changed = False
        for i in range(self.cols):
            t = self._tile(text[i]) + shift
            if drawn[i] != t:
                tiles[i] = t
                drawn[i] = t
                changed = True
        return changed
