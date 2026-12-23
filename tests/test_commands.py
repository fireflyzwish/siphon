"""Все ctrl-команды приложения должны действительно существовать.

Раньше app.py отправлял mute/hold/resume/dtmf/sndcode/conf_reload/status,
которых нет в ctrl baresip 1.1.0 — baresip отвечал "command not found",
а в журнале копился мусор. Этот тест не даёт багу вернуться.

Проверено по исходникам baresip v1.1.0: hold/mute/resume/sndcode/transfer
регистрируются menu.so динамически только при активном вызове, а dtmf,
conf_reload и status не существуют вовсе.
"""
import ast
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

APP_PY = Path(conftest_path.ROOT) / "app.py"

# Статические команды, подтверждённые /help baresip 1.1.0
SUPPORTED = {
    "about", "accept", "acceptdir", "answermode", "auplay", "ausrc",
    "callstat", "contact_next", "contact_prev", "contacts", "dial",
    "dialcontact", "dialdir", "dnd", "hangup", "hangupall", "help",
    "insmod", "listcalls", "message", "options", "presence", "quit",
    "reginfo", "rmmod", "setadelay", "tlsissuer", "tlssubject",
    "uadel", "uadelall", "uafind", "uanew", "vidsrc",
    # регистрируются menu.so только при активном вызове
    "hold", "mute", "resume", "sndcode", "transfer",
}

# Заведомо несуществующие — не должны появиться в коде
KNOWN_MISSING = {"dtmf", "conf_reload", "status"}


def _sent_commands() -> set[str]:
    """Собирает команды из всех _send("...") в app.py."""
    tree = ast.parse(APP_PY.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "_send" and node.args:
                a = node.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    found.add(a.value)
    return found


class TestSentCommands(unittest.TestCase):
    def test_all_commands_supported(self):
        used = _sent_commands()
        self.assertTrue(used, "не удалось найти ни одной _send() — тест сломан")
        unknown = used - SUPPORTED
        self.assertEqual(
            unknown, set(),
            f"приложение отправляет несуществующие команды: {sorted(unknown)}")

    def test_no_known_missing_commands(self):
        used = _sent_commands()
        bad = used & KNOWN_MISSING
        self.assertEqual(bad, set(),
                         f"возвращены мёртвые команды: {sorted(bad)}")

    def test_essential_commands_present(self):
        used = _sent_commands()
        for needed in ("dial", "accept", "hangupall", "listcalls", "presence"):
            self.assertIn(needed, used, f"не отправляется {needed}")

    def test_in_call_commands_gated(self):
        """hold/mute/transfer/sndcode отправляются только при активном вызове."""
        src = APP_PY.read_text(encoding="utf-8")
        self.assertIn("UNSUPPORTED", src)
        self.assertIn('if self._phase != "active"', src)


class TestUnsupportedGuard(unittest.TestCase):
    def test_unsupported_set_matches_known_missing(self):
        """MainWindow.UNSUPPORTED должен совпадать со списком мёртвых."""
        src = APP_PY.read_text(encoding="utf-8")
        m = re.search(r"UNSUPPORTED\s*=\s*\{([^}]*)\}", src)
        self.assertIsNotNone(m, "в app.py нет объявленного UNSUPPORTED")
        listed = set(re.findall(r'"([a-z_]+)"', m.group(1)))
        self.assertEqual(listed, KNOWN_MISSING,
                         f"UNSUPPORTED рассинхронизирован: {listed}")


if __name__ == "__main__":
    unittest.main()
