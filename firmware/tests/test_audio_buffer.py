"""Check the mixer settings passed to CircuitPython. Dropout tests run on the box."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CIRCUITPY" / "lib"))

import box  # noqa: E402


class MixerBufferTests(unittest.TestCase):
    def setUp(self):
        self.mixer = Mock()
        modules = {name: Mock() for name in (
            "audiobusio", "analogio", "digitalio", "keypad", "supervisor", "synthio"
        )}
        modules["audiomixer"] = SimpleNamespace(Mixer=self.mixer)
        pins = Mock(FN_KEYS={}, SHOULDER={}, ROLL_OFF_S=0.025, AUDIO_OUT="i2s")
        spec = importlib.util.find_spec("box.hw")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules), patch.object(box, "pins", pins, create=True):
            spec.loader.exec_module(module)
        self.module = module
        self.hardware = module.Hardware.__new__(module.Hardware)
        self.hardware.log = Mock()
        self.hardware.set_volume = Mock()

    def mixer_settings(self):
        return [(call.kwargs["voice_count"], call.kwargs["buffer_size"]) for call in self.mixer.call_args_list]

    def test_audio_startup_uses_the_board_tested_configuration(self):
        mixer = Mock(voice=[Mock() for _ in range(6)])
        self.mixer.return_value = mixer
        filters = Mock()
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=filters):
            self.hardware._setup_audio()
        loud = filters.Distortion.return_value            # the loud stage: the last one before the sound card
        self.hardware.out.play.assert_called_once_with(loud)
        self.assertEqual(loud.play.call_args_list[-1].args, (mixer,))    # one Mock stands for every Distortion
        self.assertEqual(filters.Distortion.call_args_list[-1].kwargs["buffer_size"], 4096)
        self.assertTrue(filters.Distortion.call_args_list[-1].kwargs["soft_clip"])
        self.mixer.assert_called_once_with(voice_count=6, sample_rate=22050, channel_count=1,
                                           bits_per_sample=16, samples_signed=True, buffer_size=4096)

    def test_without_audiofilters_the_mixer_plays_straight_out(self):
        mixer = Mock(voice=[Mock() for _ in range(6)])
        self.mixer.return_value = mixer
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=None):
            self.hardware._setup_audio()
        self.assertIsNone(self.hardware.loud)
        self.hardware.out.play.assert_called_once_with(mixer)

    def test_audio_startup_on_the_event_firmware_uses_23_ms_blocks(self):
        mixer = Mock(voice=[Mock() for _ in range(6)])
        self.mixer.return_value = mixer
        out = SimpleNamespace(dma_refill_recoveries=0, play=Mock())    # patch 0001's counter, before play()
        self.hardware._make_output = Mock(return_value=out)
        filters = Mock()
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=filters), \
                patch.object(self.module, "MODULE_FILE", "box/hw.py"):  # frozen into the firmware
            self.hardware._setup_audio()
        self.assertEqual(self.mixer_settings(), [(6, 2048)])
        self.assertEqual(self.hardware.mixer_bytes, 2048)
        out.play.assert_called_once_with(filters.Distortion.return_value)
        self.assertEqual(filters.Distortion.call_args_list[-1].kwargs["buffer_size"], 2048)

    def test_the_same_output_with_box_on_the_drive_keeps_46_ms_blocks(self):
        self.mixer.return_value = Mock(voice=[Mock() for _ in range(6)])
        out = SimpleNamespace(dma_refill_recoveries=0, play=Mock())
        self.hardware._make_output = Mock(return_value=out)
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()), \
                patch.object(self.module, "MODULE_FILE", "/lib/box/hw.py"):
            self.hardware._setup_audio()
        self.assertEqual(self.mixer_settings(), [(6, 4096)])

    def test_the_box_runs_silent_when_the_sound_card_cannot_start(self):
        self.mixer.return_value = Mock(voice=[Mock() for _ in range(6)])
        out = Mock()
        out.play.side_effect = RuntimeError("Unable to allocate buffers for signed conversion")
        self.hardware._make_output = Mock(return_value=out)
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()):
            self.hardware._setup_audio()                  # must not raise
        self.assertIsNone(self.hardware.out)
        self.assertIn("runs silent", self.hardware.log.call_args[0][0])

    def test_audio_startup_retries_the_mixer_if_the_loud_stage_cannot_start(self):
        mixer = Mock(voice=[Mock() for _ in range(6)])
        self.mixer.return_value = mixer
        out = Mock()
        out.play.side_effect = [MemoryError, None]
        self.hardware._make_output = Mock(return_value=out)
        filters = Mock()
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=filters):
            self.hardware._setup_audio()
        self.assertIs(self.hardware.out, out)
        self.assertIsNone(self.hardware.loud)
        self.assertEqual([c.args for c in out.play.call_args_list], [(filters.Distortion.return_value,), (mixer,)])

    def test_drops_the_optional_voice_before_reducing_the_buffer(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(4096), mixer)
        self.assertEqual(self.mixer_settings(), [(6, 4096), (2, 4096)])

    def test_retries_with_the_original_buffer_when_memory_is_tight(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(4096), mixer)
        self.assertEqual(self.mixer_settings(), [(6, 4096), (2, 4096), (2, 1024)])
        self.hardware.log.assert_called_once()

    def test_the_event_size_falls_back_the_same_way(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(2048), mixer)
        self.assertEqual(self.mixer_settings(), [(6, 2048), (2, 2048), (2, 1024)])
        self.assertEqual(self.hardware.mixer_bytes, 1024)


class LoudStageVolumeTests(unittest.TestCase):
    """With the loud stage, the volume is its boost and the mixer keeps its headroom. Without it, the mixer's voice
    levels carry the volume, as before."""

    def setUp(self):
        spec = importlib.util.find_spec("box.hw")
        module = importlib.util.module_from_spec(spec)
        modules = {name: Mock() for name in (
            "audiobusio", "audiomixer", "analogio", "digitalio", "keypad", "supervisor", "synthio"
        )}
        pins = Mock(FN_KEYS={}, SHOULDER={}, ROLL_OFF_S=0.025, AUDIO_OUT="i2s")
        with patch.dict(sys.modules, modules), patch.object(box, "pins", pins, create=True):
            spec.loader.exec_module(module)
        self.hardware = module.Hardware.__new__(module.Hardware)
        self.hardware.log = Mock()
        self.hardware.mixer = Mock(voice=[Mock() for _ in range(6)])

    def test_the_loud_stage_takes_the_volume(self):
        from box import loudness
        self.hardware.loud = Mock()
        self.hardware._send_level(0.5)
        self.assertAlmostEqual(self.hardware.loud.pre_gain, loudness.pre_gain_db(0.5))
        self.assertEqual([v.level for v in self.hardware.mixer.voice], [loudness.MIX_HEADROOM] * 6)

    def test_the_loud_stage_mutes_all_voices_at_zero(self):
        self.hardware.loud = Mock()
        self.hardware._send_level(0.5)
        self.hardware._send_level(0.0)
        self.assertEqual([v.level for v in self.hardware.mixer.voice], [0.0] * 6)

    def test_without_it_the_mixer_takes_the_volume(self):
        self.hardware.loud = None
        self.hardware._send_level(0.5)
        self.assertEqual([v.level for v in self.hardware.mixer.voice], [0.5] * 6)


if __name__ == "__main__":
    unittest.main()
