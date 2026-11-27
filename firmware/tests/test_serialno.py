"""The box's serial number: how it is stored in the chip, and where the box shows it."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
from box import serialno  # noqa: E402

TEAM_TEXT = "import box\n\n@box.on_start\ndef hello():\n    box.screen.text('TEAM', 5)\n"


def raw(rows, top=0x2A):
    """Rows as the chip gives them: 4 bytes each, with the error correction bits above the data."""
    return b"".join((row | top << 16).to_bytes(4, "little") for row in rows)


class Stored(unittest.TestCase):
    def test_every_number_comes_back(self):
        for number in range(1, 1000):
            serial = serialno.name(number)
            self.assertEqual(serialno.decode(raw(serialno.encode(serial))), serial)

    def test_the_exact_rows_for_box_7(self):
        # These are burned for good: changing them makes every box already burned unreadable.
        self.assertEqual(serialno.encode("313-007")[:4], [0x3301, 0x3331, 0x302D, 0x3730])
        self.assertEqual(serialno.crc(b"123456789"), 0x29B1)           # the published check value for this CRC
        self.assertEqual(serialno.encode("313-007")[4], serialno.crc(b"\x01313-007"))
        self.assertEqual((serialno.ROW, serialno.RAW_ADDRESS, serialno.RAW_BYTES), (0xC00, 0x40137000, 20))

    def test_blank_damaged_or_cut_off_is_no_serial(self):
        rows = serialno.encode("313-007")
        for bad in (bytes(20), b"\xff" * 20, b"", raw(rows)[:16], raw(rows[:4] + [0]), raw([0] + rows[1:])):
            self.assertIsNone(serialno.decode(bad))
        for at in range(5):
            for bit in range(16):
                flipped = [row ^ (1 << bit if n == at else 0) for n, row in enumerate(rows)]
                self.assertIsNone(serialno.decode(raw(flipped)))

    def test_only_real_serials_are_stored(self):
        for number in (0, 1000, -1):
            with self.assertRaises(ValueError):
                serialno.name(number)
        for serial in ("313-000", "313-7", "314-007", "313-00x", "313-0077", "313\u20137 "):
            with self.assertRaises(ValueError):
                serialno.encode(serial)


class Shown(unittest.TestCase):
    def boot(self, serial, code=None, seconds=2.75):
        box = SimBox(my_box_text=code, boot=True)
        self.addCleanup(box.close)
        box.hw.serial = serial
        box.run(seconds)
        return box, (box.engine.toasts.current(box.now_ms()) or ("", 0))[0]

    def test_the_screen_shows_it_when_the_boot_ends(self):
        self.assertEqual(self.boot("313-007")[1], "313-007")

    def test_it_goes_away_by_itself(self):
        self.assertEqual(self.boot("313-007", seconds=4.5)[1], "")

    def test_a_box_with_none_shows_nothing_and_plays(self):
        box, shown = self.boot(None)
        self.assertEqual(shown, "")
        box.hw.press_pad(0)
        box.run(0.02)
        self.assertEqual(len(box.hw.played), 1)

    def test_team_text_wins(self):
        self.assertEqual(self.boot("313-007", TEAM_TEXT)[1], "TEAM")

    def test_the_hello_says_it(self):
        box, _ = self.boot("313-007")
        box.send(cmd="hello")
        self.assertEqual(box.link.messages("hello")[-1]["hello"]["serial"], "313-007")
        self.assertIsNone(box.link.messages("hello")[0]["hello"]["serial"])


if __name__ == "__main__":
    unittest.main()
