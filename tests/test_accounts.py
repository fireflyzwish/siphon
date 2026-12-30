"""Список аккаунтов: разбор, добавление, обновление, удаление, комбобокс."""
import sys
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtWidgets import QApplication, QPushButton

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import app as appmod


def _pump():
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()


class TestAccountList(unittest.TestCase):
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
        self.w = self.win
        self._saved = dict(self.w.settings.data)
        self._restarts = 0
        self.w._do_restart = lambda: setattr(
            self, "_restarts", self._restarts + 1) or False

    def tearDown(self):
        self.w.settings.data.clear()
        self.w.settings.data.update(self._saved)
        self.w.settings.save()

    # ---------- разбор списка ----------

    def test_parse_empty(self):
        self.w.settings.data["accounts"] = ""
        self.assertEqual(self.w._accounts(), [])

    def test_parse_pairs(self):
        self.w.settings.data["accounts"] = "01|Оператор 01;02|Оператор 02"
        self.assertEqual(self.w._accounts(),
                         [("01", "Оператор 01"), ("02", "Оператор 02")])

    def test_parse_user_without_name(self):
        self.w.settings.data["accounts"] = "01"
        self.assertEqual(self.w._accounts(), [("01", "01")])

    def test_parse_garbage_is_skipped(self):
        self.w.settings.data["accounts"] = "01|x;;; ;|без логина"
        self.assertEqual(self.w._accounts(), [("01", "x")])

    # ---------- добавление ----------

    def test_remember_adds_current(self):
        self.w.settings.data["accounts"] = ""
        self.w.settings.data["user"] = "01"
        self.w.settings.data["display_name"] = "Оператор 01"
        self.w._remember_account()
        self.assertIn(("01", "Оператор 01"), self.w._accounts())
        self.assertEqual(self.w.settings.data["active_account"], "01")

    def test_remember_updates_existing_name(self):
        self.w.settings.data["accounts"] = "01|Старое имя"
        self.w.settings.data["user"] = "01"
        self.w.settings.data["display_name"] = "Новое имя"
        self.w._remember_account()
        self.assertEqual(self.w._accounts(), [("01", "Новое имя")])

    def test_remember_keeps_other_accounts(self):
        self.w.settings.data["accounts"] = "02|Оператор 02"
        self.w.settings.data["user"] = "01"
        self.w.settings.data["display_name"] = "Оператор 01"
        self.w._remember_account()
        self.assertEqual(sorted(u for u, _ in self.w._accounts()),
                         ["01", "02"])

    def test_remember_without_user_does_nothing(self):
        self.w.settings.data["accounts"] = "02|Оператор 02"
        self.w.settings.data["user"] = "  "
        self.w._remember_account()
        self.assertEqual([u for u, _ in self.w._accounts()], ["02"])

    def test_remember_falls_back_to_user_as_name(self):
        self.w.settings.data["accounts"] = ""
        self.w.settings.data["user"] = "07"
        self.w.settings.data["display_name"] = ""
        self.w._remember_account()
        self.assertEqual(self.w._accounts(), [("07", "07")])

    # ---------- удаление ----------

    def test_delete_removes_and_switches(self):
        self.w.settings.data["accounts"] = "01|А;02|Б"
        self.w.settings.data["active_account"] = "01"
        self.assertTrue(self.w._delete_account("01"))
        self.assertEqual([u for u, _ in self.w._accounts()], ["02"])
        self.assertEqual(self.w.settings.data["active_account"], "02")

    def test_delete_last_clears_active(self):
        self.w.settings.data["accounts"] = "01|А"
        self.w.settings.data["active_account"] = "01"
        self.w.settings.data["user"] = "01"
        self.w.settings.data["display_name"] = "А"
        self.assertTrue(self.w._delete_account("01"))
        self.assertEqual(self.w._accounts(), [])
        self.assertEqual(self.w.settings.data["active_account"], "")
        self.assertEqual(self.w.settings.data["user"], "")
        # после «перезапуска» аккаунт не должен воскреснуть из user
        self.w._accounts_seeded = False
        self.w._refresh_account_combo()
        self.assertEqual(self.w._accounts(), [])

    def test_delete_unknown_is_noop(self):
        self.w.settings.data["accounts"] = "01|А"
        self.w.settings.data["active_account"] = "01"
        self.assertFalse(self.w._delete_account("99"))
        self.assertEqual([u for u, _ in self.w._accounts()], ["01"])

    # ---------- комбобокс ----------

    def test_combo_reflects_list(self):
        self.w.settings.data["accounts"] = "01|Оператор 01;02|Оператор 02"
        self.w.settings.data["active_account"] = "01"
        self.w._refresh_account_combo()
        self.assertEqual(self.w.account_combo.currentData(), "01")
        self.assertGreaterEqual(self.w.account_combo.count(), 2)

    def test_combo_selects_active_account(self):
        self.w.settings.data["accounts"] = "01|А;02|Б"
        self.w.settings.data["active_account"] = "02"
        self.w._refresh_account_combo()
        self.assertEqual(self.w.account_combo.currentData(), "02")

    def test_combo_picks_first_when_active_missing(self):
        self.w.settings.data["accounts"] = "01|А;02|Б"
        self.w.settings.data["active_account"] = "99"
        self.w._refresh_account_combo()
        self.assertEqual(self.w.account_combo.currentData(), "01")
        self.assertEqual(self.w.settings.data["active_account"], "01")

    # ---------- кнопка удаления ----------

    def test_seed_from_current_user(self):
        self.w.settings.data["accounts"] = ""
        self.w.settings.data["user"] = "07"
        self.w.settings.data["display_name"] = "Сидьмой"
        self.w._accounts_seeded = False
        self.w._refresh_account_combo()
        self.assertEqual(self.w._accounts(), [("07", "Сидьмой")])
        self.assertEqual(self.w.account_combo.currentData(), "07")

    def test_seed_keeps_display_name_fallback(self):
        self.w.settings.data["accounts"] = ""
        self.w.settings.data["user"] = "08"
        self.w.settings.data["display_name"] = ""
        self.w._accounts_seeded = False
        self.w._refresh_account_combo()
        self.assertEqual(self.w._accounts(), [("08", "08")])

    def test_no_seed_without_user(self):
        self.w.settings.data["accounts"] = ""
        self.w.settings.data["user"] = ""
        self.w._refresh_account_combo()
        self.assertEqual(self.w._accounts(), [])

    def test_switch_account_does_not_keep_old_password(self):
        """Пароль старого аккаунта не должен оставаться у нового."""
        self.w.settings.data["accounts"] = "01|А;02|Б"
        self.w.settings.data["active_account"] = "01"
        self.w.settings.data["user"] = "01"
        self.w.settings.data["password"] = "secret01"
        orig_load = appmod.credentials.load_password
        orig_avail = appmod.credentials.available
        appmod.credentials.load_password = lambda _key: None
        appmod.credentials.available = lambda: False
        try:
            self.w._switch_account("02")
        finally:
            appmod.credentials.load_password = orig_load
            appmod.credentials.available = orig_avail
        self.assertEqual(self.w.settings.data["user"], "02")
        self.assertEqual(self.w.settings.data["password"], "")

    def test_delete_button_exists(self):
        self.assertTrue(hasattr(self.w, "del_account_btn"))
        self.assertIsInstance(self.w.del_account_btn, QPushButton)

    # ---------- сохранение аккаунта: пароли мультиаккаунта ----------

    def _run_connect(self, old_user, new_user, new_disp, accounts, *,
                     keyring=True):
        """Прогнать _on_connect_clicked с безобидными заглушками.

        `old_user` — какой аккаунт числится активным до открытия диалога
        (от него считается old_key), `new_user` — что введено в полях.
        Возвращает список ключей, удалённых из keyring.
        """
        w = self.w
        w.settings.data["accounts"] = accounts
        w.settings.data["active_account"] = old_user
        w.settings.data["user"] = old_user
        w.settings.data["domain"] = "h"
        w.settings.data["display_name"] = "Старое"
        w.entries["user"].setText(new_user)
        w.entries["display_name"].setText(new_disp)
        w.entries["domain"].setText("h")
        deleted: list[str] = []
        w.settings.keyring_ok = keyring
        w._reset_call_state = lambda: None
        w.client.stop = lambda: None
        w.baresip.stop = lambda: None
        w._rebuild_for_language = lambda: None
        with mock.patch.object(appmod.credentials, "delete_password",
                               side_effect=deleted.append), \
                mock.patch.object(appmod.credentials, "save_password",
                                  return_value=True), \
                mock.patch.object(appmod.credentials, "load_password",
                                  return_value=None):
            w._on_connect_clicked()
        return deleted

    def test_account_switch_keeps_old_keyring_password(self):
        """Возврат к старому аккаунту не должен терять его пароль."""
        w = self.w
        try:
            deleted = self._run_connect(
                "01", "02", "Б", accounts="01|А;02|Б")
        finally:
            w.settings.keyring_ok = False
        self.assertNotIn("01@h", deleted,
                         "пароль старого аккаунта стёрт при переключении")
        self.assertIn("02", [u for u, _ in w._accounts()])
        self.assertIn("01", [u for u, _ in w._accounts()],
                      "аккаунт должен остаться в списке")

    def test_connect_with_empty_domain_is_blocked(self):
        """Пустой домен/логин: не сохраняем и не перезапускаемся."""
        w = self.w
        w.settings.data["accounts"] = ""
        w.entries["user"].setText("01")
        w.entries["domain"].setText("")
        w.entries["display_name"].setText("А")
        w.settings.keyring_ok = False
        w._reset_call_state = lambda: None
        w.client.stop = lambda: None
        w.baresip.stop = lambda: None
        w._rebuild_for_language = lambda: None
        saved = []
        orig_save = w.settings.save
        w.settings.save = lambda: saved.append(True)
        try:
            w._on_connect_clicked()
        finally:
            w.settings.save = orig_save
        self.assertEqual(saved, [],
                         "save не должен вызываться при пустом домене")
        self.assertEqual(w.settings.data["accounts"], "",
                         "аккаунт не должен сохраняться без логина/домена")
        self.assertEqual(
            w.account_status.text(),
            appmod.i18n.tr("enter login and domain"))

    def test_genuinely_removed_account_password_is_deleted(self):
        """Если аккаунта в списке нет — стёртый пароль удаляем (чистка)."""
        w = self.w
        try:
            deleted = self._run_connect(
                "01", "02", "Б", accounts="02|Б")
        finally:
            w.settings.keyring_ok = False
        self.assertIn("01@h", deleted,
                      "осиротевший пароль аккаунта не удалён")


if __name__ == "__main__":
    unittest.main()
