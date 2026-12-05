"""Check the benchmark protocol, argument handling and the payload's integration with the engine."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, PropertyMock, patch

FIRMWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FIRMWARE / "tools"))
sys.path.insert(0, str(FIRMWARE))

import bench_audio  # noqa: E402
import box_check  # noqa: E402
from sim.simbox import FakeDisplay, FakeHardware  # noqa: E402
import box  # noqa: E402
from box import api, engine  # noqa: E402

METRICS = dict.fromkeys((name for name, _ in bench_audio.ROWS), 1)
METRICS.update(firmware="10.3.2 on 2026-11-21", cpu_mhz=150, mix_buffer_bytes=4096, audio_cost_pct=8.9)
FULL = "\r\n".join([*(f"BENCH {name} {value}" for name, value in METRICS.items()), "DONE 1", ""])


class ParseTests(unittest.TestCase):
    def test_reads_all_metrics_and_ignores_other_output(self):
        got = bench_audio.parse("Engine log: DONE 1\r\n" + FULL)
        self.assertEqual(got, METRICS)

    def test_missing_metric_or_partial_marker_is_rejected(self):
        for printed in (FULL.replace("BENCH cpu_mhz 150\r\n", ""),
                        FULL.replace("DONE 1", "DONE 10"), FULL.rstrip(),
                        FULL.replace("DONE 1", "log mentions DONE 1")):
            with self.subTest(printed=printed), self.assertRaises(ValueError):
                bench_audio.parse(printed)

    def test_duplicate_and_non_numeric_metrics_are_rejected(self):
        for printed in ("BENCH cpu_mhz 150\r\n" + FULL, FULL.replace("150", "NaN"), FULL.replace("150", "oops")):
            with self.subTest(printed=printed), self.assertRaises(ValueError):
                bench_audio.parse(printed)

    def test_compare_shows_both_runs(self):
        comparison = bench_audio.table(METRICS, before=dict(METRICS, cpu_mhz=125))
        line = next(line for line in comparison.splitlines() if line.startswith("CPU clock"))
        self.assertEqual(line.split()[-2:], ["125", "150"])


class CommandTests(unittest.TestCase):
    def test_path_arguments_do_not_need_json_extensions(self):
        options = bench_audio.arguments(["--json", "output", "--compare", "baseline", "/dev/x"])
        self.assertEqual((options.port, options.json, options.compare), ("/dev/x", Path("output"), Path("baseline")))

    def test_malformed_command_exits_before_opening_a_port(self):
        with patch.object(box_check, "open_port") as open_port, redirect_stdout(io.StringIO()):
            for argv in (["--json"], ["--unknown"], ["/dev/x", "/dev/y"]):
                with self.subTest(argv=argv), patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                    bench_audio.main(argv)
            open_port.assert_not_called()

    def test_invalid_or_legacy_baseline_never_interrupts_a_box(self):
        with TemporaryDirectory() as folder, patch.object(box_check, "open_port") as open_port:
            baseline = Path(folder) / "baseline"
            for text in ("[]", "broken JSON", json.dumps(METRICS)):
                baseline.write_text(text)
                with self.subTest(text=text), self.assertRaises(SystemExit):
                    bench_audio.main(["/dev/x", "--compare", str(baseline)])
            open_port.assert_not_called()

    def test_a_complete_run_can_be_saved_and_compared(self):
        serial_port = Mock()
        serial_context = MagicMock()
        serial_context.__enter__.return_value = serial_port
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(io.StringIO()),
            patch.object(box_check, "open_port", return_value=serial_context),
            patch.object(box_check, "check", return_value=FULL) as check,
        ):
            report = Path(folder) / "report"
            bench_audio.main(["/dev/x", "--json", str(report)])
            results = json.loads(report.read_text())
            self.assertEqual(results["method"], bench_audio.METHOD)
            self.assertEqual(results["firmware"], METRICS["firmware"])
            bench_audio.main(["/dev/x", "--compare", str(report)])
            # Earlier reports are still comparable. Their refill count is unavailable.
            old_report = dict(results)
            del old_report["dma_refill_recoveries"]
            for method in (2, 3):
                report.write_text(json.dumps(dict(old_report, method=method)))
                bench_audio.main(["/dev/x", "--compare", str(report)])
            self.assertEqual(check.call_count, 4)
            self.assertIs(check.call_args.args[0], serial_port)
            serial_context.__exit__.assert_called()


class DevicePayloadTests(unittest.TestCase):
    def test_payload_uses_starter_and_runs_the_real_engine_loop(self):
        with TemporaryDirectory() as root:
            result = self.run_payload(root)
        self.assertEqual(result["dma_refill_recoveries"], -1)      # a plain output (stock firmware) cannot count them

    def test_payload_counts_refill_recoveries_on_the_research_firmware(self):
        for counter in ([5, 8], [0xFFFFFFFE, 1]):
            samples = iter(counter)
            playing_on_read = []

            def read_counter():
                playing_on_read.append(box.beat.playing)
                return next(samples)

            out = Mock()
            type(out).dma_refill_recoveries = PropertyMock(side_effect=read_counter)
            with self.subTest(counter=counter), TemporaryDirectory() as root:
                result = self.run_payload(root, out)
                self.assertEqual(result["dma_refill_recoveries"], 3)
                self.assertEqual(playing_on_read, [False, True])

    def test_original_restart_counter_is_not_reported_as_a_refill_recovery(self):
        with TemporaryDirectory() as root:
            result = self.run_payload(root, Mock(underruns=7))
        self.assertEqual(result["dma_refill_recoveries"], -1)

    def test_audio_cost_includes_the_loud_stage_when_present(self):
        with TemporaryDirectory() as root:
            self.run_payload(root, loud=Mock())

    def run_payload(self, root, out=None, loud=None):
        hardware = FakeHardware()
        hardware.loud = loud
        hardware.mixer_bytes = 4096                 # the size the engine ended on is what the bench reports
        hardware.out = out or Mock(spec=["play", "stop"])   # like stock firmware: no counter at all
        hardware.synth.release_all = Mock()
        hardware.send_synth.release_all = Mock()
        display = FakeDisplay()
        display.ok = True
        root = Path(root)
        saved = root / "project.json"
        saved.write_text('{"name":"A different project"}')
        elapsed = 0

        def clock():
            nonlocal elapsed
            elapsed += 1
            return elapsed

        class MixerFactory:
            @staticmethod
            def _make_mixer(voices, size):
                return Mock()

        class EngineWithFakeHardware(engine.Engine):
            def __init__(self, link):
                hardware.mixer = MixerFactory._make_mixer(3, 4096)
                super().__init__(hardware=hardware, link=link, root=str(root), clock=clock, display=display)

        mocked_modules = {
            "microcontroller": SimpleNamespace(cpu=SimpleNamespace(frequency=150_000_000)),
        }
        firmware = SimpleNamespace(version="CircuitPython 10.3.2 test")
        output = io.StringIO()
        self.addCleanup(api.bind, None)
        with (
            patch.dict(sys.modules, mocked_modules),
            patch.object(box, "hw", SimpleNamespace(Hardware=MixerFactory), create=True),
            patch.object(engine, "Engine", EngineWithFakeHardware),
            patch("os.uname", return_value=firmware),
            patch("gc.mem_free", return_value=150000, create=True),
            redirect_stdout(output),
        ):
            exec(bench_audio.device_program(bench_audio.STARTER.read_text()), {})
        result = bench_audio.parse(output.getvalue())
        self.assertEqual(result["mix_buffer_bytes"], 4096)
        self.assertGreater(result["steps"], 0)
        self.assertGreater(result["screen_sends"], 0)
        self.assertEqual(saved.read_text(), '{"name":"A different project"}')
        self.assertEqual(box.beat.tempo, 120)
        hardware.out.stop.assert_called_once_with()
        hardware.out.play.assert_called_once_with(loud or hardware.mixer)
        return result


if __name__ == "__main__":
    unittest.main()
