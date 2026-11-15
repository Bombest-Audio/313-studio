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


class TextGrid:
    def __init__(self, tiles, font, cols):
        """tiles: a TileGrid cols wide and 1 tall, cut from font.bitmap. font: has get_glyph(code) -> .tile_index."""
        self.tiles = tiles
        self.font = font
        self.cols = cols
        self._index = {}          # character -> tile number, so the font is only searched once per character
        self._text = None         # None: nothing drawn yet, so the first set() writes every tile
        self._raw = None          # the last text passed in, before fit(): the cheap "nothing changed" check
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
        return self._text

    def set(self, text):
        """Show text. Returns True if anything on screen changed."""
        if text == self._raw:                 # the usual case: the engine redraws 10 times a second
            return False
        self._raw = text
        text = fit(text, self.cols)
        old = self._text
        if text == old:
            return False
        tiles = self.tiles                    # locals are faster than attribute lookups in a loop
        tile = self._tile
        for i in range(self.cols):
            ch = text[i]
            if old is None or old[i] != ch:   # only touch the tiles that change
                tiles[i] = tile(ch)
        self._text = text
        return True
