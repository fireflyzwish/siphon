"""Трей: окно не должно исчезать бесследно, если иконки в панели нет."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod
import tray as traymod
from tray import Tray


def _pump():
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()


class _FakeTrayIcon:
    available = True

    @classmethod
    def isSystemTrayAvailable(cls):
        return cls.available


class TestAvailable(unittest.TestCase):
    def setUp(self):
        self._orig_icon_cls = traymod.QSystemTrayIcon

    def tearDown(self):
        traymod.QSystemTrayIcon = self._orig_icon_cls

    def _tray(self, visible=True, icon=True, sys_available=True):
        t = Tray.__new__(Tray)
        t._tray = object()
        t._visible = visible
        t.icon = icon
        _FakeTrayIcon.available = sys_available
        traymod.QSystemTrayIcon = _FakeTrayIcon
        return t

    def test_visible_icon_and_system_tray_means_available(self):
        self.assertTrue(self._tray(True, True, True).available())

    def test_hidden_tray_means_unavailable(self):
        self.assertFalse(self._tray(False, True, True).available())

    def test_missing_icon_means_unavailable(self):
        self.assertFalse(self._tray(True, None, True).available())

    def test_system_tray_unavailable_means_unavailable(self):
        """Прятать окно нельзя, если системный трей пропал."""
        self.assertFalse(self._tray(True, True, False).available())

    def test_real_tray_offscreen_reports_unavailable(self):
        t = Tray(lambda: None, lambda: None, lambda: None,
                 lambda: None, lambda: None, lambda: None)
        if not traymod.QSystemTrayIcon.isSystemTrayAvailable():
            self.assertFalse(t.available())


class TestAutostart(unittest.TestCase):
    def test_autostart_uses_current_project_path(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(traymod, "real_home", return_value=tmp):
            self.assertTrue(traymod.enable_autostart(True))
            path = traymod.autostart_path()
            text = path.read_text(encoding="utf-8")
            self.assertIn(str(Path(traymod.__file__).resolve().parent / "run.sh"),
                          text)
            self.assertIn("/minimized", text)
            self.assertTrue(traymod.is_autostart_enabled())
            traymod.enable_autostart(False)
            self.assertFalse(path.exists())

    def test_autostart_hidden_counts_as_disabled(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(traymod, "real_home", return_value=tmp):
            traymod.enable_autostart(True)
            path = traymod.autostart_path()
            path.write_text(path.read_text(encoding="utf-8")
                            + "Hidden=true\n", encoding="utf-8")
            self.assertFalse(traymod.is_autostart_enabled(),
                             "Hidden=true должен считаться выключенным")
            traymod.enable_autostart(False)

    def test_autostart_leaves_no_tmp(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(traymod, "real_home", return_value=tmp):
            traymod.enable_autostart(True)
            parent = traymod.autostart_path().parent
            leftovers = [p for p in parent.iterdir() if p.suffix == ".tmp"]
            self.assertEqual(leftovers, [])
            traymod.enable_autostart(False)


class TestTrayStatusPriority(unittest.TestCase):
    def test_call_status_wins_over_dnd(self):
        class FakeTray:
            def __init__(self):
                self.tip = ""

            def setIcon(self, _icon):
                pass

            def setToolTip(self, tip):
                self.tip = tip

        t = Tray.__new__(Tray)
        t._tray = FakeTray()
        t._actions = {}
        t.set_call_state(True, dnd=True)
        self.assertIn("разговор", t._tray.tip)
        t.set_call_state(False, outgoing=True, dnd=True)
        self.assertIn("исходящий", t._tray.tip)
        t.set_call_state(False, incoming=True, outgoing=True, dnd=True)
        self.assertIn("входящий", t._tray.tip)


class TestMinimizeSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = appmod.MainWindow()
        cls.win.show()
        _pump()

    @classmethod
    def tearDownClass(cls):
        cls.win._cleanup()
        cls.win.close()

    def test_unavailable_tray_does_not_hide(self):
        self.win.tray.available = lambda: False
        self.win._minimize_window()
        _pump()
        self.assertFalse(self.win.isHidden())

    def test_delete_event_quits_when_tray_unavailable(self):
        self.win.tray.available = lambda: False
        self.win.settings.data["close_action"] = "tray"
        try:
            self.assertFalse(self.win._on_delete_event(self.win, None))
        finally:
            self.win.settings.data["close_action"] = "ask"


if __name__ == "__main__":
    unittest.main()
