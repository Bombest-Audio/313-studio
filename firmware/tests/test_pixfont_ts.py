"""The app's copy of the pixel font is generated from pixfont.py, so the firmware stays the one source of truth."""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "firmware", "tools")


def load_tool(name="make_pixfont_ts"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PixfontTsTests(unittest.TestCase):
    def test_committed_file_matches_the_firmware_font(self):
        tool = load_tool()
        with open(tool.OUT, newline="") as f:
            committed = f.read()
        self.assertEqual(committed, tool.generate(),
                         "app/src/ui/pixfont.generated.ts is out of date. Run: python3 firmware/tools/make_pixfont_ts.py")

    def test_every_glyph_is_in_the_file(self):
        tool = load_tool()
        text = tool.generate()
        self.assertEqual(text.count("],\n"), len(tool.pixfont.F57))


class OledFixtureTests(unittest.TestCase):
    def test_committed_frames_match_the_firmware_renderer(self):
        tool = load_tool("dump_oled_frames")
        with open(tool.OUT, newline="") as f:
            committed = f.read()
        self.assertEqual(committed, tool.generate(),
                         "app/test/fixtures/oled-frames.json is out of date. Run: python3 firmware/tools/dump_oled_frames.py")


if __name__ == "__main__":
    unittest.main()
