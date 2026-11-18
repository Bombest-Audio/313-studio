"""Is the box on USB power or on batteries? The answer sets the volume ceiling (pins.BATTERY_VOLUME_CAP).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box import power  # noqa: E402


class OnUsb(unittest.TestCase):
    def test_the_sense_pin_high_means_usb(self):
        self.assertTrue(power.on_usb(True, False))

    def test_a_computer_talking_over_usb_means_usb_even_when_the_sense_pin_reads_low(self):
        """The first RP2350-Plus board: board.VBUS_SENSE read False while it ran from a laptop (Nov 17)."""
        self.assertTrue(power.on_usb(False, True))

    def test_no_sense_and_no_computer_means_batteries(self):
        self.assertFalse(power.on_usb(False, False))

    def test_a_board_with_no_sense_pin_is_treated_as_usb(self):
        """No pin to read: don't halve the volume on a guess."""
        self.assertTrue(power.on_usb(None, False))


if __name__ == "__main__":
    unittest.main()
