"""A recording the mixer will not play (wrong sample rate, not a WAV, no memory) must not stop the box.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import importlib.util
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box.clipvoices import ClipVoices  # noqa: E402


def real_hw():
    """lib/box/hw.py itself, with the CircuitPython modules it imports faked."""
    names = ("audiobusio", "audiomixer", "analogio", "digitalio", "keypad", "supervisor", "synthio")
    pins = Mock(FN_KEYS={}, SHOULDER={}, ROLL_OFF_S=0.025, AUDIO_OUT="i2s")
    spec = importlib.util.find_spec("box.hw")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {name: Mock() for name in names}), patch.object(box, "pins", pins, create=True):
        spec.loader.exec_module(module)
    return module.Hardware


class Voice:
    """A mixer voice: it plays until the test says the recording is over."""

    def __init__(self):
        self.playing = False
        self.played = []

    def play(self, wave):
        self.played.append(wave)
        self.playing = True

    def stop(self):
        self.playing = False


class ClipVoicesTest(unittest.TestCase):
    """Which player a recording gets, with real files so an open one can be told from a closed one."""

    def setUp(self):
        self.voices = [Voice() for _ in range(4)]
        self.opened = []
        self.clips = ClipVoices(self.voices, lambda file: self.opened.append(file) or file)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(self.clips.stop)
        self.paths = [os.path.join(folder.name, "%d.wav" % i) for i in range(6)]
        for path in self.paths:
            with open(path, "wb"):
                pass

    def play(self, *numbers):
        for n in numbers:
            self.clips.play(self.paths[n])

    def playing(self):
        return sorted(os.path.basename(v.played[-1].name)[0] for v in self.voices if v.playing)

    def test_four_recordings_ring_together(self):
        self.play(0, 1, 2, 3)
        self.assertEqual(self.playing(), ["0", "1", "2", "3"])

    def test_a_fifth_takes_the_place_of_the_oldest(self):
        self.play(0, 1, 2, 3, 0, 4)                  # 0 was hit again, so 1 is the oldest
        self.assertEqual(self.playing(), ["0", "2", "3", "4"])

    def test_the_same_recording_starts_again_and_is_not_opened_again(self):
        self.play(0, 0, 0)
        self.assertEqual(self.playing(), ["0"])
        self.assertEqual(len(self.opened), 1)

    def test_a_quiet_player_is_used_before_one_that_rings(self):
        self.play(0, 1, 2, 3)
        self.voices[2].playing = False
        self.play(4)
        self.assertEqual(self.playing(), ["0", "1", "3", "4"])

    def test_no_more_files_are_open_than_there_are_players(self):
        self.play(0, 1, 2, 3, 4, 5, 0, 1)
        self.assertEqual(sum(not f.closed for f in self.opened), 4)

    def test_a_voice_is_stopped_before_its_file_is_closed(self):
        voice = self.voices[0]
        self.play(0)
        file = self.opened[0]
        closed_at_stop = []
        voice.stop = lambda: closed_at_stop.append(file.closed)
        self.clips.stop()
        self.assertEqual((closed_at_stop, file.closed), ([False], True))

    def test_stop_lets_go_of_every_file_and_the_next_hit_opens_it_new(self):
        self.play(0, 1)
        self.clips.stop()
        self.assertEqual(self.playing(), [])
        self.assertTrue(all(f.closed for f in self.opened))
        self.play(0)
        self.assertEqual(len(self.opened), 3)

    def test_a_file_that_will_not_play_leaves_its_player_free(self):
        self.voices[0].play = Mock(side_effect=ValueError("sample rate"))
        with self.assertRaises(ValueError):
            self.play(0)
        self.assertTrue(self.opened[0].closed)
        self.play(1, 2, 3)
        self.assertEqual(self.playing(), ["1", "2", "3"])

    def test_a_recording_that_is_not_there_cuts_nothing(self):
        self.play(0, 1, 2, 3)
        with self.assertRaises(OSError):
            self.clips.play(self.paths[4] + ".gone")
        self.assertEqual(self.playing(), ["0", "1", "2", "3"])
        self.play(4)                                 # and 0 is still the oldest
        self.assertEqual(self.playing(), ["1", "2", "3", "4"])

    def test_a_file_that_is_not_a_wav_cuts_nothing_and_is_closed(self):
        self.play(0, 1, 2, 3)
        good, bad = self.clips.open_wave, []
        self.clips.open_wave = lambda file: bad.append(file) or int("not a wav")
        with self.assertRaises(ValueError):
            self.play(4)
        self.clips.open_wave = good
        self.assertTrue(bad[0].closed)
        self.assertEqual(self.playing(), ["0", "1", "2", "3"])

    def test_one_player_still_works_on_a_box_short_of_memory(self):
        clips = ClipVoices(self.voices[:1], lambda file: file)
        self.addCleanup(clips.stop)
        clips.play(self.paths[0])
        clips.play(self.paths[1])
        self.assertEqual(self.playing(), ["1"])


class PlayClipTest(BoxCase):
    def setUp(self):
        super().setUp()
        self.voice = Mock(playing=False)
        hardware = real_hw()
        self.clip_hw = SimpleNamespace(clip_voices=ClipVoices([self.voice], hardware._open_wave), log=self.engine.log,
                                       _no_clip=set())
        self.hw.play_clip = lambda path: hardware.play_clip(self.clip_hw, path)
        self.box.disk("not really a WAV", "take.wav")
        os.makedirs(os.path.join(self.box.root, "sounds"), exist_ok=True)   # the kit may already be in /sounds
        os.rename(os.path.join(self.box.root, "take.wav"), os.path.join(self.box.root, "sounds", "take.wav"))
        sound = dict(self.engine.project["sounds"]["kick"], wave="clip", clip="take.wav")
        self.engine.project["sounds"]["kick"] = sound
        self.addCleanup(self.clip_hw.clip_voices.stop)

    def hit(self, wave_file):
        with patch.dict(sys.modules, audiocore=SimpleNamespace(WaveFile=wave_file)):
            self.pad(0)

    def logs(self):
        return [m["log"] for m in self.box.link.messages("log") if m["log"].startswith("clip ")]

    def test_a_good_clip_plays(self):
        self.hit(Mock())
        self.assertEqual(self.voice.play.call_count, 1)
        self.assertEqual(self.logs(), [])

    def test_a_clip_the_mixer_refuses_is_logged_and_the_box_plays_on(self):
        for error in (ValueError, RuntimeError, MemoryError, OSError):
            with self.subTest(error=error.__name__):
                self.voice.play.side_effect = error("The sample's sample_rate does not match")
                before = len(self.logs())
                self.hit(Mock())                           # the engine's loop must not stop
                self.assertEqual(len(self.logs()), before + 1)
                played = len(self.hw.played)
                self.pad(1)
                self.assertEqual(len(self.hw.played), played + 1)

    def test_a_file_that_is_not_a_wav_is_logged(self):
        self.hit(Mock(side_effect=ValueError("Invalid format chunk size")))
        self.assertEqual(len(self.logs()), 1)

    def test_a_missing_file_is_logged_once(self):
        """An empty sampler slot in a beat is asked for on every bar."""
        self.engine.project["sounds"]["kick"]["clip"] = "gone.wav"
        for _ in range(3):
            self.hit(Mock())
        self.assertEqual(len(self.logs()), 1)


if __name__ == "__main__":
    unittest.main()
