"""The finished game in firmware/examples/flagships: the box plays a tune, and one or two players play it back in time.
A robot player here presses the right pads at the right moment, or late, or wrong.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase  # noqa: E402
from box import hooks, project as projectmod  # noqa: E402


def read(name):
    with open(os.path.join(ROOT, "examples", "flagships", name)) as f:
        return f.read()


class GameCase(BoxCase):
    PROJECT = read("game_project.json")
    MY_BOX = read("game.py")

    def setUp(self):
        random.seed(1)
        super().setUp()
        self.beat = self.engine.beat
        self.game = sys.modules["my_box"]
        self.texts, self.sounds = [], []
        show, play = self.engine.screen_text, self.engine.play_sound

        def keep_text(text, seconds):
            self.texts.append(text)
            show(text, seconds)

        def keep_sound(name, pitch=None):
            if name not in ("kick", "hat"):
                self.sounds.append(name)
            play(name, pitch)
        self.engine.screen_text, self.engine.play_sound = keep_text, keep_sound
        self.box.run(2)                               # "PRESS PLAY" has been and gone

    def tearDown(self):
        self.assertEqual(hooks.errors + self.box.link.messages("err"), [])
        self.assertFalse(hooks.paused())

    def to_step(self, step):
        for _ in range(500):
            self.box.run(0.01)
            if self.beat.step == step:
                return
        self.fail("the beat never got to step %d" % step)

    def next_bar(self):
        self.to_step(15)
        self.to_step(0)

    def start(self, players=1):
        self.pad(players - 1)
        self.key("PLAY")
        self.to_step(0)

    def play(self, late=0.0, skip=(), wrong=()):
        """Play the tune back in this bar, each note `late` seconds after its step (before, if less than 0). skip and
        wrong are the notes, counted from 0, to leave out or to play on another pad."""
        start, step_ms = self.box.now, self.beat.step_ms()
        for i, (step, pad) in enumerate(list(self.game.tune)):
            wait = start + step * step_ms / 1000 + late - self.box.now
            if wait > 0.005:
                self.box.run(wait)
            if i not in skip:
                self.hw.press_pad((pad + 8) % 16 if i in wrong else pad)
                self.box.run(0.02)
                self.hw.release_pad((pad + 8) % 16 if i in wrong else pad)
        self.to_step(15)

    def turn(self, **how):
        """From the start of a listening bar: hear the tune, then play it back. Ends at the start of the next bar."""
        self.next_bar()
        self.play(**how)
        self.to_step(0)


class ProjectTest(GameCase):
    def test_loads_without_errors(self):
        p, errors = projectmod.load(self.PROJECT, self.engine._kit_voices())
        self.assertEqual(errors, [])
        pitches = [p["sounds"][name]["pitch"] for name in p["pads"]]
        self.assertEqual(pitches, sorted(set(pitches)))              # sixteen notes, going up
        self.assertFalse(set(p["pads"]) & set(p["beat"]["patterns"][0]))


class TuneTest(GameCase):
    def test_the_first_level_is_three_notes_on_the_bottom_row(self):
        for seed in range(20):
            random.seed(seed)
            self.game.level = 1
            self.game.write_tune()
            self.assertEqual([step for step, _ in self.game.tune], [4, 8, 12])
            self.assertTrue(all(pad < 4 for _, pad in self.game.tune))
            self.assertEqual(self.beat.tempo, 80)

    def test_every_level_is_longer_or_faster(self):
        last = None
        for level in range(1, 40):
            self.game.level = level
            self.game.write_tune()
            steps = [step for step, _ in self.game.tune]
            self.assertEqual(steps, sorted(set(steps)))
            self.assertTrue(all(4 <= step <= 14 for step in steps))
            self.assertTrue(all(0 <= pad <= 15 for _, pad in self.game.tune))
            now = (len(steps), self.beat.tempo)
            if last:
                change = (1, 0) if level <= 16 and level % 2 == 0 else (0, min(5, 180 - last[1]))
                self.assertEqual((now[0] - last[0], now[1] - last[1]), change)
            last = now
        self.assertEqual(last[0], 11)
        self.assertEqual(self.beat.tempo, 180)

    def test_the_box_plays_the_tune_and_shows_the_pads(self):
        self.start()
        del self.sounds[:]
        self.next_bar()
        self.assertEqual(self.sounds, ["n%d" % (pad + 1) for _, pad in self.game.tune])
        self.assertEqual(self.texts[-5:], ["LEVEL 1"] + ["PAD %d" % (pad + 1) for _, pad in self.game.tune] +
                         ["YOUR TURN"])

    def test_the_help_goes_away_after_level_3(self):
        self.start()
        for level in range(1, 5):
            self.assertEqual(self.game.level, level)
            del self.texts[:]
            self.turn()
            self.assertEqual(any(text.startswith("PAD") for text in self.texts), level <= 3, level)


class TimingTest(GameCase):
    def test_last_note_can_finish_across_the_bar_at_fast_tempos(self):
        for tempo in (125, 180):
            self.start()
            self.game.tune = [(4, 0), (8, 1), (14, 2)]
            self.beat.tempo = tempo
            self.next_bar()
            start = self.box.now
            for step, pad in self.game.tune:
                wait = start + step * self.beat.step_ms() / 1000 + 0.22 - self.box.now
                self.box.run(wait)
                self.pad(pad)
            self.box.run(0.12)
            self.assertEqual((self.game.score, self.game.lives, self.game.level), ([3], [3], 2))
            self.key("PLAY")
            self.box.run(8)

    def test_last_notes_window_survives_step_zero_for_two_players(self):
        self.start(players=2)
        self.game.tune = [(4, 0), (8, 1), (14, 2)]
        self.beat.tempo = 180
        self.next_bar()
        self.to_step(4)
        self.pad(0)
        self.to_step(8)
        self.pad(1)
        self.to_step(0)
        self.assertEqual((self.game.lives, self.game.player), ([3, 3], 0))
        self.box.run(0.04)
        self.pad(2)
        self.assertEqual((self.game.score, self.game.lives, self.game.player), ([3, 0], [3, 3], 1))

    def test_last_note_times_out_after_its_window_across_the_bar(self):
        self.start(players=2)
        self.game.tune = [(4, 0), (8, 1), (14, 2)]
        self.beat.tempo = 180
        self.next_bar()
        self.to_step(4)
        self.pad(0)
        self.to_step(8)
        self.pad(1)
        self.to_step(0)
        self.assertEqual(self.game.lives, [3, 3])
        self.box.run(0.12)
        self.assertEqual((self.game.lives, self.game.player), ([2, 3], 1))

    def test_close_notes_must_be_played_in_order(self):
        self.start()
        self.game.tune = [(4, 0), (5, 1), (14, 2)]
        self.beat.tempo = 125
        self.next_bar()
        self.to_step(4)
        self.box.run(0.03)
        self.pad(1)
        self.assertEqual((self.game.score, self.game.lives), ([0], [2]))

    def test_close_notes_can_be_played_a_little_late_in_order(self):
        self.start()
        self.game.tune = [(4, 0), (5, 1), (14, 2)]
        self.beat.tempo = 125
        self.next_bar()
        self.play(late=0.08)
        self.to_step(0)
        self.assertEqual((self.game.score, self.game.lives), ([3], [3]))

    def test_a_right_turn_goes_up_a_level(self):
        self.start()
        first = list(self.game.tune)
        self.turn()
        self.assertEqual((self.game.level, self.game.score, self.game.lives), (2, [3], [3]))
        self.assertIn("coin", self.sounds)
        self.assertNotEqual(self.game.tune, first)

    def test_a_little_early_or_late_counts(self):
        for late in (-0.08, 0.05, 0.15, 0.22):
            self.start()
            self.turn(late=late)
            self.assertEqual((self.game.level, self.game.lives), (2, [3]), late)
            self.key("PLAY")
            self.box.run(8)

    def test_too_early_or_too_late_costs_a_life(self):
        for late in (-0.14, 0.29):
            self.start()
            self.turn(late=late)
            self.assertEqual((self.game.level, self.game.lives), (1, [2]), late)
            self.key("PLAY")
            self.box.run(8)

    def test_a_wrong_pad_or_a_missing_note_costs_one_life_and_the_tune_stays(self):
        for how in ({"wrong": (1,)}, {"skip": (0,)}, {"skip": (2,)}, {"skip": (0, 1, 2)}, {"wrong": (0, 1, 2)}):
            self.start()
            tune = list(self.game.tune)
            self.turn(**how)
            self.assertEqual((self.game.level, self.game.lives), (1, [2]), how)
            self.assertEqual(self.game.tune, tune)
            self.assertIn("2 LIVES", self.texts)
            self.key("PLAY")
            self.box.run(8)

    def test_pads_hit_while_listening_cost_nothing(self):
        self.start()
        for pad in range(16):
            self.pad(pad)
        self.next_bar()
        self.pad(9)                                                 # and in the first beat of your own turn
        self.assertEqual(self.game.lives, [3])


class GameOverTest(GameCase):
    def test_three_misses_end_the_game(self):
        self.start()
        self.turn()
        for _ in range(3):
            self.assertTrue(self.beat.playing)
            self.turn(skip=(0,))
        self.assertFalse(self.beat.playing)
        del self.texts[:]
        self.box.run(7)
        self.assertEqual(self.texts, ["GAME OVER", "SCORE 3", "PRESS PLAY"])

    def test_play_starts_again_from_level_1(self):
        self.start()
        self.turn()
        self.turn()
        self.key("PLAY")                                            # stop in the middle
        self.box.run(8)
        self.start()
        self.assertEqual((self.game.level, self.game.score, self.game.lives), (1, [0], [3]))
        self.assertEqual(self.beat.tempo, 80)

    def test_a_long_game(self):
        self.start()
        notes = 0
        for level in range(1, 25):
            self.assertEqual(self.game.level, level)
            notes += len(self.game.tune)
            self.turn(late=0.05)
        self.assertEqual((self.game.score, self.game.lives), ([notes], [3]))


class TwoPlayerTest(GameCase):
    def test_both_play_the_same_tune_and_keep_their_own_score(self):
        self.start(players=2)
        self.next_bar()
        self.assertEqual(self.texts[-1], "P1 GO")
        self.play()
        self.to_step(0)
        self.assertEqual(self.texts[-1], "P2 GO")
        self.play(skip=(1,))
        self.to_step(0)
        self.assertEqual((self.game.level, self.game.score, self.game.lives), (2, [3, 1], [3, 2]))

    def test_the_game_goes_on_until_both_are_out(self):
        self.start(players=2)
        for _ in range(3):
            self.next_bar()
            self.play(skip=(0,))
            self.to_step(0)
            self.play()
            self.to_step(0)
        self.assertEqual(self.game.lives, [0, 3])
        for _ in range(3):
            self.next_bar()
            self.assertEqual(self.texts[-1], "P2 GO")
            self.play(skip=(0,))
            self.to_step(0)
        self.assertFalse(self.beat.playing)
        score = self.game.score[1]
        self.assertEqual(self.game.score, [0, 3 + 4 + 4])
        del self.texts[:]
        self.box.run(8)
        self.assertEqual(self.texts, ["GAME OVER", "P2 WINS", "0 TO %d" % score, "PRESS PLAY"])

    def test_a_tie(self):
        self.start(players=2)
        for _ in range(3):
            self.next_bar()
            for _ in range(2):
                self.play(skip=(0,))
                self.to_step(0)
        self.box.run(4)
        self.assertIn("A TIE", self.texts)

    def test_pads_hit_during_the_result_do_not_change_the_players(self):
        self.start(players=2)
        self.key("PLAY")
        self.pad(0)
        self.box.run(8)
        self.assertEqual(self.game.players, 2)
        self.pad(0)
        self.assertEqual((self.game.players, self.texts[-1]), (1, "1 PLAYER"))


class SwipeTest(GameCase):
    def swipe(self):
        self.hw.swipe("left")
        self.box.run(0.02)

    def test_a_swipe_plays_the_tune_again_once_a_level(self):
        for players in (1, 2):
            self.start(players)
            self.next_bar()
            self.swipe()
            del self.sounds[:]
            self.next_bar()
            self.next_bar()
            self.assertEqual(self.sounds, ["n%d" % (pad + 1) for _, pad in self.game.tune])
            self.assertEqual(self.game.lives, [3] * players)
            self.assertEqual(self.game.player, 0)
            self.swipe()                                            # a second one does nothing
            self.play(skip=(0,))
            self.to_step(0)
            self.swipe()                                            # a lost turn does not restore the replay
            self.assertFalse(self.game.again)
            if players == 1:
                self.next_bar()
            else:
                self.play(skip=(0,))
                self.to_step(0)
                self.next_bar()
            self.play()
            self.to_step(0)
            self.assertEqual(self.game.score[0], 3)
            self.key("PLAY")
            self.box.run(8)

    def test_swipe_refunds_an_interrupted_turn_for_each_player(self):
        for players in (1, 2):
            self.start(players)
            self.next_bar()
            self.to_step(4)
            self.pad(self.game.tune[0][1])
            self.assertEqual(self.game.score[0], 1)
            self.swipe()
            self.assertEqual(self.game.score[0], 0)
            self.next_bar()
            self.next_bar()
            self.play()
            self.to_step(0)
            self.assertEqual(self.game.score[0], 3)
            self.key("PLAY")
            self.box.run(8)

    def test_stopped_swipe_and_pending_replay_do_not_change_new_game(self):
        for stop_pending in (False, True):
            self.start()
            old = list(self.game.tune)
            if stop_pending:
                self.swipe()
            self.key("PLAY")
            self.box.run(8)
            self.swipe()
            self.start()
            self.assertEqual(self.game.level, 1)
            self.assertNotEqual(self.game.tune, old)
            self.key("PLAY")
            self.box.run(8)

    def test_a_swipe_while_the_box_plays(self):
        self.start()
        self.swipe()
        self.next_bar()
        self.assertIsNone(self.game.player)
        self.turn()
        self.assertEqual((self.game.level, self.game.lives), (2, [3]))


class RandomPlayTest(GameCase):
    def test_mashing_the_pads(self):
        rng = random.Random(6)
        for _ in range(4):
            self.key("PLAY")
            for _ in range(150):
                self.pad(rng.randrange(16), rng.random() * 0.1)
                if rng.random() < 0.05:
                    self.hw.swipe(rng.choice(("left", "right", "up")))
            self.box.run(20)


if __name__ == "__main__":
    unittest.main()
