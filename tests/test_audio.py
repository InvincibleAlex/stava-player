import unittest
from unittest.mock import Mock, patch

from audio.audio_engine import AudioEngine, BASS_ATTRIB_BUFFER


class AudioTests(unittest.TestCase):
    def setUp(self):
        with patch("audio.audio_engine.BassLoader.load_libraries", return_value=(Mock(), Mock(), Mock())), \
                patch.object(AudioEngine, "_find_vst_plugin"):
            self.engine = AudioEngine()
        e = self.engine
        e.stream = 12
        e.master_dsp_enabled = True
        e._attach_fx_with_fallback = Mock(return_value=45)
        self.write = e.bass_fx.BASS_FXSetParameters

    def test_equalizer_refresh_and_bypass(self):
        e = self.engine
        for _ in range(10):
            for band in range(20):
                e.set_parametric_eq(band, 100 + band, 2)
        self.assertEqual(self.write.call_count, 20)
        for band in range(20):
            e.set_parametric_eq(band, 100 + band, 0)
        self.assertFalse(e.fx_eq_handle)
        e.set_parametric_eq(0, 100, 2)
        self.assertEqual(self.write.call_count, 40)

    def test_failed_write_retries(self):
        self.write.side_effect = [False, True]
        for _ in range(3):
            self.engine.set_parametric_eq(2, 100, 3)
        self.assertEqual(self.write.call_count, 2)

    def test_effect_reset(self):
        e = self.engine
        for _ in range(5):
            e.set_reverb(20, 30, 40, 50)
            e.set_limiter(True)
        self.assertEqual(self.write.call_count, 2)
        e.fx_vst_handle = 89
        e.set_master_dsp(False)
        self.assertEqual(e.bass.BASS_ChannelRemoveFX.call_count, 2)
        e.bass_vst.BASS_VST_ChannelRemoveDSP.assert_called_once_with(12, 89)
        e.set_master_dsp(True)
        e.set_reverb(20, 30, 40, 50)
        self.assertEqual(self.write.call_count, 4)

    def test_buffer_keeps_shorter_setting(self):
        e = self.engine
        for seconds in (0.08, 0.5):
            def read(stream, attribute, value):
                value._obj.value = seconds
                return True
            e.bass.BASS_ChannelGetAttribute.side_effect = read
            e._limit_playback_buffer()
        e.bass.BASS_ChannelSetAttribute.assert_called_once_with(12, BASS_ATTRIB_BUFFER, 0.150)
