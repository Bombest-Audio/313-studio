# CircuitPython's str, and a few other builtins, lack methods CPython has. CPython tests cannot see that,
# so this scans the box code for the ones that crashed or could crash on the board.
import pathlib
import re
import unittest

BOX = pathlib.Path(__file__).resolve().parent.parent / "CIRCUITPY"
BANNED = ("ljust", "rjust", "center", "zfill", "casefold", "swapcase", "title", "format_map", "expandtabs",
          "isprintable", "partition", "rpartition")


class NoMissingStrMethods(unittest.TestCase):
    def test_scan(self):
        pat = re.compile(r"\.(%s)\(" % "|".join(BANNED))
        bad = []
        for path in sorted(BOX.rglob("*.py")):
            if "adafruit" in path.parts:
                continue
            for n, line in enumerate(path.read_text().splitlines(), 1):
                if pat.search(line):
                    bad.append("%s:%d: %s" % (path.relative_to(BOX), n, line.strip()))
        self.assertEqual(bad, [], "str methods CircuitPython does not have")


if __name__ == "__main__":
    unittest.main()
