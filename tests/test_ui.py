"""Интерфейс: компактность, подписи кнопок, состояние вызова, закрытие."""
import sys
import types
import unittest
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QToolButton

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod


def _pump():
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()


class TestMainWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = appmod.MainWindow()
        cls.win.show()
        _pump()

    @classmethod
    def tearDownClass(cls):
        cls.win._cleanup()
        cls.win.close()

    def test_window_is_compact(self):
        """Окно не должно раздуваться до 700+ px в ширину."""
        _pump()
        w = self.win.width()
        self.assertLessEqual(w, 420, f"окно слишком широкое: {w}")

    def test_history_columns_fill_wide_window(self):
        """На широком окне колонки истории растягиваются на всю ширину."""
        w = self.win
        old_size = w.size()
        try:
            w.resize(820, 720)
            w.tabs.setCurrentIndex(2)
            _pump()
            vp = w.hist_table.viewport().width()
            cols = [w.hist_table.columnWidth(i) for i in range(6)]
            self.assertLessEqual(abs(sum(cols) - vp), 2,
                                 f"колонки {cols} не заполняют {vp}")
            # панель набора на широком окне не растягивается на всю ширину
            w.tabs.setCurrentIndex(0)
            _pump()
            self.assertLessEqual(w.number_entry.width(), 460)
        finally:
            w.resize(old_size)
            _pump()

    def test_history_page_is_narrow(self):
        """Таблица истории больше не растягивает окно."""
        _pump()
        page = self.win.tabs.widget(2)
        self.assertLessEqual(page.sizeHint().width(), 420)

    def test_icon_buttons_have_no_labels(self):
        """У иконочных кнопок не должно быть подписей (не 'всплывают')."""
        for name in ("call_btn", "answer_btn", "hangup_btn", "transfer_btn"):
            btn = getattr(self.win, name)
            self.assertIsInstance(btn, QToolButton)
            self.assertEqual(btn.text(), "", f"{name} имеет подпись")
            self.assertIsNone(getattr(btn, "_label", None),
                              f"{name} имеет подпись")

    def test_unsupported_buttons_disabled(self):
        """hold/mute доступны только в активном вызове — погашены."""
        self.assertFalse(self.win.hold_btn.isEnabled())
        self.assertFalse(self.win.mute_btn.isEnabled())

    def test_transfer_panel_hidden_by_default(self):
        self.assertTrue(self.win.transfer_box.isHidden())
        self.win._on_transfer_toggle()
        self.assertFalse(self.win.transfer_box.isHidden())
        self.win._on_transfer_toggle()
        self.assertTrue(self.win.transfer_box.isHidden())

    def test_call_state_plaque(self):
        self.win._show_call_state("outgoing", "101")
        self.assertFalse(self.win.call_state.isHidden())
        self.assertIn("101", self.win.call_state.text())

        self.win._show_call_state("transfer", "102")
        self.assertIn("102", self.win.call_state.text())

        self.win._show_call_state("")
        self.assertTrue(self.win.call_state.isHidden())

    def test_programmatic_quit_bypasses_dialog(self):
        """'Выход' не должен снова показывать диалог закрытия."""
        self.win._closing = True
        try:
            self.assertFalse(self.win._on_delete_event(self.win, None))
        finally:
            self.win._closing = False

    def test_status_indicator_exists(self):
        """Индикатор статуса переехал из заголовка в нижнюю панель."""
        self.assertTrue(hasattr(self.win, "status_dot"))
        self.assertTrue(hasattr(self.win, "status_combo"))
        self.assertTrue(hasattr(self.win, "status_bar"))
        self.assertFalse(hasattr(self.win, "status_text"))
        self.assertFalse(hasattr(self.win, "status_btn"))

    def test_menu_has_no_duplicate_settings_or_log(self):
        """Настройки и журнал есть в шапке — в меню их не дублируем."""
        menu = self.win._build_main_menu()
        texts = [a.text() for a in menu.actions() if not a.isSeparator()]
        self.assertEqual(texts, ["О программе", "Выход"])

    def test_audio_combos_exist(self):
        self.assertTrue(hasattr(self.win, "audio_source_combo"))
        self.assertTrue(hasattr(self.win, "audio_player_combo"))
        # текущее сохранённое значение всегда присутствует в списке
        w = self.win
        saved = w.settings.data.get("audio_source", "alsa,default")
        idx = w.audio_source_combo.findData(saved)
        self.assertGreaterEqual(idx, 0)

    def test_language_rebuild_no_widget_leak(self):
        """Смена языка пересобирает UI без утечки виджетов и с контактами."""
        from unittest import mock
        from PyQt6.QtCore import QCoreApplication, QEvent
        import i18n
        w = self.win
        old_lang = i18n.get_language()

        def settle():
            for _ in range(3):
                QApplication.processEvents()
            QCoreApplication.sendPostedEvents(
                None, QEvent.Type.DeferredDelete.value)
            QApplication.processEvents()

        settle()
        base = len(QApplication.allWidgets())
        contacts = [{"name": "Alice", "number": "101", "presence": True}]
        try:
            with mock.patch.object(appmod, "load_contacts",
                                   return_value=contacts):
                i18n.set_language("en")
                w._rebuild_for_language()
                settle()
                self.assertEqual(w.tabs.tabText(0), "Calls")
                self.assertEqual(w.cont_table.rowCount(), 1)
                # допускаем +1 служебный виджет Qt, но не утечку всего UI
                self.assertLessEqual(len(QApplication.allWidgets()), base + 2)
        finally:
            i18n.set_language(old_lang)
            w._rebuild_for_language()
            settle()

    def test_audio_combo_preserves_unknown_device(self):
        w = self.win
        combo = w.audio_player_combo
        old = combo.currentData()
        w._fill_audio_combo(combo, [("pulse,sink1", "Колонки")],
                            "pulse,missing")
        self.assertEqual(combo.currentData(), "pulse,missing")
        self.assertIn("недоступно", combo.currentText())
        self.assertGreaterEqual(combo.findData("pulse,sink1"), 0)
        # вернуть исходное состояние для остальных тестов
        w._fill_audio_combo(combo, [], str(old))

    def test_choose_status_does_not_kill_connection(self):
        """'Отключён' не должен останавливать baresip/клиент."""
        calls = []
        orig_stop_b = self.win.baresip.stop
        orig_stop_c = self.win.client.stop
        self.win.baresip.stop = lambda: calls.append("baresip")
        self.win.client.stop = lambda: calls.append("client")
        try:
            self.win._choose_status("offline")
        finally:
            self.win.baresip.stop = orig_stop_b
            self.win.client.stop = orig_stop_c
        self.assertEqual(calls, [], "статус не должен останавливать сервисы")

    def test_cleanup_survives_recorder_error(self):
        """Сбой recorder.cleanup() не блокирует остановку клиента и baresip."""
        from unittest import mock
        w = self.win
        w._cleaned = False
        stopped = []
        with mock.patch.object(w.recorder, "cleanup",
                               side_effect=OSError("stat race")), \
                mock.patch.object(w.client, "stop",
                                  side_effect=lambda: stopped.append("client")), \
                mock.patch.object(w.baresip, "stop",
                                  side_effect=lambda: stopped.append("baresip")):
            w._cleanup()
        w._cleaned = False  # tearDownClass проедет настоящей очисткой
        self.assertIn("client", stopped,
                      "client.stop не вызван после сбоя recordera")
        self.assertIn("baresip", stopped,
                      "baresip.stop не вызван после сбоя recordera")


