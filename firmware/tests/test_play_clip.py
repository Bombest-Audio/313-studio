"""A recording the mixer will not play (wrong sample rate, not a WAV, no memory) must not stop the box.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import importlib.util
import os
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402


def real_hw():
    """lib/box/hw.py itself, with the CircuitPython modules it imports faked."""
    names = ("audiobusio", "audiomixer", "analogio", "digitalio", "keypad", "supervisor", "synthio")
    pins = Mock(FN_KEYS={}, SHOULDER={}, ROLL_OFF_S=0.025, AUDIO_OUT="i2s")
    spec = importlib.util.find_spec("box.hw")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {name: Mock() for name in names}), patch.object(box, "pins", pins, create=True):
        spec.loader.exec_module(module)
    return module.Hardware


class PlayClipTest(BoxCase):
    def setUp(self):
        super().setUp()
        self.voice = Mock()
        self.clip_hw = SimpleNamespace(mixer=SimpleNamespace(voice=[None, self.voice]), log=self.engine.log,
                                       _clip_file=None)
        hardware = real_hw()
        self.clip_hw.stop_clips = lambda: hardware.stop_clips(self.clip_hw)
        play_clip = hardware.play_clip
        self.hw.play_clip = lambda path: play_clip(self.clip_hw, path)
        self.box.disk("not really a WAV", "take.wav")
        os.makedirs(os.path.join(self.box.root, "sounds"), exist_ok=True)   # the kit may already be in /sounds
        os.rename(os.path.join(self.box.root, "take.wav"), os.path.join(self.box.root, "sounds", "take.wav"))
        sound = dict(self.engine.project["sounds"]["kick"], wave="clip", clip="take.wav")
        self.engine.project["sounds"]["kick"] = sound
        self.addCleanup(self.clip_hw.stop_clips)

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

    def test_a_missing_file_is_logged(self):
        self.engine.project["sounds"]["kick"]["clip"] = "gone.wav"
        self.hit(Mock())
        self.assertEqual(len(self.logs()), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
