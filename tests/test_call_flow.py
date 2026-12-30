"""Сценарий звонка: события baresip, кнопки, DTMF, перевод, история."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod
from calllog import CallLog


def _pump():
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()


class _FakeRecorder:
    def __init__(self, recording="", out_dir=None):
        self.active = False
        self.out_dir = out_dir or Path(tempfile.mkdtemp())
        self.actions = []
        self._recording = recording

    def start(self, label="call"):
        self.active = True
        self.actions.append(("start", label))
        return self.out_dir / "rec.wav"

    def stop(self):
        self.active = False
        self.actions.append(("stop",))
        return Path(self._recording) if self._recording else None

    def cleanup(self):
        self.stop()


class TestCallFlow(unittest.TestCase):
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
        w._sent = []
        w._send = lambda *a, **k: w._sent.append(a) or True
        w._refresh_calls = lambda: None
        w._phase = "idle"
        w._calls = {}
        w._held = False
        w._muted = False
        w._incoming_peer = None
        w._pending_dtmf = ""
        w._auto_record = True
        w.number_entry.setText("")
        w.calllog = CallLog(path=Path(tempfile.mkdtemp()) / "calllog.csv")
        self.rec = _FakeRecorder(
            recording=str(Path(tempfile.mkdtemp()) / "rec.wav"))
        w.recorder = self.rec
        w._load_history()
        w._update_call_controls()
        w._show_call_state("")

    def tearDown(self):
        w = self.w
        w.settings.data.clear()
        w.settings.data.update(self._saved)
        w._phase = "idle"
        w._calls = {}
        w._update_call_controls()
        w._show_call_state("")
        w.number_entry.setText("")

    # ---------- набор номера ----------

    def test_dial_target_uses_outbound_port(self):
        self.assertEqual(self.w._dial_target_for("101"),
                         "sip:101@127.0.0.1:5060")
        self.assertEqual(self.w._dial_target_for("sip:101@host"),
                         "sip:101@host")
        self.assertEqual(self.w._dial_target_for("101@host"),
                         "sip:101@host")

    def test_presence_matches_sip_uri_contact(self):
        from unittest import mock
        w = self.w
        contact = {"name": "Alice", "number": "sip:101@127.0.0.1",
                   "presence": True}
        w._presence = {"sip:101@127.0.0.1:5060": "online"}
        with mock.patch.object(appmod, "load_contacts",
                               return_value=[contact]):
            w._refresh_contacts()
        self.assertEqual(w.cont_table.item(0, 2).text(), "В сети")
        w._presence = {}
        with mock.patch.object(appmod, "load_contacts", return_value=[]):
            w._refresh_contacts()

    def test_contacts_response_replaces_presence(self):
        """Новый ответ contacts — полный снимок, старые URI не залипают."""
        w = self.w
        w._presence = {"sip:999@h": "online"}
        data = "--- Contacts (1) ---\n> Online Anna <sip:101@h>\n"
        w._handle_response({"ok": True, "data": data})
        self.assertNotIn("sip:999@h", w._presence,
                         "устаревший URI presence не вычищен")
        self.assertIn("sip:101@h", w._presence)

    def test_dial_target_parses_dtmf_suffix(self):
        self.w.number_entry.setText("101, 12#34")
        self.assertEqual(self.w._dial_target(), "sip:101@127.0.0.1:5060")
        self.assertEqual(self.w._pending_dtmf, "12#34")

    def test_do_call_sends_dial(self):
        self.w.number_entry.setText("101")
        self.w._do_call()
        self.assertIn(("dial", "sip:101@127.0.0.1:5060"), self.w._sent)

    # ---------- ход вызова ----------

    def test_outgoing_then_established(self):
        w = self.w
        w.number_entry.setText("101,5#")
        w._do_call()
        w._sent.clear()
        w._handle_event({"type": "CALL_OUTGOING", "class": "call",
                         "id": "c1", "direction": "outgoing",
                         "peeruri": "sip:101@127.0.0.1:5060"})
        self.assertEqual(w._phase, "outgoing")
        self.assertIn("101", w.call_state.text())
        self.assertFalse(w.hold_btn.isEnabled())
        self.assertFalse(w.mute_btn.isEnabled())

        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@127.0.0.1:5060"})
        self.assertEqual(w._phase, "active")
        self.assertTrue(w.hold_btn.isEnabled())
        self.assertTrue(w.mute_btn.isEnabled())
        self.assertEqual(self.rec.actions, [("start", "101")])
        # отложенная DTMF-последовательность ушла после ответа
        self.assertIn(("sndcode", "5#"), w._sent)

    def test_keypad_sends_dtmf_only_in_active_call(self):
        w = self.w
        w._on_key_clicked("7")
        self.assertEqual(w.number_entry.text(), "7")
        self.assertEqual(w._sent, [])

        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        w._sent.clear()
        w.number_entry.setText("")
        w._on_key_clicked("7")
        self.assertEqual(w.number_entry.text(), "")
        self.assertIn(("sndcode", "7"), w._sent)

    def test_hold_and_mute_gated_by_active_call(self):
        w = self.w
        w._on_hold_clicked()
        w._on_mute_clicked()
        self.assertEqual(w._sent, [])

        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        w._on_hold_clicked()
        self.assertTrue(w._held)
        w._on_hold_clicked()
        self.assertFalse(w._held)
        w._on_mute_clicked()
        self.assertTrue(w._muted)
        w._on_mute_clicked()
        self.assertFalse(w._muted)
        self.assertEqual([c[0] for c in w._sent],
                         ["hold", "resume", "mute", "mute"])

    def test_send_failure_does_not_update_ui(self):
        """При сбое отправки hold/mute/transfer не меняют UI-состояние."""
        w = self.w
        # Реальный _send: клиент не подключён → CtrlError → False.
        del w._send
        w._phase = "active"
        w._held = False
        w._muted = False
        w._on_hold_clicked()
        self.assertFalse(w._held, "hold не должен инвертироваться при сбое")
        w._on_mute_clicked()
        self.assertFalse(w._muted, "mute не должен инвертироваться при сбое")
        w.transfer_entry.setText("sip:102@h")
        w._on_transfer_clicked()
        self.assertEqual(w.transfer_entry.text(), "sip:102@h",
                         "transfer не должен очищать поле при сбое")

    def test_call_event_survives_calllog_write_error(self):
        """Сбой записи истории (OSError) не ломает обработку звонка/UI."""
        w = self.w
        orig = w.calllog.on_event

        def boom(*_a, **_k):
            raise OSError("disk full")

        w.calllog.on_event = boom
        try:
            w._handle_event({"type": "CALL_INCOMING", "class": "call",
                             "id": "e1", "peeruri": "sip:101@h"})
            self.assertEqual(w._phase, "incoming")
        finally:
            w.calllog.on_event = orig
            w._incoming_peer = None
            w._set_call_phase("idle")

    def test_transfer_flow_and_events(self):
        w = self.w
        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        w._sent.clear()
        w.transfer_entry.setText("102")
        w._on_transfer_clicked()
        self.assertIn(("transfer", "sip:102@127.0.0.1:5060"), w._sent)
        self.assertIn("102", w.call_state.text())
        self.assertEqual(w.call_state.property("state"), "transfer")

        w._handle_event({"type": "TRANSFER_FAILED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h",
                         "param": "no route"})
        self.assertEqual(w.call_state.property("state"), "active")
        self.assertIn("101", w.call_state.text())

        w._handle_event({"type": "TRANSFER", "class": "call",
                         "id": "c2", "peeruri": "sip:101@h",
                         "param": "sip:103@h"})
        self.assertEqual(w.call_state.property("state"), "transfer")

    def test_closed_incoming_does_not_poison_remaining_outgoing(self):
        w = self.w
        w._incoming_peer = "sip:101@h"
        w._calls = {"c2": {"uri": "sip:102@h", "state": "OUTGOING",
                           "number": "102"}}
        w._handle_event({"type": "CALL_CLOSED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        self.assertIsNone(w._incoming_peer)
        self.assertEqual(w._phase, "outgoing")

    def test_restart_reset_stops_recording_and_hides_call_ui(self):
        w = self.w
        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        self.assertTrue(self.rec.active)
        w._reset_call_state()
        self.assertEqual(w._phase, "idle")
        self.assertFalse(self.rec.active)
        self.assertTrue(w.call_state.isHidden())
        self.assertFalse(w.hold_btn.isEnabled())

    def test_restart_reset_logs_call_with_recording(self):
        """Перезапуск не теряет звонок: строка в журнале с записью и длительностью."""
        w = self.w
        w._handle_event({"type": "CALL_OUTGOING", "class": "call",
                         "id": "c9",
                         "peeruri": "sip:101@127.0.0.1:5060"})
        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c9",
                         "peeruri": "sip:101@127.0.0.1:5060"})
        w._reset_call_state()
        rows = w.calllog.load()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["peer"], "101")
        self.assertEqual(rows[0]["direction"], "outgoing")
        self.assertTrue(rows[0]["recording"].endswith("rec.wav"),
                        "путь записи потерялся при перезапуске")
        self.assertGreaterEqual(int(rows[0]["duration"]), 0)

    def test_transfer_panel_closes_when_call_ends(self):
        w = self.w
        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        w._on_transfer_toggle()
        self.assertFalse(w.transfer_box.isHidden())
        w._set_call_phase("idle")
        self.assertTrue(w.transfer_box.isHidden())

    def test_transfer_not_sent_without_active_call(self):
        w = self.w
        w.transfer_entry.setText("102")
        w._on_transfer_clicked()
        self.assertEqual(w._sent, [])

    def test_fill_transfer_contacts_keeps_selection(self):
        """Обновление списка контактов не сбрасывает выбор в transfer-combo."""
        w = self.w
        items = [{"name": "Alice", "number": "101"},
                 {"name": "Bob", "number": "102"}]
        w._fill_transfer_contacts(items)
        idx = w.transfer_combo.findData("102")
        self.assertGreaterEqual(idx, 0)
        w.transfer_combo.blockSignals(True)
        w.transfer_combo.setCurrentIndex(idx)
        w.transfer_combo.blockSignals(False)
        w._fill_transfer_contacts(items)
        self.assertEqual(w.transfer_combo.currentData(), "102")

    def test_call_closed_stops_recording_and_logs_history(self):
        w = self.w
        w._handle_event({"type": "CALL_OUTGOING", "class": "call",
                         "id": "c1", "direction": "outgoing",
                         "peeruri": "sip:101@127.0.0.1:5060"})
        w._handle_event({"type": "CALL_ESTABLISHED", "class": "call",
                         "id": "c1", "direction": "outgoing",
                         "peeruri": "sip:101@127.0.0.1:5060"})
        w._handle_event({"type": "CALL_CLOSED", "class": "call",
                         "id": "c1", "direction": "outgoing",
                         "peeruri": "sip:101@127.0.0.1:5060",
                         "param": "Normal call clearing"})
        self.assertEqual(w._phase, "idle")
        self.assertTrue(w.call_state.isHidden())
        self.assertFalse(w.hold_btn.isEnabled())
        self.assertFalse(w.mute_btn.isEnabled())
        self.assertEqual(self.rec.actions[-1], ("stop",))
        rows = w.calllog.load()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["peer"], "101")
        self.assertEqual(rows[0]["direction"], "outgoing")
        self.assertEqual(rows[0]["status"], "outgoing")
        self.assertTrue(rows[0]["recording"].endswith("rec.wav"))
        # в таблице истории — полное время и полный статус, без сокращений
        ts_item = w.hist_table.item(0, 0)
        st_item = w.hist_table.item(0, 3)
        self.assertEqual(ts_item.text(), rows[0]["timestamp"])
        self.assertEqual(len(ts_item.text()), 19)
        self.assertEqual(st_item.text(), "исходящий")

    def test_incoming_call_shows_hidden_window(self):
        w = self.w
        w.hide()
        self.assertTrue(w.isHidden())
        w._handle_event({"type": "CALL_INCOMING", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        _pump()
        self.assertFalse(w.isHidden())

    def test_incoming_call_accept_from_contact(self):
        w = self.w
        w._handle_event({"type": "CALL_INCOMING", "class": "call",
                         "id": "c1", "peeruri": "sip:101@h"})
        self.assertEqual(w._phase, "incoming")
        self.assertEqual(w.call_state.property("state"), "incoming")
        self.assertTrue(w.answer_btn.isEnabled())
        w.cont_table.setRowCount(1)
        from PyQt6.QtWidgets import QTableWidgetItem
        w.cont_table.setItem(0, 0, QTableWidgetItem("Алиса"))
        w.cont_table.setItem(0, 1, QTableWidgetItem("101"))
        w._sent.clear()
        w._on_contact_activated(0)
        self.assertIn(("accept",), w._sent)

    def test_registration_events_update_status(self):
        w = self.w
        w._status_manual = False
        w._handle_event({"type": "REGISTER_OK", "class": "register",
                         "param": "200 OK"})
        self.assertEqual(w.status_combo.currentData(), "online")
        self.assertTrue(w.account_status.text().startswith("зарегистрирован"))

        w._handle_event({"type": "REGISTER_FAIL", "class": "register",
                         "param": "403 Forbidden"})
        self.assertEqual(w.status_combo.currentData(), "offline")
        self.assertIn("403 Forbidden", w.account_status.text())

        # ручной выбор статуса не перебивается автособытием REGISTER_OK
        w._choose_status("offline")
        w._handle_event({"type": "REGISTER_OK", "class": "register",
                         "param": "200 OK"})
        self.assertEqual(w.status_combo.currentData(), "offline")

    def test_dnd_is_synced_once_when_connected(self):
        import types
        w = self.w
        real_client, real_baresip = w.client, w.baresip
        w.client = types.SimpleNamespace(connected=True)
        w.baresip = types.SimpleNamespace(alive=False)
        w.settings.data["dnd"] = "true"
        w._dnd_synced = False
        w._sent.clear()
        try:
            w._tick()
            w._tick()
        finally:
            w.client = real_client
            w.baresip = real_baresip
            w.settings.data["dnd"] = "false"
            w._dnd_synced = False
        self.assertEqual([c for c in w._sent if c[0] == "dnd"],
                         [("dnd", "true")])

    # ---------- разбор listcalls ----------

    def test_parse_calls_and_apply(self):
        data = (
            "\nUser-Agent: 01@127.0.0.1\n"
            "--- Active calls (2) ---\n"
            "> [line 1, id 34546d7dcaab1bd0]  0:00:12   ESTABLISHED          "
            "sip:101@127.0.0.1:5060\n"
            "  [line 2, id abcd12]  0:00:03   OUTGOING  (on hold)  "
            "sip:102@127.0.0.1:5060\n"
            "\n")
        calls = appmod.MainWindow._parse_calls(data)
        self.assertEqual([(c[0], c[2]) for c in calls],
                         [("34546d7dcaab1bd0", "ESTABLISHED"),
                          ("abcd12", "OUTGOING")])
        w = self.w
        w._handle_response({"ok": True, "data": data})
        self.assertEqual(w._phase, "active")
        self.assertEqual(len(w._calls), 2)
        self.assertTrue(w.hold_btn.isEnabled())

        w._handle_response({"ok": True, "data": "\n--- No active calls ---\n"})
        self.assertEqual(w._calls, {})
        self.assertEqual(w._phase, "idle")
        self.assertFalse(w.hold_btn.isEnabled())

    # ---------- асинхронный перезапуск ----------

    def test_do_restart_is_non_blocking(self):
        """_do_restart не должен вешать GUI-поток."""
        w = self.w
        w._restarting = False
        w._restart_pending = False
        orig_reset = w._reset_call_state
        w._reset_call_state = lambda: None
        gate = threading.Event()
        entered = threading.Event()

        def worker():
            entered.set()
            gate.wait(timeout=2)

        orig_worker = w._restart_worker
        w._restart_worker = worker
        try:
            t0 = time.monotonic()
            w._do_restart()
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 0.5,
                            "_do_restart заблокировал GUI-поток")
            self.assertTrue(w._restarting)
            self.assertFalse(w.connect_btn.isEnabled())
            self.assertTrue(entered.wait(timeout=2),
                            "фоновый поток не запустился")
        finally:
            gate.set()
            w._restart_worker = orig_worker
            w._reset_call_state = orig_reset
            w._restarting = False
            w._restart_pending = False
            w.connect_btn.setEnabled(True)

    def test_do_restart_coalesces_when_busy(self):
        w = self.w
        w._restarting = True
        w._restart_pending = False
        try:
            w._do_restart()  # не должен плодить второй поток
            self.assertTrue(w._restart_pending)
        finally:
            w._restarting = False
            w._restart_pending = False

    def test_handle_restart_done_enables_connect(self):
        w = self.w
        w._restarting = True
        w._restart_pending = False
        w._closing = False
        w.connect_btn.setEnabled(False)
        w._check_baresip_alive = lambda: None
        w._handle_restart_done(True, "")
        self.assertFalse(w._restarting)
        self.assertTrue(w.connect_btn.isEnabled())

    def test_handle_restart_done_error_reports(self):
        w = self.w
        w._restarting = True
        w._restart_pending = False
        w._closing = False
        w._status_manual = False
        w.connect_btn.setEnabled(False)
        w._handle_restart_done(False, "boom")
        self.assertFalse(w._restarting)
        self.assertTrue(w.connect_btn.isEnabled())
        self.assertEqual(
            w.account_status.text(),
            appmod.i18n.tr("baresip not found or failed to start"))


if __name__ == "__main__":
    unittest.main()
