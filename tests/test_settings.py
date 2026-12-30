"""Настройки: сохранение, close_action, пароль не в открытом виде."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod


class SettingsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._orig_home = appmod.real_home
        self._orig_creds = appmod.credentials
        appmod.real_home = lambda: self.tmp
        # отключаем keyring, чтобы не трогать настоящую сессию
        class FakeCreds:
            @staticmethod
            def available():
                return False

            @staticmethod
            def load_password(_k):
                return None

            @staticmethod
            def save_password(_k, _v):
                return None
        appmod.credentials = FakeCreds()

    def tearDown(self):
        appmod.real_home = self._orig_home
        appmod.credentials = self._orig_creds

    def _settings(self):
        return appmod.Settings()

    def test_defaults(self):
        s = self._settings()
        self.assertEqual(s.data["close_action"], "ask")
        self.assertEqual(s.data["dnd"], "false")
        self.assertEqual(s.data["answermode"], "manual")
        self.assertEqual(s.data["audio_source"], "alsa,default")
        self.assertEqual(s.data["audio_player"], "alsa,default")
        self.assertEqual(s.data["language"], "ru")
        self.assertEqual(s.data["auto_record"], "true")
        self.assertEqual(s.data["blf"], "true")
        self.assertEqual(s.data["accounts"], "")
        self.assertEqual(s.data["active_account"], "")

    def test_newline_in_value_roundtrips(self):
        s = self._settings()
        s.data["user"] = "01"
        s.data["domain"] = "h"
        s.data["display_name"] = "Line1\nLine2"
        s.save()
        text = s.path.read_text(encoding="utf-8")
        self.assertIn("display_name=Line1\\nLine2", text)
        s2 = self._settings()
        self.assertEqual(s2.data["display_name"], "Line1\nLine2")

    def test_setting_escape_helpers(self):
        esc, unesc = appmod._escape_setting, appmod._unescape_setting
        for v in ["a\nb", "a\\b", "a\rb", "plain", "a\\nb", "x\n\\y"]:
            self.assertEqual(unesc(esc(v)), v)

    def test_old_single_backslash_untouched(self):
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text("display_name=C:\\path\\file\n", encoding="utf-8")
        s2 = self._settings()
        self.assertEqual(s2.data["display_name"], "C:\\path\\file")

    def test_accounts_and_active_persist(self):
        """Список аккаунтов и активный аккаунт переживают перезапуск."""
        s = self._settings()
        s.data["accounts"] = "01|A;02|B"
        s.data["active_account"] = "02"
        s.save()
        s2 = self._settings()
        self.assertEqual(s2.data["accounts"], "01|A;02|B")
        self.assertEqual(s2.data["active_account"], "02")

    def test_language_roundtrip(self):
        s = self._settings()
        s.data["language"] = "it"
        s.save()
        self.assertEqual(self._settings().data["language"], "it")

    def test_audio_roundtrip(self):
        s = self._settings()
        s.data["audio_source"] = "pulse,alsa_input.usb.mic"
        s.data["audio_player"] = "pulse,alsa_output.usb.speakers"
        s.data["audio_alert"] = "pulse,alsa_output.usb.speakers"
        s.save()
        s2 = self._settings()
        self.assertEqual(s2.data["audio_source"], "pulse,alsa_input.usb.mic")
        self.assertEqual(s2.data["audio_player"],
                         "pulse,alsa_output.usb.speakers")
        self.assertEqual(s2.data["audio_alert"],
                         "pulse,alsa_output.usb.speakers")

    def test_save_and_load_roundtrip(self):
        s = self._settings()
        s.data["user"] = "01"
        s.data["domain"] = "127.0.0.1"
        s.data["display_name"] = "Тест"
        s.save()

        s2 = self._settings()
        self.assertEqual(s2.data["user"], "01")
        self.assertEqual(s2.data["domain"], "127.0.0.1")
        self.assertEqual(s2.data["display_name"], "Тест")

    def test_file_permissions_0600(self):
        s = self._settings()
        s.data["user"] = "u"
        s.save()
        mode = stat.S_IMODE(s.path.stat().st_mode)
        self.assertEqual(mode, 0o600, f"права файла: {oct(mode)}")

    def test_close_action_persists(self):
        s = self._settings()
        s.data["close_action"] = "tray"
        s.save()
        self.assertEqual(self._settings().data["close_action"], "tray")

    def test_dnd_persists(self):
        s = self._settings()
        s.data["dnd"] = "true"
        s.save()
        self.assertEqual(self._settings().data["dnd"], "true")

    def test_unknown_keys_ignored_on_load(self):
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text("bogus_key=1\nuser=42\n", encoding="utf-8")
        s2 = self._settings()
        self.assertFalse(hasattr(s2, "bogus_key"))
        self.assertNotIn("bogus_key", s2.data)
        self.assertEqual(s2.data["user"], "42")

    def test_comments_skipped(self):
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text("# comment\nuser=7\n", encoding="utf-8")
        self.assertEqual(self._settings().data["user"], "7")

    def test_invalid_values_normalized_on_load(self):
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text(
            "regint=abc\ntransport=bogus\nanswermode=bogus\n"
            "audio_source=evil,mic\naudio_player=bad\n",
            encoding="utf-8")
        s2 = self._settings()
        self.assertEqual(s2.data["regint"], "120")
        self.assertEqual(s2.data["transport"], "udp")
        self.assertEqual(s2.data["answermode"], "manual")
        self.assertEqual(s2.data["audio_source"], "alsa,default")
        self.assertEqual(s2.data["audio_player"], "alsa,default")

    def test_no_account_does_not_write_keyring_junk(self):
        class Creds:
            store = {}

            @staticmethod
            def available():
                return True

            @staticmethod
            def load_password(k):
                return Creds.store.get(k)

            @staticmethod
            def save_password(k, v):
                Creds.store[k] = v
                return True

        appmod.credentials = Creds()
        s = self._settings()
        s.data["user"] = ""
        s.data["domain"] = ""
        s.data["password"] = "secret"
        s.save()
        self.assertEqual(Creds.store, {})

    def test_single_instance_lock(self):
        import os as _os
        fd = appmod.acquire_single_instance()
        self.assertIsNotNone(fd)
        try:
            if fd >= 0:
                self.assertIsNone(appmod.acquire_single_instance())
        finally:
            if fd >= 0:
                _os.close(fd)
        fd2 = appmod.acquire_single_instance()
        self.assertIsNotNone(fd2)
        if fd2 >= 0:
            _os.close(fd2)

    def test_password_with_spaces_preserved(self):
        s = self._settings()
        s.data.update({"user": "01", "domain": "h",
                       "password": "  secret pass  "})
        s.save()
        self.assertEqual(self._settings().data["password"],
                         "  secret pass  ")

    def test_password_not_written_to_file(self):
        """С keyring пароль не должен попадать в файл."""
        class Creds:
            store = {}

            @staticmethod
            def available():
                return True

            @staticmethod
            def load_password(k):
                return Creds.store.get(k)

            @staticmethod
            def save_password(k, v):
                Creds.store[k] = v
                return True

        appmod.credentials = Creds()
        s = self._settings()
        s.data["user"] = "01"
        s.data["domain"] = "h"
        s.data["password"] = "secret123"
        s.save()
        text = s.path.read_text(encoding="utf-8")
        self.assertNotIn("secret123", text,
                         "пароль утёк в открытый файл")
        self.assertEqual(Creds.store.get("01@h"), "secret123")

    def test_keyring_save_failure_keeps_password_in_file(self):
        """Если keyring сломался при сохранении, пароль не теряется."""
        class Creds:
            @staticmethod
            def available():
                return True

            @staticmethod
            def load_password(_k):
                return None

            @staticmethod
            def save_password(_k, _v):
                return False

        appmod.credentials = Creds()
        s = self._settings()
        s.data["user"] = "01"
        s.data["domain"] = "h"
        s.data["password"] = "secret123"
        s.save()
        text = s.path.read_text(encoding="utf-8")
        self.assertIn("password=secret123", text)

    def test_keyring_migration_removes_plaintext_from_file(self):
        class Creds:
            store = {}

            @staticmethod
            def available():
                return True

            @staticmethod
            def load_password(k):
                return Creds.store.get(k)

            @staticmethod
            def save_password(k, v):
                Creds.store[k] = v
                return True

        appmod.credentials = Creds()
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text(
            "user=01\ndomain=h\npassword=old\n"
            "accounts=01|A;02|B\nactive_account=01\n"
            'account_passwords={"02@h":"p2"}\n',
            encoding="utf-8")
        s2 = self._settings()
        self.assertEqual(Creds.store.get("01@h"), "old")
        self.assertEqual(Creds.store.get("02@h"), "p2")
        text = s2.path.read_text(encoding="utf-8")
        self.assertNotIn("old", text)
        self.assertNotIn("p2", text)
        self.assertIn("password=\n", text)

    def test_keyring_save_does_not_overwrite_new_password_with_old_fallback(self):
        class Creds:
            store = {}

            @staticmethod
            def available():
                return True

            @staticmethod
            def load_password(k):
                return Creds.store.get(k)

            @staticmethod
            def save_password(k, v):
                Creds.store[k] = v
                return True

        appmod.credentials = Creds()
        s = self._settings()
        s.data.update({
            "user": "01", "domain": "h", "password": "newpass",
            "account_passwords": '{"01@h":"oldpass"}',
        })
        s.save()
        self.assertEqual(Creds.store.get("01@h"), "newpass")

    def test_fallback_keeps_password_file_when_keyring_unavailable(self):
        """Без keyring пароль хранится в файле 0600 (совместимость)."""
        s = self._settings()
        s.data["user"] = "01"
        s.data["domain"] = "h"
        s.data["password"] = "secret123"
        s.save()
        self.assertIn("password=secret123",
                      s.path.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(s.path.stat().st_mode), 0o600)

    def test_legacy_single_password_available_for_switching(self):
        """Старый файл с одним password тоже попадает в карту аккаунтов."""
        s = self._settings()
        s.path.parent.mkdir(parents=True, exist_ok=True)
        s.path.write_text(
            "user=01\ndomain=h\npassword=oldpass\n"
            "accounts=01|A;02|B\nactive_account=01\n",
            encoding="utf-8")
        s2 = self._settings()
        self.assertEqual(s2.data["password"], "oldpass")
        self.assertEqual(s2.load_password_for("01@h"), "oldpass")

    def test_fallback_keeps_passwords_of_multiple_accounts(self):
        """Без keyring пароли разных аккаунтов не затирают друг друга."""
        s = self._settings()
        s.data.update({"user": "01", "domain": "h", "password": "pwd01",
                       "accounts": "01|A;02|B", "active_account": "01"})
        s.save()
        s.data.update({"user": "02", "password": "pwd02",
                       "active_account": "02"})
        s.save()
        self.assertEqual(s.load_password_for("01@h"), "pwd01")
        self.assertEqual(s.load_password_for("02@h"), "pwd02")
        s2 = self._settings()
        s2.data["user"] = "01"
        self.assertEqual(s2.load_password_for("01@h"), "pwd01")


class TestCredentialsLocked(unittest.TestCase):
    """Заблокированная коллекция не должна вызывать запрос пароля."""

    def setUp(self):
        import credentials
        self.creds = credentials
        credentials.reset_cache()
        self._orig_unlocked = credentials._secret_service_unlocked

    def tearDown(self):
        self.creds._secret_service_unlocked = self._orig_unlocked
        self.creds.reset_cache()

    def test_locked_collection_gives_no_backend(self):
        self.creds._secret_service_unlocked = lambda: False
        self.assertFalse(self.creds.available())
        self.assertIsNone(self.creds.load_password("01@h"))
        self.assertFalse(self.creds.save_password("01@h", "x"))
        # delete_password не должен падать
        self.creds.delete_password("01@h")

    def test_unlocked_flag_false_on_exception(self):
        """Если Secret Service недоступен — False, без исключения."""
        self.creds._secret_service_unlocked = self._orig_unlocked
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "secretstorage":
                raise ImportError("no secretstorage")
            return real_import(name, *args, **kwargs)

        builtins.__import__ = fake_import
        try:
            self.assertFalse(self.creds._secret_service_unlocked())
        finally:
            builtins.__import__ = real_import

    def test_failed_backend_is_retried(self):
        """Неудача backend'а не кэшируется навсегда."""
        calls = []
        self.creds._secret_service_unlocked = lambda: (calls.append(1), False)[1]
        self.creds.reset_cache()
        self.assertFalse(self.creds.available())
        self.assertFalse(self.creds.available())
        self.assertGreaterEqual(len(calls), 2,
                                "неудачу backend'а не должны кэшировать навсегда")

    def test_save_empty_returns_false_on_delete_failure(self):
        class FakeKr:
            def delete_password(self, _service, _account):
                raise RuntimeError("dbus boom")
        self.creds._backend = FakeKr()
        self.creds._secret_service_unlocked = lambda: True
        self.assertFalse(self.creds.save_password("01@h", ""))

    def test_save_empty_true_when_entry_missing(self):
        import keyring.errors as kerr

        class FakeKr:
            def delete_password(self, _service, _account):
                raise kerr.PasswordDeleteError("no entry")
        self.creds._backend = FakeKr()
        self.creds._secret_service_unlocked = lambda: True
        self.assertTrue(self.creds.save_password("01@h", ""))


if __name__ == "__main__":
    unittest.main()