class TestStatusComboSync(unittest.TestCase):
    """Индикатор статуса в нижней панели и защита от рекурсии."""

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
        w._choices = []
        w._orig_choose = w._choose_status
        w._choose_status = lambda sid: w._choices.append(sid)
        w._sent = []
        w._send = lambda *a, **k: w._sent.append(a) or True
        w._status_manual = False
        w._status_syncing = False

    def tearDown(self):
        w = self.win
        w._choose_status = w._orig_choose
        w._status_syncing = False

    def _select(self, sid):
        combo = self.win.status_combo
        idx = combo.findData(sid)
        self.assertGreaterEqual(idx, 0)
        combo.setCurrentIndex(idx)
        _pump()

    def test_set_status_updates_combo(self):
        self._select("offline")
        self.win._set_status("В сети", online=True)
        self.assertEqual(self.win.status_combo.currentData(), "online")
        self.win._set_status("Отключён", online=False)
        self.assertEqual(self.win.status_combo.currentData(), "offline")

    def test_automatic_update_does_not_trigger_user_action(self):
        """Смена статуса из _tick не должна эмулировать выбор."""
        self._select("offline")
        self.win._choices.clear()
        self.win._sent.clear()
        self.win._set_status("В сети", online=True)
        self.assertEqual(self.win._choices, [],
                         "автообновление статуса вызывает _choose_status")
        self.assertEqual(self.win._sent, [],
                         "автообновление статуса отправляет команды")

    def test_user_choice_in_combo_is_honoured(self):
        """Выбор пользователя в комбобоксе обрабатывается."""
        self._select("offline")
        self.win._choices.clear()
        self._select("online")
        self.assertEqual(self.win._choices, ["online"])

    def test_repeated_same_status_is_noop(self):
        self._select("online")
        self.win._choices.clear()
        self.win._set_status("В сети", online=True)
        self.assertEqual(self.win._choices, [])

    def test_choose_status_still_reaches_presence(self):
        """Настоящий путь: combo -> _choose_status -> команда presence."""
        w = self.win
        w._choose_status = w._orig_choose
        w._sent.clear()
        w._status_manual = False
        real_client, real_baresip = w.client, w.baresip
        w.client = types.SimpleNamespace(connected=True)
        w.baresip = types.SimpleNamespace(alive=True)
        try:
            self._select("offline")
            self._select("online")
        finally:
            w.client = real_client
            w.baresip = real_baresip
        self.assertTrue(any(c[0] == "presence" for c in w._sent),
                        "выбор статуса не дошёл до команды presence")

    def test_no_dangling_status_text_reference(self):
        import inspect
        src = inspect.getsource(appmod.MainWindow._set_status)
        self.assertNotIn("status_text", src)


