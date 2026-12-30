"""Аудиоустройства и параметры audio_* в конфиге baresip."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import audio_devices
import baresip_config as bc
from unittest import mock

SOURCES = """Source #62
\tState: SUSPENDED
\tName: alsa_output.usb.monitor
\tDescription: Monitor of USB Audio
\tMonitor of Sink: alsa_output.usb
\tVolume: front-left: 65536 / 100%

Source #63
\tState: SUSPENDED
\tName: alsa_input.usb.mic
\tDescription: USB Microphone
\tMonitor of Sink: n/a
\tVolume: mono: 65536 / 100%
"""

SINKS = """Sink #61
\tState: SUSPENDED
\tName: alsa_output.usb.speakers
\tDescription: USB Speakers
\tVolume: front-left: 65536 / 100%

Sink #62
\tState: SUSPENDED
\tName: alsa_output.hdmi
\tDescription: HDMI Output
\tVolume: front-left: 65536 / 100%
"""


class TestParsePactl(unittest.TestCase):
    def test_sources_skip_monitors(self):
        items = audio_devices.parse_pactl(SOURCES, "sources")
        self.assertEqual(items, [("pulse,alsa_input.usb.mic",
                                  "USB Microphone")])

    def test_sinks_have_labels(self):
        items = audio_devices.parse_pactl(SINKS, "sinks")
        self.assertEqual(items, [
            ("pulse,alsa_output.usb.speakers", "USB Speakers"),
            ("pulse,alsa_output.hdmi", "HDMI Output"),
        ])

    def test_empty_output(self):
        self.assertEqual(audio_devices.parse_pactl("", "sources"), [])


class TestListDevicesCache(unittest.TestCase):
    def setUp(self):
        self._orig = dict(audio_devices._cache)

    def tearDown(self):
        audio_devices._cache.clear()
        audio_devices._cache.update(self._orig)

    def test_pactl_failure_keeps_good_cache(self):
        audio_devices._cache.clear()
        audio_devices._cache.update({
            "sources": [("pulse,mic", "Mic")],
            "sinks": [("pulse,speakers", "Speakers")],
        })
        with mock.patch.object(audio_devices, "_pactl_list", return_value=""):
            got = audio_devices.list_devices(refresh=True)
        self.assertEqual(got["sources"], [("pulse,mic", "Mic")])
        self.assertEqual(got["sinks"], [("pulse,speakers", "Speakers")])

    def test_pactl_output_replaces_cache(self):
        audio_devices._cache.clear()
        audio_devices._cache.update({
            "sources": [("pulse,old", "Old")],
            "sinks": [("pulse,oldsink", "OldSink")],
        })

        def fake_pactl(kind):
            return SOURCES if kind == "sources" else SINKS

        with mock.patch.object(audio_devices, "_pactl_list", side_effect=fake_pactl):
            got = audio_devices.list_devices(refresh=True)
        self.assertEqual(got["sources"],
                         [("pulse,alsa_input.usb.mic", "USB Microphone")])
        self.assertEqual(len(got["sinks"]), 2)


class TestWriteConfigAudio(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_default_audio_alsa(self):
        text = bc.write_config(self.tmp).read_text(encoding="utf-8")
        self.assertIn("audio_source            alsa,default", text)
        self.assertIn("audio_player            alsa,default", text)
        self.assertIn("audio_alert             alsa,default", text)
        self.assertNotIn("pulse.so", text)

    def test_pulse_devices_enable_pulse_module(self):
        text = bc.write_config(
            self.tmp,
            audio_source="pulse,alsa_input.usb.mic",
            audio_player="pulse,alsa_output.usb.speakers",
            audio_alert="pulse,alsa_output.usb.speakers",
        ).read_text(encoding="utf-8")
        self.assertIn("audio_source            pulse,alsa_input.usb.mic", text)
        self.assertIn("audio_player            pulse,alsa_output.usb.speakers",
                      text)
        self.assertIn("audio_alert             pulse,alsa_output.usb.speakers",
                      text)
        self.assertIn("module                  pulse.so", text)

    def test_alert_defaults_to_player(self):
        text = bc.write_config(
            self.tmp,
            audio_player="pulse,alsa_output.hdmi",
        ).read_text(encoding="utf-8")
        self.assertIn("audio_alert             pulse,alsa_output.hdmi", text)

    def test_invalid_regint_does_not_crash(self):
        p = bc.write_accounts(self.tmp, [{
            "display_name": "A", "user": "100", "domain": "h",
            "password": "p", "regint": "abc",
        }])
        text = p.read_text(encoding="utf-8")
        self.assertIn("regint=120", text)

    def test_invalid_values_fall_back(self):
        text = bc.write_config(
            self.tmp,
            audio_source="bad",
            audio_player="evil,device\nmodule x",
        ).read_text(encoding="utf-8")
        self.assertIn("audio_source            alsa,default", text)
        self.assertIn("audio_player            alsa,default", text)
        self.assertNotIn("module x", text)


if __name__ == "__main__":
    unittest.main()
