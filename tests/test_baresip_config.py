"""Генерация config/accounts для baresip."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import baresip_config as bc


class TestWriteConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_config_created(self):
        p = bc.write_config(self.tmp)
        self.assertTrue(p.exists())
        text = p.read_text(encoding="utf-8")
        self.assertIn("ctrl_tcp_listen", text)
        self.assertIn("127.0.0.1:4444", text)

    def test_ctrl_port_custom(self):
        p = bc.write_config(self.tmp, ctrl_port=5555)
        self.assertIn("5555", p.read_text(encoding="utf-8"))

    def test_no_sip_listen_conflict_with_asterisk(self):
        """Asterisk занимает 5060 — baresip должен слушать другой порт."""
        text = (self.tmp / "config").read_text(encoding="utf-8") \
            if (self.tmp / "config").exists() else \
            bc.write_config(self.tmp).read_text(encoding="utf-8")
        self.assertNotIn("sip_listen              0.0.0.0:5060", text)


class TestWriteAccounts(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_account_line_format(self):
        p = bc.write_accounts(self.tmp, [{
            "display_name": "Тест",
            "user": "01",
            "domain": "127.0.0.1",
            "password": "01",
            "outbound": "sip:127.0.0.1:5060",
            "transport": "udp",
            "answermode": "manual",
        }])
        text = p.read_text(encoding="utf-8")
        lines = [l for l in text.splitlines() if not l.startswith("#") and l.strip()]
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertIn("01@127.0.0.1", line)
        self.assertIn("Тест", line)
        self.assertIn("auth_pass=01", line)

    def test_multiple_accounts(self):
        accts = [
            {"display_name": "A", "user": "100", "domain": "h", "password": "p"},
            {"display_name": "B", "user": "101", "domain": "h", "password": "p"},
        ]
        p = bc.write_accounts(self.tmp, accts)
        text = p.read_text(encoding="utf-8")
        lines = [l for l in text.splitlines() if not l.startswith("#") and l.strip()]
        self.assertEqual(len(lines), 2)

    def test_empty_accounts(self):
        p = bc.write_accounts(self.tmp, [])
        text = p.read_text(encoding="utf-8")
        lines = [l for l in text.splitlines() if not l.startswith("#") and l.strip()]
        self.assertEqual(lines, [])


class TestWriteContacts(unittest.TestCase):
    def test_full_sip_uri_contact_is_not_doubled(self):
        tmp = Path(tempfile.mkdtemp())
        p = bc.write_contacts(tmp, [{
            "name": "Alice", "number": "sip:101@127.0.0.1",
            "presence": True,
        }], domain="127.0.0.1")
        text = p.read_text(encoding="utf-8")
        self.assertIn("<sip:101@127.0.0.1>;presence=p2p", text)
        self.assertNotIn("sip:sip:", text)

    def test_malformed_number_sanitized(self):
        tmp = Path(tempfile.mkdtemp())
        p = bc.write_contacts(tmp, [{
            "name": "Bad", "number": "10>1 \n202", "presence": True,
        }], domain="h")
        lines = [l for l in p.read_text(encoding="utf-8").splitlines()
                 if l.startswith('"')]
        self.assertEqual(len(lines), 1)
        self.assertIn("<sip:101202@h>", lines[0])
        self.assertNotIn(">1", lines[0])


class TestEscape(unittest.TestCase):
    def test_semicolon_escaped(self):
        # Точка с запятой в формате baresip разделяет параметры,
        # поэтому в значении она должна экранироваться.
        self.assertEqual(bc._escape("a;b"), "a\\;b")

    def test_newline_collapsed(self):
        """Перевод строки рвёт запись accounts — схлопываем в пробел."""
        self.assertNotIn("\n", bc._escape("a\nb"))
        self.assertEqual(bc._escape("a\nb"), "a b")

    def test_display_name_with_semicolon_keeps_one_record(self):
        """Имя с ';' не должно ломать разбор строки аккаунта."""
        import tempfile
        from pathlib import Path
        tmp = Path(tempfile.mkdtemp())
        p = bc.write_accounts(tmp, [{
            "display_name": "Тест;иванов", "user": "01",
            "domain": "h", "password": "p",
        }])
        lines = [l for l in p.read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
        self.assertEqual(len(lines), 1)
        # экранированная ';' — единственная, она не рвёт параметры
        self.assertIn("\\;", lines[0])

    def test_plain_unchanged(self):
        self.assertEqual(bc._escape("abc"), "abc")


class TestConfigHardening(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_bad_ports_fall_back(self):
        p = bc.write_config(self.tmp, ctrl_port="x\nmodule evil", sip_port=-5)
        text = p.read_text(encoding="utf-8")
        self.assertIn("127.0.0.1:4444", text)
        self.assertIn("0.0.0.0:5070", text)
        self.assertNotIn("module evil", text)

    def test_atomic_write_leaves_no_tmp(self):
        bc.write_config(self.tmp)
        leftovers = [p for p in self.tmp.iterdir() if p.suffix == ".tmp"]
        self.assertEqual(leftovers, [])

    def test_accounts_file_0600(self):
        import stat
        p = bc.write_accounts(self.tmp, [{
            "display_name": "A", "user": "01", "domain": "h", "password": "p",
        }])
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)

    def test_contacts_file_0600(self):
        import stat
        p = bc.write_contacts(self.tmp, [{
            "name": "A", "number": "101", "presence": True,
        }], domain="h")
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
