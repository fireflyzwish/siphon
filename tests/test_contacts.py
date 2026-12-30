"""Контакты: ручной статус не должен трогать флаг BLF-подписки."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod
import baresip_config as bc
from contacts_store import load_contacts, parse_contacts_response, save_contacts


def _pump():
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()


class TestContactStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = appmod.MainWindow()
        cls.win.show()
        _pump()

    @classmethod
    def tearDownClass(cls):
        cls.win._cleanup()
        cls.win.close()

    def setUp(self):
        w = self.win
        self.w = w
        self._saved = dict(w.settings.data)
        w.settings.data.update({
            "domain": "127.0.0.1",
            "user": "01",
            "display_name": "Тест",
            "outbound": "sip:127.0.0.1:5060",
        })
        w._presence = {}
        w._sent = []
        w._send = lambda *a, **k: w._sent.append(a) or True
        self.configured = []
        w._configure_baresip = lambda: self.configured.append(True) or True

    def tearDown(self):
        w = self.w
        w.settings.data.clear()
        w.settings.data.update(self._saved)
        w._presence = {}

    def test_status_keeps_blf_flag(self):
        """Offline не снимает BLF, Online не навязывает подписку."""
        contacts = [
            {"name": "Alice", "number": "101", "presence": True},
            {"name": "Bob", "number": "102", "presence": False},
        ]
        with mock.patch.object(appmod, "load_contacts", return_value=contacts), \
                mock.patch.object(appmod, "save_contacts") as saved:
            self.w._set_contact_status("101", "offline")
            self.w._set_contact_status("102", "online")
        by_num = {c["number"]: c for c in saved.call_args[0][0]}
        self.assertIs(by_num["101"]["presence"], True,
                      "Offline сняла BLF-подписку")
        self.assertEqual(by_num["101"]["status"], "offline")
        self.assertIs(by_num["102"]["presence"], False,
                      "Online навязала BLF-подписку")
        self.assertEqual(by_num["102"]["status"], "online")
        self.assertEqual(self.configured, [True, True],
                         "конфигурация baresip не обновилась")

    def test_blf_param_still_written_after_status_change(self):
        """После смены статуса ;presence=p2p по-прежнему в конфиге."""
        tmp = Path(tempfile.mkdtemp())
        contacts = [{"name": "Alice", "number": "101",
                     "presence": True, "status": "offline"}]
        p = bc.write_contacts(tmp, contacts, domain="127.0.0.1")
        self.assertIn("<sip:101@127.0.0.1>;presence=p2p",
                      p.read_text(encoding="utf-8"))

    def test_manual_status_used_without_live_presence(self):
        """Ручной статус виден, пока живого presence нет."""
        contacts = [{"name": "Alice", "number": "101",
                     "presence": False, "status": "busy"}]
        with mock.patch.object(appmod, "load_contacts", return_value=contacts):
            self.w._refresh_contacts()
        self.assertEqual(self.w.cont_table.item(0, 2).text(),
                         appmod.status_label("busy"))

    def test_live_presence_wins_over_manual_status(self):
        """Живое presence важнее ручного фолбэка (гаджет BLF)."""
        contacts = [{"name": "Alice", "number": "101",
                     "presence": True, "status": "offline"}]
        self.w._presence = {"sip:101@127.0.0.1:5060": "online"}
        try:
            with mock.patch.object(appmod, "load_contacts", return_value=contacts):
                self.w._refresh_contacts()
            self.assertEqual(self.w.cont_table.item(0, 2).text(),
                             appmod.status_label("online"))
        finally:
            self.w._presence = {}
            with mock.patch.object(appmod, "load_contacts", return_value=contacts):
                self.w._refresh_contacts()


class TestParseContacts(unittest.TestCase):
    """Разбор `contacts`: статус только на своём месте."""

    def test_status_prefix_is_parsed(self):
        data = "> \x1b[32mOnline\x1b[;m Anna <sip:101@pbx>\n"
        self.assertEqual(parse_contacts_response(data),
                         {"sip:101@pbx": "online"})

    def test_status_word_inside_name_is_not_a_status(self):
        data = "> \x1b[32mAnna Offline\x1b[;m <sip:101@pbx>\n"
        self.assertEqual(parse_contacts_response(data), {})
        data = "> \x1b[32mAnna\x1b[;m Busy <sip:101@pbx>\n"
        self.assertEqual(parse_contacts_response(data), {})

    def test_status_before_name_with_busy_in_name(self):
        data = "> \x1b[32mOffline\x1b[;m Anna Busy <sip:101@pbx>\n"
        self.assertEqual(parse_contacts_response(data),
                         {"sip:101@pbx": "offline"})

    def test_line_without_status_is_ignored(self):
        data = "> \x1b[32mAnna\x1b[;m <sip:101@pbx>\n"
        self.assertEqual(parse_contacts_response(data), {})

    def test_multiple_lines_and_sip_scheme(self):
        data = (
            "--- Contacts (2) ---\n"
            "> \x1b[32mOnline\x1b[;m Anna \x1b[;m<sip:101@pbx>;aor=h\n"
            "> \x1b[33mBusy\x1b[;m Bob \x1b[;m<sips:102@pbx>\n"
        )
        self.assertEqual(
            parse_contacts_response(data),
            {"sip:101@pbx": "online", "sip:102@pbx": "busy"},
        )


class TestContactsStore(unittest.TestCase):
    """Сохранение контактов: не затирать битый файл, уникальный tmp."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "contacts.json"

    def test_save_and_load_roundtrip(self):
        items = [{"name": "Alice", "number": "101"}]
        save_contacts(items, path=self.path)
        self.assertEqual(load_contacts(self.path), items)

    def test_corrupt_file_is_preserved_before_overwrite(self):
        self.path.write_text("{broken json", encoding="utf-8")
        save_contacts([{"name": "New", "number": "102"}], path=self.path)
        corrupt = self.path.with_name(self.path.name + ".corrupt")
        self.assertTrue(corrupt.exists(), "битый файл затёрт без резерва")
        self.assertEqual(corrupt.read_text(encoding="utf-8"), "{broken json")
        self.assertEqual(load_contacts(self.path),
                         [{"name": "New", "number": "102"}])

    def test_save_leaves_no_tmp_files(self):
        save_contacts([{"number": "101"}], path=self.path)
        leftovers = [p for p in self.dir.iterdir() if p.suffix == ".tmp"]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
