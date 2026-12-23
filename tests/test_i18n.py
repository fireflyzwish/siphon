"""Локализация, тёмная тема и звук уведомления."""
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import baresip_config as bc
import i18n
import theme


class TestTranslations(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("ru")

    def test_all_languages_present(self):
        self.assertEqual(set(i18n.LANGUAGES), {"ru", "en", "it"})

    def test_ru_en_it(self):
        i18n.set_language("ru")
        self.assertEqual(i18n.tr("Settings"), "Настройки")
        self.assertEqual(i18n.tr("Incoming call: {peer}", peer="101"),
                         "Входящий вызов: 101")
        i18n.set_language("en")
        self.assertEqual(i18n.tr("Settings"), "Settings")
        self.assertEqual(i18n.tr("Incoming call: {peer}", peer="101"),
                         "Incoming call: 101")
        i18n.set_language("it")
        self.assertEqual(i18n.tr("Settings"), "Impostazioni")
        self.assertEqual(i18n.tr("Incoming call: {peer}", peer="101"),
                         "Chiamata in arrivo: 101")

    def test_detect_language(self):
        old = {k: i18n.os.environ.get(k) for k in
               ("LANG", "LC_ALL", "LC_MESSAGES")}
        try:
            for k in old:
                i18n.os.environ.pop(k, None)
            i18n.os.environ["LANG"] = "it_IT.UTF-8"
            self.assertEqual(i18n.detect_language(), "it")
            i18n.os.environ["LANG"] = "en_US.UTF-8"
            self.assertEqual(i18n.detect_language(), "en")
            i18n.os.environ["LANG"] = "ru_RU.UTF-8"
            self.assertEqual(i18n.detect_language(), "ru")
            i18n.os.environ["LANG"] = "C"
            self.assertEqual(i18n.detect_language(), "en")
        finally:
            for k, v in old.items():
                if v is None:
                    i18n.os.environ.pop(k, None)
                else:
                    i18n.os.environ[k] = v


class TestDarkTheme(unittest.TestCase):
    def test_theme_is_always_dark(self):
        app = QApplication.instance()
        theme.apply_theme(app, "light")
        self.assertEqual(theme.current(), theme.DARK)
        color = app.palette().color(QPalette.ColorRole.Window)
        self.assertLess(color.lightness(), 128)


class TestRingtone(unittest.TestCase):
    def test_bundled_ringtone_exists_and_is_wav(self):
        path = bc.SOUNDS_DIR / "ringtone.wav"
        self.assertTrue(path.exists(), "нет sounds/ringtone.wav")
        with wave.open(str(path), "rb") as w:
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertGreater(w.getnframes(), 1000)

    def test_config_uses_bundled_ringtone(self):
        tmp = Path(tempfile.mkdtemp())
        text = bc.write_config(tmp).read_text(encoding="utf-8")
        self.assertIn("ring_aufile             ringtone.wav", text)
        self.assertIn(str(tmp / "sounds"), text)
        self.assertTrue((tmp / "sounds" / "ringtone.wav").exists())
        self.assertTrue((tmp / "sounds" / "ringback.wav").exists())

    def test_ringback_also_available(self):
        self.assertTrue((bc.SOUNDS_DIR / "ringback.wav").exists())


if __name__ == "__main__":
    unittest.main()
