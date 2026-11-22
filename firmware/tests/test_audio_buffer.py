"""The mixer buffer size was measured on the first box (issue 23). hw.py needs the real hardware, so read the number
from its source instead of importing it."""
import os
import re
import unittest

HW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CIRCUITPY", "lib", "box", "hw.py")


class MixerBufferTests(unittest.TestCase):
    def setUp(self):
        with open(HW) as f:
            self.source = f.read()

    def test_buffer_rides_out_a_garbage_collection(self):
        # 1024 bytes (23 ms) dropped out on a 13 ms stall and 2048 bytes still dropped out; 4096 bytes played clean.
        m = re.search(r"^MIX_BUFFER_BYTES = (\d+)$", self.source, re.M)
        self.assertIsNotNone(m, "hw.py must set MIX_BUFFER_BYTES")
        self.assertGreaterEqual(int(m.group(1)), 4096)

    def test_the_mixer_uses_it(self):
        self.assertIn("buffer_size=MIX_BUFFER_BYTES", self.source)


if __name__ == "__main__":
    unittest.main()
