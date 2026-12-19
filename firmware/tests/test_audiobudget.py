"""audiobudget.py decides how long a block of sound must be so a garbage collection cannot make it drop out, and the
engine acts on it. The numbers come from the first box (issue #23)."""
import unittest
from unittest import mock

from boxcase import BoxCase
from box import audiobudget
from box import engine as enginemod


class BudgetTests(unittest.TestCase):
    def test_block_lengths(self):
        self.assertEqual(audiobudget.block_ms(1024), 11)
        self.assertEqual(audiobudget.block_ms(2048), 23)
        self.assertEqual(audiobudget.block_ms(4096), 46)

    def test_a_normal_collection_fits_a_23_ms_block(self):
        for gc_ms in (13, 14, 16, 19):                        # the longest seen in a five minute run was 15.9 ms
            self.assertTrue(audiobudget.fits(gc_ms, 2048), gc_ms)

    def test_a_collection_that_takes_twice_as_long_does_not(self):
        for gc_ms in (20, 29, 31):                            # 29 ms: the collector had to trace everything twice
            self.assertFalse(audiobudget.fits(gc_ms, 2048), gc_ms)
            self.assertTrue(audiobudget.fits(gc_ms, 4096), gc_ms)

    def test_a_normal_collection_never_fit_the_first_setting(self):
        self.assertFalse(audiobudget.fits(14, 1024))


class StockOutput:
    """audiobusio.I2SOut on stock CircuitPython: no refill counter."""


class EventOutput:
    """audiobusio.I2SOut with patch 0001: a read-only count, 0 before anything plays."""

    def __init__(self, count=0):
        self.dma_refill_recoveries = count


class UnsupportedCounterOutput:
    """A patched build on a port that cannot count: the property reads None."""
    dma_refill_recoveries = None


class DeinitOutput:
    @property
    def dma_refill_recoveries(self):
        raise ValueError("Object has been deinitialized and can no longer be used. Create a new object.")


FROZEN = "box/hw.py"                 # __file__ of a module frozen into the firmware
ON_DRIVE = "/lib/box/hw.py"          # __file__ of the same module loaded from the CIRCUITPY drive


class FirmwareChoiceTests(unittest.TestCase):
    def test_the_event_firmware_gets_23_ms_blocks(self):
        self.assertTrue(audiobudget.event_firmware(EventOutput(), FROZEN))
        self.assertEqual(audiobudget.mix_bytes(EventOutput(), FROZEN), 2048)
        self.assertEqual(audiobudget.block_ms(audiobudget.mix_bytes(EventOutput(7), FROZEN)), 23)

    def test_stock_circuitpython_keeps_46_ms_blocks(self):
        self.assertEqual(audiobudget.mix_bytes(StockOutput(), ON_DRIVE), 4096)
        self.assertEqual(audiobudget.mix_bytes(StockOutput(), FROZEN), 4096)   # frozen code alone is not enough

    def test_the_research_build_without_frozen_code_keeps_46_ms_blocks(self):
        self.assertEqual(audiobudget.mix_bytes(EventOutput(), ON_DRIVE), 4096)

    def test_anything_unsure_picks_the_stock_size(self):
        for out, where in ((None, FROZEN), (UnsupportedCounterOutput(), FROZEN), (DeinitOutput(), FROZEN),
                           (EventOutput(True), FROZEN), (EventOutput("0"), FROZEN),
                           (EventOutput(), ""), (EventOutput(), None), (EventOutput(), "lib/box/hw.py")):
            self.assertFalse(audiobudget.event_firmware(out, where), (out, where))
            self.assertEqual(audiobudget.mix_bytes(out, where), 4096)


class EngineTimesItsCollectionsTests(BoxCase):
    """The engine times each collection it starts. The pretend box's clock only moves when a test moves it, so a
    collection here takes as long as the test says."""

    def collection_takes(self, ms):
        saved = enginemod._gc_collect
        self.addCleanup(setattr, enginemod, "_gc_collect", saved)

        def slow():
            self.box.now += ms / 1000.0
        enginemod._gc_collect = slow

    def warnings(self):
        return [m["log"] for m in self.box.link.messages("log") if "memory cleanup took" in m["log"]]

    def test_normal_and_doubled_collections_say_nothing(self):
        for ms in (14, 27, 29):                               # 27 ms: measured with one 200-item list in team code
            self.collection_takes(ms)
            self.engine._timed_collect()
        self.assertEqual(self.warnings(), [])

    def test_a_collection_too_long_for_the_mixer_is_reported_once(self):
        self.collection_takes(44)
        self.engine._timed_collect()
        self.engine._timed_collect()
        self.assertEqual(len(self.warnings()), 1)
        self.assertIn("44 ms", self.warnings()[0])
        self.assertIn("(46 ms)", self.warnings()[0])

    def test_the_warning_follows_the_mixer_in_use(self):
        self.hw.mixer_bytes = 2048
        self.collection_takes(27)
        self.engine._timed_collect()
        self.assertIn("(23 ms)", self.warnings()[0])

    def test_the_gap_a_collection_waits_for_follows_what_it_measured(self):
        self.collection_takes(29)
        self.engine._timed_collect()
        self.assertEqual(self.engine._gc_ms, 31)
        self.collection_takes(5)
        self.engine._timed_collect()
        self.assertEqual(self.engine._gc_ms, enginemod.GC_MS)    # never less than the usual allowance

    def test_a_pass_with_no_step_due_never_asks_the_sequencer(self):
        calls = []
        beat = type(self.engine.beat)                # patched on the class: Beat has slots
        real = beat.tick
        with mock.patch.object(beat, "tick", lambda *a, **k: calls.append(a) or real(*a, **k)):
            self.key("PLAY")
            self.box.run(1.0)                        # 100 passes, 8 steps
        self.assertLessEqual(len(calls), 10)


if __name__ == "__main__":
    unittest.main()
