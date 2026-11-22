"""firmware/tools/bench_audio.py reads numbers the box prints. A run that was cut off must never pass as a result."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import bench_audio  # noqa: E402

FULL = "\n".join([
    "OKBENCH firmware 10.3.2",
    "BENCH cpu_mhz 150",
    "BENCH mix_buffer_bytes 4096",
    "BENCH audio_cost_pct 8.9",
    "BENCH late_p95_ms 11",
    "some log line from the engine",
    "BENCH engine_gc_max_ms 13.6",
    "BENCH dropouts -1",
    "DONE 1",
])


class ParseTests(unittest.TestCase):
    def test_numbers_and_text(self):
        got = bench_audio.parse(FULL.replace("OKBENCH", "BENCH"))
        self.assertEqual(got["firmware"], "10.3.2")
        self.assertEqual(got["cpu_mhz"], 150)
        self.assertEqual(got["audio_cost_pct"], 8.9)
        self.assertEqual(got["engine_gc_max_ms"], 13.6)
        self.assertEqual(got["dropouts"], -1)

    def test_a_cut_off_run_raises(self):
        with self.assertRaises(ValueError):
            bench_audio.parse("BENCH firmware 10.3.2\nBENCH cpu_mhz 150\n")

    def test_done_without_the_last_number_raises(self):
        with self.assertRaises(ValueError):
            bench_audio.parse("BENCH firmware 10.3.2\nDONE 1\n")

    def test_other_lines_are_ignored(self):
        got = bench_audio.parse(FULL.replace("OKBENCH", "BENCH") + "\nBENCH too many parts here\n")
        self.assertNotIn("too", got)


class TableTests(unittest.TestCase):
    def test_every_row_is_printed(self):
        text = bench_audio.table({"cpu_mhz": 150})
        self.assertEqual(len(text.splitlines()), len(bench_audio.ROWS))
        self.assertIn("150", text)

    def test_compare_shows_both_runs(self):
        text = bench_audio.table({"cpu_mhz": 150}, before={"cpu_mhz": 125})
        line = [l for l in text.splitlines() if l.startswith("CPU clock")][0]
        self.assertIn("125", line)
        self.assertIn("150", line)


class ArgumentTests(unittest.TestCase):
    def test_port_save_and_compare(self):
        self.assertEqual(bench_audio.arguments(["/dev/x", "--json", "a.json", "--compare", "b.json"]),
                         ("/dev/x", "a.json", "b.json"))

    def test_nothing_given(self):
        self.assertEqual(bench_audio.arguments([]), (None, None, None))


if __name__ == "__main__":
    unittest.main()
