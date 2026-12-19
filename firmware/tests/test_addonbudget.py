"""Check how the add-on scheduler leaves room for beat steps when a simulated bus runs slowly.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import addonbudget as B  # noqa: E402
from box import addonread, hooks  # noqa: E402


class Clock:
    def __init__(self):
        self.ms = 0

    def __call__(self):
        return self.ms


class FakeAddon:
    """Wanted, due every tick, and each tick takes `cost` ms of the clock."""

    def __init__(self, clock, cost):
        self.clock, self.cost = clock, cost
        self.wanted = True
        self.ticks = []

    def ready(self, now):
        return self.wanted

    def tick(self, now, bus):
        self.ticks.append(now)
        self.clock.ms += self.cost


def addons(clock, *costs):
    return [("a%d" % i, FakeAddon(clock, c)) for i, c in enumerate(costs)]


def stepped(order):
    return [len(addon.ticks) for _, addon in order]


class Budget(unittest.TestCase):
    def test_no_beat_steps_every_add_on_that_fits_in_one_pass(self):
        clock = Clock()
        order = addons(clock, 1, 1, 1)
        self.assertEqual(B.AddonBudget().run(order, None, clock, None), ["a0", "a1", "a2"])

    def test_an_add_on_that_would_end_inside_the_guard_waits(self):
        clock = Clock()
        order = addons(clock, 1)
        plan = B.AddonBudget()
        # Not measured yet: expected FIRST_GUESS_MS (2). 2 + GUARD_MS (3) does not fit in 4 ms.
        self.assertEqual(plan.run(order, None, clock, 4), [])
        self.assertEqual(plan.waits, 1)
        self.assertEqual(plan.run(order, None, clock, 5), ["a0"])

    def test_it_learns_a_slow_add_on_and_waits_for_a_gap_it_fits_in(self):
        clock = Clock()
        order = addons(clock, 30)
        plan = B.AddonBudget()
        plan.run(order, None, clock, None)          # no beat: it steps, and takes 30 ms
        self.assertEqual(plan.cost["a0"], 30)
        self.assertEqual(plan.run(order, None, clock, clock.ms + 32), [])
        self.assertEqual(plan.run(order, None, clock, clock.ms + 33), ["a0"])

    def test_a_shorter_step_brings_the_estimate_down_halfway(self):
        clock = Clock()
        order = addons(clock, 20)
        plan = B.AddonBudget()
        plan.run(order, None, clock, None)
        order[0][1].cost = 2
        plan.run(order, None, clock, None)
        self.assertEqual(plan.cost["a0"], 11)        # (20 + 2) / 2, rounded up

    def test_one_pass_spends_at_most_pass_ms_and_the_rest_go_next_pass(self):
        clock = Clock()
        order = addons(clock, 2, 2, 2, 2, 2, 2)
        plan = B.AddonBudget()
        for _ in range(6):                            # measure each once (no beat, one per pass is guaranteed)
            plan.run(order, None, clock, None)
        for _, addon in order:
            addon.ticks = []
        passes = [plan.run(order, None, clock, None) for _ in range(3)]
        self.assertTrue(all(len(p) == 2 for p in passes))    # 2 ms + 2 ms, then the next would pass 4 ms
        self.assertEqual(stepped(order), [1] * 6)            # everyone got a turn in three passes

    def test_a_slow_add_on_goes_first_once_there_is_room(self):
        clock = Clock()
        order = addons(clock, 10, 1)
        plan = B.AddonBudget()
        plan.cost.update(a0=10, a1=1)
        self.assertEqual(plan.run(order, None, clock, clock.ms + 6), ["a1"])     # a0 does not fit: a1 still runs
        self.assertEqual(plan.run(order, None, clock, clock.ms + 100), ["a0"])   # a0 first; then the pass is full

    def test_it_forgets_a_one_off_slow_step_after_waiting_a_while(self):
        clock = Clock()
        order = addons(clock, 1)
        plan = B.AddonBudget()
        plan.cost["a0"] = 500                       # the chip held the bus once
        for _ in range(3):
            self.assertEqual(plan.run(order, None, clock, clock.ms + 100), [])
            clock.ms += B.FORGET_MS // 2
        self.assertEqual(plan.cost["a0"], 250)
        while not plan.run(order, None, clock, clock.ms + 100):
            clock.ms += B.FORGET_MS
        self.assertEqual(plan.cost["a0"], 32)       # it ran (1 ms): halfway from 62 down to 1, rounded up

    def test_add_ons_no_team_reads_cost_nothing(self):
        clock = Clock()
        order = addons(clock, 50)
        order[0][1].wanted = False
        self.assertFalse(B.AddonBudget.has_work(order, 0))
        self.assertEqual(B.AddonBudget().run(order, None, clock, None), [])
        self.assertEqual(clock.ms, 0)

    def test_a_slow_step_is_reported_once(self):
        clock, said = Clock(), []
        order = addons(clock, 12)
        plan = B.AddonBudget(said.append)
        plan.run(order, None, clock, None)
        plan.run(order, None, clock, None)
        self.assertEqual(len(said), 1)
        self.assertIn("a0 add-on took 12 ms", said[0])
        self.assertEqual((plan.steps, plan.longest_step, plan.longest_pass), (2, 12, 12))

    def test_a_real_driver_is_ready_only_when_wanted_and_due(self):
        touch = addonread.make("touch", 0x5A, lambda line: None)
        self.assertFalse(touch.ready(0))
        touch.touched()
        self.assertTrue(touch.ready(0))


class SlowBus:
    """An MPR121 on a bus where every transfer takes `ms` of pretend time (a chip holding the clock low)."""

    def __init__(self, box, ms):
        self.box, self.ms, self.reads = box, ms, 0

    def _wait(self):
        self.box.now += self.ms / 1000

    def write(self, addr, data):
        self._wait()

    def read(self, addr, n):
        self._wait()
        return bytearray(n)

    def write_read(self, addr, data, n):
        self._wait()
        self.reads += 1
        return bytearray(b"\x01\x00")[:n]          # electrode 0 touched


class SlowAddonOnTheBox(BoxCase):
    """The real engine on the pretend box with a beat playing and a team reading a touch add-on on a slow bus."""
    MY_BOX = (
        "import box\n"
        "@box.every(0.02)\n"
        "def look():\n"
        "    if 'touch' in box.addons:\n"
        "        box.addons['touch'].touched()\n"
    )
    TRANSFER_MS = 13       # not a divisor of a 125 ms step, so the reads do not fall into step with the beat

    def lateness(self, seconds):
        """Play the beat for this long. Returns how late each step was played (ms), by the clock when it played."""
        late = []
        play = self.engine._play_beat_sounds

        def timed(now):
            dispatch = self.box.now_ms()
            fired = play(now)
            for i in range(fired):
                late.append(dispatch - self.engine.beat.due_times[i])
            return fired

        self.engine._play_beat_sounds = timed
        self.engine._cmd_beat({"action": "play"})
        self.box.run(seconds)
        self.engine._cmd_beat({"action": "stop"})
        return late

    def plug_in_slow_touch(self):
        self.hw.plug_in("touch")
        self.bus = SlowBus(self.box, self.TRANSFER_MS)
        self.hw.addon_bus = self.bus

    def test_a_slow_add_on_does_not_make_a_due_step_late(self):
        self.plug_in_slow_touch()
        late = self.lateness(3)
        self.assertGreater(len(late), 15)
        # Steps are only looked for once per pretend tick (10 ms), so up to one tick late is the pretend box itself.
        self.assertLessEqual(max(late), 10)
        self.assertGreater(self.bus.reads, 10)                  # and the add-on still got read, between steps
        self.assertEqual(self.box.hw.addons["touch"].touched(), [0])

    def test_a_timer_that_starts_the_beat_gets_the_first_step_before_addon_work(self):
        with patch.object(hooks, "run_timers", side_effect=lambda now: self.engine.beat.play()):
            with patch.object(self.hw, "tick_addons", wraps=self.hw.tick_addons) as tick_addons:
                now = self.box.now_ms()
                self.engine.tick(now)
                self.assertTrue(self.engine.beat.playing)
                self.assertEqual(self.engine.beat.step, -1)
                tick_addons.assert_not_called()

                self.engine.tick(now + 10)
                self.assertEqual(self.engine.beat.step, 0)
                tick_addons.assert_called_once_with(self.engine.clock, self.engine.beat.next_at)

    def test_without_the_beat_deadline_the_same_add_on_makes_steps_late(self):
        """The check above has teeth: ignore when the next step is due and the slow reads push steps late."""
        self.plug_in_slow_touch()
        tick_addons = self.hw.tick_addons
        self.hw.tick_addons = lambda clock, next_step_at: tick_addons(clock, None)
        self.assertGreaterEqual(max(self.lateness(3)), self.TRANSFER_MS)


if __name__ == "__main__":
    unittest.main()