class TestLogWindow(unittest.TestCase):
    """Окно лога читает только хвост большого файла."""

    def test_log_window_reads_tail_of_large_file(self):
        import tempfile
        import widgets
        tmp = Path(tempfile.mkdtemp())
        log = tmp / "big.log"
        body = "FIRSTLINE\n" + ("x" * 99 + "\n") * 5000 + "LASTLINE\n"
        log.write_text(body, encoding="utf-8")
        win = widgets.LogWindow(log)
        try:
            text = win.log_view.toPlainText()
            self.assertNotIn("FIRSTLINE", text)
            self.assertIn("LASTLINE", text)
        finally:
            win.deleteLater()


class TestUxPolish(unittest.TestCase):
    """Мелочи UX: пустые состояния, доступность кнопок, подсветка вкладок."""

    @classmethod
    def setUpClass(cls):
        cls.win = appmod.MainWindow()
        cls.win.show()
        _pump()

    @classmethod
    def tearDownClass(cls):
        cls.win._cleanup()
        cls.win.close()

    def test_contacts_empty_state(self):
        from unittest import mock
        w = self.win
        with mock.patch.object(appmod, "load_contacts", return_value=[]):
            w._refresh_contacts()
        lbl = w.cont_table._empty_label
        self.assertFalse(lbl.isHidden(), "пустые контакты без заглушки")
        self.assertIn("контактов пока нет", lbl.text().lower())
        contacts = [{"name": "Alice", "number": "101", "presence": False}]
        with mock.patch.object(appmod, "load_contacts", return_value=contacts):
            w._refresh_contacts()
        self.assertTrue(lbl.isHidden(),
                        "заглушка должна скрыться при контактах")
        w.cont_search.setText("999")
        _pump()
        self.assertFalse(lbl.isHidden())
        self.assertIn("ничего не найдено", lbl.text().lower())
        w.cont_search.setText("")
        _pump()
        w.cont_search.setText("")
        with mock.patch.object(appmod, "load_contacts", return_value=[]):
            w._refresh_contacts()

    def test_contact_actions_disabled_without_selection(self):
        from unittest import mock
        w = self.win
        contacts = [{"name": "Alice", "number": "101", "presence": False}]
        w._selected_contact = None
        with mock.patch.object(appmod, "load_contacts", return_value=contacts):
            w._refresh_contacts()
        self.assertFalse(w.cont_edit.isEnabled())
        self.assertFalse(w.cont_del.isEnabled())
        w.cont_table.selectRow(0)
        _pump()
        self.assertTrue(w.cont_edit.isEnabled())
        self.assertTrue(w.cont_del.isEnabled())
        w.cont_table.clearSelection()
        _pump()
        self.assertFalse(w.cont_edit.isEnabled())

    def test_history_empty_state_and_actions(self):
        import tempfile
        from calllog import CallLog
        w = self.win
        empty_path = Path(tempfile.mkdtemp()) / "calllog.csv"
        orig = w.calllog
        w.calllog = CallLog(path=empty_path)
        try:
            w._load_history()
            lbl = w.hist_table._empty_label
            self.assertFalse(lbl.isHidden())
            self.assertIn("пуста", lbl.text().lower())
            self.assertFalse(w.redial_btn.isEnabled())
            self.assertFalse(w.open_rec_btn.isEnabled())
            w.calllog.on_event({"type": "CALL_OUTGOING", "id": "u1",
                                "class": "call",
                                "peeruri": "sip:101@h"})
            w.calllog.on_event({"type": "CALL_CLOSED", "id": "u1",
                                "class": "call",
                                "peeruri": "sip:101@h"})
            w._load_history()
            self.assertTrue(lbl.isHidden())
            w.hist_table.selectRow(0)
            _pump()
            self.assertTrue(w.redial_btn.isEnabled())
            self.assertTrue(w.open_rec_btn.isEnabled())
        finally:
            w.calllog = orig
            w._load_history()

    def test_settings_default_button_is_connect(self):
        self.assertTrue(self.win.connect_btn.isDefault())

    def test_tab_icon_recolors_on_switch(self):
        w = self.win
        calls = []
        orig = appmod.icons.icon

        def fake(name, color=None, *a, **k):
            calls.append((name, color))
            return orig(name, color, *a, **k)

        w.tabs.setCurrentIndex(0)
        _pump()
        appmod.icons.icon = fake
        try:
            calls.clear()
            w.tabs.setCurrentIndex(1)
            _pump()
        finally:
            appmod.icons.icon = orig
        self.assertIn(("contacts", w._c["text"]), calls)
        self.assertIn(("keypad", w._c["muted"]), calls)

    def test_dial_field_has_persistent_label(self):
        w = self.win
        self.assertEqual(w.dial_label.text(), appmod.tr("Number or address"))
        self.assertEqual(w.dial_label.objectName(), "sectionTitle")

    def test_account_dialog_dirty_and_close_confirm(self):
        w = self.win
        saved = dict(w.settings.data)
        try:
            for k, e in w.entries.items():
                e.setText(str(w.settings.data.get(k, "")))
            self.assertFalse(w._account_dialog_dirty())
            w.entries["display_name"].setText("Новое имя")
            self.assertTrue(w._account_dialog_dirty(),
                            "изменённое поле не считается несохранённым")
            calls = []
            orig_confirm = w._confirm
            w._confirm = lambda title, text: calls.append((title, text)) or False
            try:
                self.assertFalse(w._account_dialog_can_close())
                self.assertTrue(calls, "не спросило подтверждение")
                w._confirm = lambda title, text: True
                self.assertTrue(w._account_dialog_can_close())
            finally:
                w._confirm = orig_confirm
        finally:
            w.settings.data.clear()
            w.settings.data.update(saved)
            for k, e in w.entries.items():
                e.setText(str(w.settings.data.get(k, "")))

    def test_confirm_close_dialog_blocks_without_permission(self):
        from widgets import ConfirmCloseDialog
        state = {"allow": False}
        dlg = ConfirmCloseDialog(self.win,
                                 confirm_close=lambda: state["allow"])
        dlg.show()
        _pump()
        dlg.close()
        _pump()
        self.assertTrue(dlg.isVisible(), "закрылся без подтверждения")
        state["allow"] = True
        dlg.close()
        _pump()
        self.assertFalse(dlg.isVisible())
        dlg.deleteLater()

    def test_record_button_uses_amber_accent(self):
        w = self.win
        w._handle_rec_state(True, "rec")
        self.assertEqual(w.rec_btn.property("accent"), "amber")
        self.assertEqual(w.rec_btn._color, w._c["amber"])
        w._handle_rec_state(False, "")
        self.assertEqual(w.rec_btn.property("accent"), "none")
        self.assertEqual(w.rec_btn._color, w._c["amber"])

    def test_danger_button_separated_from_save(self):
        w = self.win
        lay = None

        def find(layout):
            nonlocal lay
            for i in range(layout.count()):
                it = layout.itemAt(i)
                if it.widget() is w.connect_btn:
                    lay = layout
                    return
                if it.layout() is not None:
                    find(it.layout())

        find(w._account_win.layout())
        self.assertIsNotNone(lay)
        i_save = lay.indexOf(w.connect_btn)
        i_status = lay.indexOf(w.account_status)
        i_del = lay.indexOf(w.del_account_btn)
        self.assertTrue(i_save < i_status < i_del,
                        "Удалить не должно стоять вплотную к Сохранить")


if __name__ == "__main__":
    unittest.main()
