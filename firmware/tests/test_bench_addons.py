"""The add-on bench (tools/bench_addons.py): its payload is one program the box can compile, and its report parses.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
from pathlib import Path
import sys
import unittest

FIRMWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FIRMWARE / "tools"))

import bench_addons  # noqa: E402

PRINTED = "\r\n".join([
    "add-ons: touch, gamepad",
    "BENCH firmware 10.3.2 on 2026-11-21",
    "BENCH addons gamepad+touch",
    "BENCH idle_late_max_ms 4",
    "BENCH tick_us_max_touch 310",
    "BENCH read_late_max_ms 5",
    "BENCH addon_steps 812",
    "BENCH addon_step_max_ms 1",
    "BENCH addon_pass_max_ms 2",
    "BENCH addon_waits 9",
    "DONE 1",
    "",
])


class BenchAddons(unittest.TestCase):
    def test_the_payload_compiles_as_one_program(self):
        program = bench_addons.device_program('{"name": "x"}')
        compile(program, "bench", "exec")
        self.assertIn("def measure_beat", program)
        self.assertTrue(program.rstrip().endswith("run_addons('{\"name\": \"x\"}', %d, %d)"
                                                  % (bench_addons.BEAT_MS, bench_addons.TICK_SECONDS)))

    def test_its_say_wins_over_the_audio_benchs(self):
        """measure_beat() prints through say(): the add-on payload's own, with its prefix, comes later."""
        program = bench_addons.device_program("{}")
        self.assertGreater(program.rindex("def say("), program.index("def measure_beat"))

    def test_parse_reads_the_metrics_in_order(self):
        got = bench_addons.parse(PRINTED)
        self.assertEqual(got["addons"], "gamepad+touch")
        self.assertEqual(got["read_late_max_ms"], 5)
        self.assertEqual(list(got)[:3], ["firmware", "addons", "idle_late_max_ms"])
        self.assertIn("tick_us_max_touch", bench_addons.table(got))

    def test_parse_rejects_a_run_that_did_not_finish_or_lost_a_metric(self):
        for printed in (PRINTED.replace("DONE 1", ""), PRINTED.replace("BENCH addon_waits 9\r\n", ""),
                        PRINTED.replace("BENCH addon_steps 812", "BENCH addon_steps lots")):
            with self.subTest(printed=printed[-60:]), self.assertRaises(ValueError):
                bench_addons.parse(printed)


if __name__ == "__main__":
    unittest.main()
