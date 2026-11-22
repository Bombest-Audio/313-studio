import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CIRCUITPY", "lib"))

from box.textgrid import TextGrid, fit  # noqa: E402


class Glyph:
    def __init__(self, tile_index):
        self.tile_index = tile_index


class FakeFont:
    """Tile number = character code. No glyph for codes above 126, like terminalio's ASCII font."""

    def __init__(self):
        self.lookups = 0

    def get_glyph(self, code):
        self.lookups += 1
        return Glyph(code) if code <= 126 else None


class RecordingTiles:
    """A TileGrid stand-in that remembers every tile write."""

    def __init__(self, cols):
        self.cells = [None] * cols
        self.writes = []

    def __setitem__(self, i, tile):
        self.cells[i] = tile
        self.writes.append(i)


def make(cols=8):
    tiles = RecordingTiles(cols)
    font = FakeFont()
    return TextGrid(tiles, font, cols), tiles, font


def shown(tiles):
    return "".join(chr(t) for t in tiles.cells)


class FitTests(unittest.TestCase):
    def test_pads_and_cuts(self):
        self.assertEqual(fit("ab", 4), "ab  ")
        self.assertEqual(fit("abcdef", 4), "abcd")
        self.assertEqual(fit("", 2), "  ")


class TextGridTests(unittest.TestCase):
    def test_first_set_writes_every_tile(self):
        grid, tiles, _ = make()
        self.assertEqual(shown(tiles), " " * 8)
        self.assertEqual(sorted(tiles.writes), list(range(8)))

    def test_only_changed_characters_are_written(self):
        grid, tiles, _ = make()
        grid.set("BPM 120")
        tiles.writes = []
        self.assertTrue(grid.set("BPM 121"))
        self.assertEqual(tiles.writes, [6])
        self.assertEqual(shown(tiles), "BPM 121 ")

    def test_same_text_changes_nothing(self):
        grid, tiles, _ = make()
        grid.set("KICK")
        tiles.writes = []
        self.assertFalse(grid.set("KICK"))
        self.assertFalse(grid.set("KICK    "))      # padding makes it the same text
        self.assertEqual(tiles.writes, [])

    def test_long_text_is_cut(self):
        grid, tiles, _ = make(4)
        grid.set("SNARE")
        self.assertEqual(shown(tiles), "SNAR")

    def test_unknown_character_shows_question_mark(self):
        grid, tiles, _ = make(3)
        grid.set("aéb")
        self.assertEqual(shown(tiles), "a?b")

    def test_font_searched_once_per_character(self):
        grid, tiles, font = make()
        grid.set("AAAA")
        grid.set("ABAB")
        grid.set("BABA")
        self.assertEqual(font.lookups, 3)              # space, A, B

    def test_shift_draws_the_tiles_after_the_plain_ones(self):
        grid, tiles, _ = make(3)
        grid.set("AB", 1000)
        self.assertEqual(tiles.cells, [ord("A") + 1000, ord("B") + 1000, ord(" ") + 1000])
        tiles.writes = []
        self.assertTrue(grid.set("AB"))                  # the same text, plain again: every tile changes
        self.assertEqual(shown(tiles), "AB ")
        self.assertEqual(sorted(tiles.writes), [0, 1, 2])

    def test_grids_on_one_font_share_its_lookups(self):
        font = FakeFont()
        a = TextGrid(RecordingTiles(4), font, 4)
        b = TextGrid(RecordingTiles(4), font, 4)
        a.set("AB")
        b.set("BA")
        self.assertEqual(font.lookups, 3)                # space, A, B: once for both grids

    def test_text_property(self):
        grid, _, _ = make(4)
        grid.set("hi")
        self.assertEqual(grid.text, "hi  ")


if __name__ == "__main__":
    unittest.main()
