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
        mixer = Mock(voice=[Mock(), Mock(), Mock()])
        self.mixer.return_value = mixer
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()):
            self.hardware._setup_audio()
        self.hardware.out.play.assert_called_once_with(mixer)
        self.mixer.assert_called_once_with(voice_count=3, sample_rate=22050, channel_count=1,
                                           bits_per_sample=16, samples_signed=True, buffer_size=4096)

    def test_audio_startup_on_the_event_firmware_uses_23_ms_blocks(self):
        mixer = Mock(voice=[Mock(), Mock(), Mock()])
        self.mixer.return_value = mixer
        out = SimpleNamespace(dma_refill_recoveries=0, play=Mock())    # patch 0001's counter, before play()
        self.hardware._make_output = Mock(return_value=out)
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()), \
                patch.object(self.module, "MODULE_FILE", "box/hw.py"):  # frozen into the firmware
            self.hardware._setup_audio()
        self.assertEqual(self.mixer_settings(), [(3, 2048)])
        self.assertEqual(self.hardware.mixer_bytes, 2048)
        out.play.assert_called_once_with(mixer)

    def test_the_same_output_with_box_on_the_drive_keeps_46_ms_blocks(self):
        self.mixer.return_value = Mock(voice=[Mock(), Mock(), Mock()])
        out = SimpleNamespace(dma_refill_recoveries=0, play=Mock())
        self.hardware._make_output = Mock(return_value=out)
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()), \
                patch.object(self.module, "MODULE_FILE", "/lib/box/hw.py"):
            self.hardware._setup_audio()
        self.assertEqual(self.mixer_settings(), [(3, 4096)])

    def test_the_box_runs_silent_when_the_sound_card_cannot_start(self):
        self.mixer.return_value = Mock(voice=[Mock(), Mock(), Mock()])
        out = Mock()
        out.play.side_effect = RuntimeError("Unable to allocate buffers for signed conversion")
        self.hardware._make_output = Mock(return_value=out)
        with patch.dict(sys.modules, audiodelays=Mock(), audiofilters=Mock()):
            self.hardware._setup_audio()                  # must not raise
        self.assertIsNone(self.hardware.out)
        self.hardware.log.assert_called_once()
        self.assertIn("runs silent", self.hardware.log.call_args[0][0])

    def test_drops_the_optional_voice_before_reducing_the_buffer(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(4096), mixer)
        self.assertEqual(self.mixer_settings(), [(3, 4096), (2, 4096)])

    def test_retries_with_the_original_buffer_when_memory_is_tight(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(4096), mixer)
        self.assertEqual(self.mixer_settings(), [(3, 4096), (2, 4096), (2, 1024)])
        self.hardware.log.assert_called_once()

    def test_the_event_size_falls_back_the_same_way(self):
        mixer = self.mixer.return_value
        self.mixer.side_effect = [MemoryError, MemoryError, mixer]
        self.assertIs(self.hardware._setup_mixer(2048), mixer)
        self.assertEqual(self.mixer_settings(), [(3, 2048), (2, 2048), (2, 1024)])
        self.assertEqual(self.hardware.mixer_bytes, 1024)


if __name__ == "__main__":
    unittest.main()
