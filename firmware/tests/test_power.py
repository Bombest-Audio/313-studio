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


class VolumeLimit(unittest.TestCase):
    """The level sent to the amp follows the power source as it changes, not only when someone sets the volume."""

    def test_on_usb_the_asked_volume_goes_through(self):
        limit = power.VolumeLimit(cap=0.5)
        self.assertEqual(limit.ask(0.8), 0.8)

    def test_on_batteries_the_volume_is_scaled_down(self):
        limit = power.VolumeLimit(cap=0.5)
        limit.power(False)
        self.assertEqual(limit.ask(0.8), 0.4)

    def test_a_computer_plugged_in_after_the_boot_lifts_the_cap(self):
        """Switched on before USB was ready: capped. Then the computer shows up: back to the asked volume."""
        limit = power.VolumeLimit(cap=0.5)
        limit.power(False)
        limit.ask(0.8)
        self.assertEqual(limit.power(True), 0.8)

    def test_unplugging_puts_the_cap_back_without_anyone_touching_the_volume(self):
        limit = power.VolumeLimit(cap=0.5)
        limit.ask(1.0)
        self.assertEqual(limit.power(False), 0.5)

    def test_no_change_of_power_means_nothing_to_send(self):
        limit = power.VolumeLimit(cap=0.5)
        limit.ask(0.8)
        self.assertIsNone(limit.power(True))
        limit.power(False)
        self.assertIsNone(limit.power(False))

    def test_the_asked_volume_is_kept_between_0_and_1(self):
        limit = power.VolumeLimit(cap=0.5)
        self.assertEqual(limit.ask(7), 1.0)
        self.assertEqual(limit.ask(-1), 0.0)


if __name__ == "__main__":
    unittest.main()
