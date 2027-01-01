#!/usr/bin/env python3
"""Siphon — PyQt6-фронтенд к baresip для локального Asterisk.

Запуск:  .venv/bin/python app.py  (или ./run.sh)
"""
from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))

from baresip_config import (  # noqa: E402
    clean_runtime_state,
    write_accounts,
    write_config,
    write_contacts,
)
from calllog import CallLog  # noqa: E402
import audio_devices  # noqa: E402
from contacts_store import (  # noqa: E402
    load_contacts,
    parse_contacts_response,
    save_contacts,
)
import credentials  # noqa: E402
from ctrl_client import CtrlClient, CtrlError  # noqa: E402
import i18n  # noqa: E402
from i18n import tr  # noqa: E402
import icons  # noqa: E402
import theme  # noqa: E402
from recorder import Recorder, real_home  # noqa: E402
from tray import Tray, enable_autostart, is_autostart_enabled  # noqa: E402
from widgets import (  # noqa: E402
    ConfirmCloseDialog,
    ContactDialog,
    IconButton,
    LogWindow,
    StatusDot,
    repolish,
)

APP_NAME = "Siphon"
_STATUS_KEYS = {
    "online": "Online", "offline": "Offline",
    "busy": "Busy", "unknown": "Unknown",
}


def status_label(status: str) -> str:
    return tr(_STATUS_KEYS.get(status, status))


APP_DIR = Path(__file__).resolve().parent
ICON_PATH = APP_DIR / "siphon.svg"
RUN_DIR = real_home() / ".cache" / "siphone" / "run"
CTRL_PORT = 4444


# --------------------------------------------------------------------------
# Хранилище настроек (простой ключ=значение)
# --------------------------------------------------------------------------
def _escape_setting(value: str) -> str:
    """Экранирует обратный слэш и переводы строк для файла key=value."""
    return (str(value).replace("\\", "\\\\")
            .replace("\n", "\\n").replace("\r", "\\r"))


def _unescape_setting(value: str) -> str:
    """Обратная операция; терпима к старым файлам с одиночным '\\'."""
    def repl(m):
        ch = m.group(1)
        return {"n": "\n", "r": "\r", "\\": "\\"}.get(ch, m.group(0))
    return re.sub(r"\\(.)", repl, value)


class Settings:
    """Аккаунт и прочие настройки в ~/.config/siphone/siphone.json_lite."""

    def __init__(self) -> None:
        self.path = real_home() / ".config" / "siphone" / "siphone.json_lite"
        self.data: dict[str, str] = {
            "domain": "",
            "user": "",
            "password": "",
            "display_name": "",
            "accounts": "",
            "active_account": "",
            "account_passwords": "",
            "regint": "120",
            "outbound": "",
            "transport": "udp",
            "answermode": "manual",
            "audio_source": "alsa,default",
            "audio_player": "alsa,default",
            "audio_alert": "alsa,default",
            "language": "",
            "auto_record": "true",
            "blf": "true",
            "close_action": "ask",  # ask / tray / quit
            "dnd": "false",
        }
        self.keyring_ok = credentials.available()
        self.load()

    def _account_key(self) -> str:
        return f"{self.data['user']}@{self.data['domain']}"

    def _account_passwords(self) -> dict[str, str]:
        """Резервная карта паролей для режима без keyring."""
        raw = self.data.get("account_passwords", "")
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(k): str(v) for k, v in data.items() if v}

    def _save_account_passwords(self, mapping: dict[str, str]) -> str:
        if not mapping:
            return ""
        return json.dumps(mapping, ensure_ascii=False, separators=(",", ":"))

    def load_password_for(self, account: str) -> str | None:
        """Пароль указанного аккаунта: keyring или резервная карта файла."""
        if self.keyring_ok:
            pwd = credentials.load_password(account)
            if pwd:
                return pwd
            return self._account_passwords().get(account)
        return self._account_passwords().get(account)

    def remember_password_only(self, account: str, password: str) -> None:
        """Сохраняет пароль аккаунта, не меняя текущий активный аккаунт."""
        if not password:
            return
        if self.keyring_ok:
            credentials.save_password(account, password)
        else:
            mapping = self._account_passwords()
            mapping[account] = password
            self.data["account_passwords"] = self._save_account_passwords(
                mapping)

    def load(self) -> None:
        if self.path.exists():
            try:
                text = self.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                text = ""
            for line in text.splitlines():
                if "=" not in line or line.startswith("#"):
                    continue
                k, _, v = line.partition("=")
                key = k.strip()
                if key in self.data:
                    # Пароль может содержать значимые пробелы по краям.
                    if key == "password":
                        self.data[key] = _unescape_setting(v)
                    else:
                        self.data[key] = _unescape_setting(v).strip()
        self.data["language"] = i18n.normalize(self.data.get("language"))
        try:
            self.data["regint"] = str(
                max(0, int(str(self.data.get("regint", "120")).strip())))
        except (TypeError, ValueError):
            self.data["regint"] = "120"
        if self.data.get("transport") not in ("udp", "tcp", "tls"):
            self.data["transport"] = "udp"
        if self.data.get("answermode") not in ("manual", "auto", "early"):
            self.data["answermode"] = "manual"
        for key in ("audio_source", "audio_player", "audio_alert"):
            value = str(self.data.get(key, "")).strip()
            driver = value.split(",", 1)[0].strip() if "," in value else ""
            if driver not in ("alsa", "pulse"):
                self.data[key] = "alsa,default"
        has_account = bool(self.data.get("user") and self.data.get("domain"))
        need_save = bool(self.data.get("password")) or bool(
            self._account_passwords())
        if self.keyring_ok and has_account:
            # Пароль берём из Secret Service; старый open-text в файле
            # мигрируем и стираем при следующем сохранении.
            pwd = credentials.load_password(self._account_key())
            fallback = self._account_passwords()
            plain_pwd = self.data.get("password")
            if pwd is None and fallback.get(self._account_key()):
                pwd = fallback[self._account_key()]
            if pwd is None and plain_pwd:
                pwd = plain_pwd
                credentials.save_password(self._account_key(), pwd)
            self.data["password"] = pwd or ""
            # переносим остальные пароли из fallback-карты в keyring
            all_ok = True
            for key, value in fallback.items():
                if not value:
                    continue
                if credentials.load_password(key) is None:
                    if not credentials.save_password(key, value):
                        all_ok = False
            if all_ok:
                self.data["account_passwords"] = ""
            if need_save:
                # убираем открытый пароль/карту из файла после миграции
                try:
                    self.save()
                except OSError:
                    pass
        else:
            # Fallback: файл с правами 0600. Если текущий пароль в строке
            # password пуст, берём его из карты паролей аккаунтов.
            mapping = self._account_passwords()
            key = self._account_key()
            pwd = self.data.get("password") or mapping.get(key, "")
            self.data["password"] = pwd
            if pwd and mapping.get(key) != pwd:
                mapping[key] = pwd
                self.data["account_passwords"] = self._save_account_passwords(
                    mapping)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        to_write = dict(self.data)
        has_account = bool(self.data.get("user") and self.data.get("domain"))
        if self.keyring_ok and has_account:
            stored = credentials.save_password(
                self._account_key(), to_write.get("password", ""))
            if stored:
                to_write["password"] = ""  # в файле пароль не храним
                current_key = self._account_key()
                mapping = {
                    k: v for k, v in self._account_passwords().items()
                    if k != current_key
                }
                all_ok = True
                for key, value in mapping.items():
                    if value and not credentials.save_password(key, value):
                        all_ok = False
                if all_ok:
                    to_write["account_passwords"] = ""
                    self.data["account_passwords"] = ""
                else:
                    encoded = self._save_account_passwords(mapping)
                    to_write["account_passwords"] = encoded
                    self.data["account_passwords"] = encoded
            # Если keyring внезапно недоступен, пароль остаётся в файле 0600,
            # чтобы не потерять его.
        else:
            mapping = self._account_passwords()
            key = self._account_key()
            pwd = to_write.get("password", "")
            if pwd:
                mapping[key] = pwd
            else:
                mapping.pop(key, None)
            encoded = self._save_account_passwords(mapping)
            to_write["account_passwords"] = encoded
            self.data["account_passwords"] = encoded
        tmp = self.path.with_name(f".{self.path.name}.tmp")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("# Siphon settings\n")
                for k, v in to_write.items():
                    fh.write(f"{k}={_escape_setting(v)}\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


# --------------------------------------------------------------------------
# Управление baresip
# --------------------------------------------------------------------------
class Baresip:
    """Запуск/остановка процесса baresip с нашим конфигом."""

    def __init__(self, run_dir: Path = RUN_DIR, ctrl_port: int = CTRL_PORT) -> None:
        self.run_dir = run_dir
        self.ctrl_port = ctrl_port
        self.proc: subprocess.Popen | None = None
        self.log_path = run_dir / "baresip.log"
        self._reg_cache_key: tuple[int, int] | None = None
        self._reg_cache: str | None = None

    def configure(self, settings: Settings, blf: bool = True) -> None:
        write_config(
            self.run_dir,
            ctrl_port=self.ctrl_port,
            audio_source=settings.data.get("audio_source"),
            audio_player=settings.data.get("audio_player"),
            audio_alert=(settings.data.get("audio_alert")
                         or settings.data.get("audio_player")),
        )
        write_accounts(self.run_dir, [{
            "enabled": True,
            "user": settings.data["user"],
            "domain": settings.data["domain"],
            "password": settings.data["password"],
            "display_name": settings.data["display_name"],
            "regint": settings.data["regint"],
            "outbound": settings.data["outbound"],
            "transport": settings.data["transport"] or "udp",
            "answermode": settings.data.get("answermode") or "manual",
        }])
        write_contacts(self.run_dir, load_contacts(),
                       settings.data.get("domain", ""), blf=blf)

    def _kill_stale(self) -> None:
        """Убивает осиротевшие baresip от прошлых запусков приложения.

        Смотрим /proc/<pid>/cmdline и ищем именно процесс baresip с
        `-f <наш run_dir>`: pgrep -f по подстроке мог задеть чужой
        процесс или второй экземпляр приложения.
        """
        own = self.proc.pid if self.proc is not None and self.proc.poll() is None else None
        target = str(self.run_dir.resolve())
        pids: list[int] = []
        proc_root = Path("/proc")
        try:
            entries = list(proc_root.iterdir())
        except OSError:
            entries = []
        for entry in entries:
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            if pid == os.getpid() or pid == own:
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            args = [a.decode("utf-8", "replace")
                    for a in raw.split(b"\0") if a]
            if not args or Path(args[0]).name != "baresip":
                continue
            fdir = None
            for i, arg in enumerate(args):
                if arg == "-f" and i + 1 < len(args):
                    fdir = args[i + 1]
                    break
                if arg.startswith("-f") and len(arg) > 2:
                    fdir = arg[2:]
                    break
            if not fdir:
                continue
            try:
                same = Path(fdir).resolve() == Path(target)
            except OSError:
                same = False
            if same:
                pids.append(pid)
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        deadline = time.time() + 3.0
        alive = [p for p in pids if Path(f"/proc/{p}").exists()]
        while alive and time.time() < deadline:
            time.sleep(0.2)
            alive = [p for p in alive if Path(f"/proc/{p}").exists()]
        for pid in alive:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        for _ in range(15):
            try:
                probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                probe.bind(("127.0.0.1", self.ctrl_port))
                probe.close()
                return
            except OSError:
                time.sleep(0.2)

    def start(self) -> None:
        if self.proc and self.proc.poll() is None:
            return
        self._kill_stale()
        self._reg_cache_key = None
        self._reg_cache = None
        clean_runtime_state(self.run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.log_path.unlink(missing_ok=True)
        log = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            self.proc = subprocess.Popen(
                ["baresip", "-f", str(self.run_dir)],
                stdout=log, stderr=subprocess.STDOUT,
            )
        except OSError:
            self.proc = None
            raise
        finally:
            os.close(log)

    def registration_status(self) -> str | None:
        """Читает последнюю строку статуса регистрации из лога baresip."""
        try:
            st = self.log_path.stat()
            key = (st.st_mtime_ns, st.st_size)
            if key == self._reg_cache_key:
                return self._reg_cache
            with self.log_path.open("rb") as fh:
                size = st.st_size
                fh.seek(max(0, size - 65536))
                text = fh.read().decode("utf-8", errors="replace")
        except OSError:
            return None
        result = None
        for line in reversed(text.splitlines()):
            m = re.search(r"\{(\d+/(?:UDP|TCP|TLS)/v[46])\}\s+(\d{3})\s+([A-Za-z ]+)", line)
            if m:
                code = int(m.group(2))
                reason = m.group(3).strip()
                if 200 <= code < 300:
                    result = tr("registered ({mode}, {code} {reason})",
                                mode=m.group(1), code=code, reason=reason)
                else:
                    result = tr("registration error: {code} {reason}",
                                code=code, reason=reason)
                break
        self._reg_cache_key = key
        self._reg_cache = result
        return result

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    # Не дождались и после SIGKILL: ручку не обнуляем,
                    # иначе живой baresip станет сиротой без handle
                    # (и будет держать ctrl-порт).
                    pass
        # Обнуляем только мёртвый процесс; живого не теряем.
        if not self.proc or self.proc.poll() is not None:
            self.proc = None
        self._reg_cache_key = None
        self._reg_cache = None

    @property
    def alive(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)


class _Bridge(QObject):
    """Переносит callback'и фоновых потоков в GUI-поток Qt."""

    event = pyqtSignal(dict)
    response = pyqtSignal(dict)
    rec_state = pyqtSignal(bool, str)
    restart_done = pyqtSignal(bool, str)


# --------------------------------------------------------------------------
# Главное окно
# --------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        app = QApplication.instance()
        if app is not None and theme.current() is None:
            theme.apply_theme(app)
        self._c = theme.colors()

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.resize(420, 680)
        self.setMinimumWidth(360)

        self.settings = Settings()
        i18n.set_language(self.settings.data.get("language")
                          or i18n.detect_language())
        self.baresip = Baresip()
        self.calllog = CallLog()

        self._last_recording: str | None = None
        self._auto_record = self.settings.data.get("auto_record", "true") != "false"
        self._closing = False
        self._cleaned = False
        self._restarting = False
        self._restart_pending = False
        self._calls: dict[str, dict] = {}
        self._selected_call: str | None = None
        self._held = False
        self._muted = False
        self._presence: dict[str, str] = {}
        self._blf_enabled = self.settings.data.get("blf", "true") != "false"
        self._blf_applied = self._blf_enabled
        self._incoming_peer: str | None = None
        self._selected_contact: str | None = None
        self._editing_contact: str | None = None
        self._history_row: dict | None = None
        self._history_rows: list[dict] = []
        self._contact_cache: list[tuple] = []
        self._hist_base_widths: list[int] | None = None
        self._pending_dtmf = ""
        self._phase = "idle"
        self._dnd = self.settings.data.get("dnd") == "true"
        self._dnd_synced = False
        self._online = False
        self._status_manual = False
        self._status_syncing = False
        self._account_syncing = False
        self._accounts_seeded = False
        self._suppress_ask_close = False
        self._control_prompt_shown = False
        self._log_win: LogWindow | None = None
        self._close_dialog = None
        self._tick_count = 0

        self._bridge = _Bridge(self)
        self._bridge.event.connect(self._handle_event)
        self._bridge.response.connect(self._handle_response)
        self._bridge.rec_state.connect(self._handle_rec_state)
        self._bridge.restart_done.connect(self._handle_restart_done)

        self.client = CtrlClient(port=CTRL_PORT,
                                 on_event=self._on_event,
                                 on_response=self._on_response)
        self.recorder = Recorder(on_state=self._on_rec_state)
        self._sync_recorder_audio()

        self._build_ui()
        self._refresh_contacts()
        self._load_history()

        self.tray = Tray(
            on_show=self._show_window,
            on_answer=lambda: self._send("accept"),
            on_hangup=lambda: self._send("hangupall"),
            on_toggle_rec=self._toggle_record,
            on_toggle_dnd=self._toggle_dnd,
            on_quit=self._quit,
        )
        self.tray.set_call_state(False, dnd=self._dnd)
        self._update_dnd_button()

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ---------- построение UI ----------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 10)
        root.setSpacing(6)

        root.addLayout(self._build_top_bar())
        self._account_win = self._build_account_dialog()

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setIconSize(QSize(15, 15))
        bar = self.tabs.tabBar()
        bar.setExpanding(True)
        bar.setUsesScrollButtons(False)
        bar.setElideMode(Qt.TextElideMode.ElideNone)
        bar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.addTab(
            self._build_calls_page(),
            icons.icon("keypad", self._c["muted"]),
            tr("Calls"),
        )
        self.tabs.addTab(
            self._build_contacts_page(),
            icons.icon("contacts", self._c["muted"]),
            tr("Contacts"),
        )
        self.tabs.addTab(
            self._build_history_page(),
            icons.icon("history", self._c["muted"]),
            tr("History"),
        )
        self.tabs.setCurrentIndex(0)
        root.addWidget(self.tabs, 1)
        self._tab_icons = ["keypad", "contacts", "history"]
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._on_tab_changed(self.tabs.currentIndex())

    def _on_tab_changed(self, index: int) -> None:
        """Иконка активной вкладки ярче, остальные приглушены."""
        names = getattr(self, "_tab_icons", None)
        if not names or index < 0 or index >= len(names):
            return
        for i, name in enumerate(names):
            color = self._c["text"] if i == index else self._c["muted"]
            self.tabs.setTabIcon(i, icons.icon(name, color))

    def _build_top_bar(self) -> QHBoxLayout:
        c = self._c
        row = QHBoxLayout()
        row.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(22))
        logo.setFixedSize(24, 24)
        row.addWidget(logo)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.log_btn = IconButton(
            "log", tr("Event log"), color=c["muted"], size="sm",
            callback=self._show_log_window)
        self.settings_btn = IconButton(
            "settings", tr("Settings"), color=c["muted"], size="sm",
            callback=self._show_account_window)
        self.menu_btn = IconButton(
            "more", tr("Menu"), color=c["muted"], size="sm",
            callback=self._show_main_menu)
        row.addWidget(self.log_btn)
        row.addWidget(self.settings_btn)
        row.addWidget(self.menu_btn)
        return row

    def _build_account_dialog(self) -> QDialog:
        dlg = ConfirmCloseDialog(
            self, confirm_close=self._account_dialog_can_close)
        dlg.setWindowTitle(tr("Settings — Account"))
        dlg.resize(500, 650)
        root = QVBoxLayout(dlg)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)
        d = self.settings.data
        self.entries: dict[str, QLineEdit] = {}
        rows = [
            ("domain", tr("Server (Asterisk)")),
            ("user", tr("Login / number")),
            ("password", tr("Password")),
            ("display_name", tr("Name")),
            ("outbound", tr("Outbound proxy")),
            ("regint", tr("Registration interval, s")),
        ]
        for key, label in rows:
            entry = QLineEdit(str(d.get(key, "")))
            if key == "password":
                entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.entries[key] = entry
            form.addRow(label, entry)

        self.transport_combo = QComboBox()
        for tid, label in (("udp", "UDP"), ("tcp", "TCP"), ("tls", "TLS")):
            self.transport_combo.addItem(label, tid)
        transport = d.get("transport", "udp") or "udp"
        idx = self.transport_combo.findData(transport)
        self.transport_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow(tr("Transport"), self.transport_combo)

        self.answermode_combo = QComboBox()
        for aid, label in (("manual", tr("Manual")),
                           ("auto", tr("Automatic"))):
            self.answermode_combo.addItem(label, aid)
        am = d.get("answermode", "manual") or "manual"
        idx = self.answermode_combo.findData(am)
        self.answermode_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow(tr("Answer mode"), self.answermode_combo)

        self.audio_source_combo = QComboBox()
        self.audio_source_combo.setToolTip(tr("Microphone for calls"))
        self.audio_source_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.audio_source_combo.setMinimumContentsLength(18)
        form.addRow(tr("Microphone"), self.audio_source_combo)

        self.audio_player_combo = QComboBox()
        self.audio_player_combo.setToolTip(
            tr("Speakers or headphones for calls"))
        self.audio_player_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.audio_player_combo.setMinimumContentsLength(18)
        form.addRow(tr("Output device"), self.audio_player_combo)
        # Список устройств запрашиваем при открытии настроек, чтобы не
        # задерживать запуск приложения вызовами pactl.
        self._refresh_audio_combos(load_devices=False)

        self.language_combo = QComboBox()
        for code, label in i18n.LANGUAGES.items():
            self.language_combo.addItem(label, code)
        lang = self.settings.data.get("language") or i18n.get_language()
        lidx = self.language_combo.findData(lang)
        self.language_combo.setCurrentIndex(lidx if lidx >= 0 else 0)
        self.language_combo.setToolTip(tr("Language"))
        form.addRow(tr("Language"), self.language_combo)
        root.addLayout(form)

        self.autostart_check = QCheckBox(tr("Run at login"))
        self.autostart_check.setChecked(is_autostart_enabled())
        self.autostart_check.toggled.connect(self._on_autostart_toggled)
        root.addWidget(self.autostart_check)

        self.autorec_check = QCheckBox(tr("Record calls automatically"))
        self.autorec_check.setChecked(self._auto_record)
        self.autorec_check.toggled.connect(self._on_autorec_toggled)
        root.addWidget(self.autorec_check)

        self.ask_close_check = QCheckBox(tr("Ask on first close"))
        self.ask_close_check.setChecked(
            d.get("close_action", "ask") == "ask")
        self.ask_close_check.toggled.connect(self._on_ask_close_toggled)
        root.addWidget(self.ask_close_check)
        root.addStretch(1)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.connect_btn = QPushButton(tr("Save and connect"))
        self.connect_btn.setObjectName("primary")
        self.connect_btn.setDefault(True)
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        self.del_account_btn = QPushButton(tr("Delete"))
        self.del_account_btn.setObjectName("danger")
        self.del_account_btn.setToolTip(
            tr("Remove this account from the list; the password in keyring is kept"))
        self.del_account_btn.clicked.connect(self._on_delete_account_clicked)
        self.account_status = QLabel(tr("Not connected"))
        self.account_status.setObjectName("mutedLabel")
        self.account_status.setWordWrap(True)
        btns.addWidget(self.connect_btn)
        btns.addWidget(self.account_status, 1)
        btns.addSpacing(8)
        btns.addWidget(self.del_account_btn)
        root.addLayout(btns)

        dlg.hide()
        return dlg

    def _build_calls_page(self) -> QWidget:
        c = self._c
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # На широком окне панель набора не растягивается на всю ширину,
        # а остаётся компактной по центру.
        content = QWidget()
        content.setMaximumWidth(460)
        content.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Expanding)
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 8, 4, 4)
        root.setSpacing(8)

        self.dial_label = QLabel(tr("Number or address"))
        self.dial_label.setObjectName("sectionTitle")
        root.addWidget(self.dial_label)

        self.number_entry = QLineEdit()
        self.number_entry.setObjectName("dialEntry")
        self.number_entry.setPlaceholderText(tr("Dial number or sip:user@host"))
        self.number_entry.setClearButtonEnabled(True)
        self.number_entry.returnPressed.connect(self._do_call)
        root.addWidget(self.number_entry)

        self.call_state = QLabel("")
        self.call_state.setObjectName("callState")
        self.call_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.call_state.setProperty("state", "")
        self.call_state.setSizePolicy(
            self.call_state.sizePolicy().Policy.Expanding,
            self.call_state.sizePolicy().Policy.Fixed,
        )
        self.call_state.hide()
        root.addWidget(self.call_state)

        dial_row = QHBoxLayout()
        dial_row.setSpacing(10)
        self.call_btn = IconButton(
            "call", tr("Call"), color=c["green"], size="lg",
            accent="green", callback=self._do_call)
        self.answer_btn = IconButton(
            "answer", tr("Answer (F2)"), color=c["blue"], size="lg",
            accent="blue", callback=lambda: self._send("accept"))
        self.hangup_btn = IconButton(
            "hangup", tr("Hang up (F4)"), color=c["red"], size="lg",
            accent="red", callback=lambda: self._send("hangupall"))
        self.transfer_btn = IconButton(
            "transfer", tr("Transfer call"), color=c["text"], size="lg",
            callback=self._on_transfer_toggle)
        for btn in (self.call_btn, self.answer_btn,
                    self.hangup_btn, self.transfer_btn):
            dial_row.addWidget(btn, 1, Qt.AlignmentFlag.AlignHCenter)
        root.addLayout(dial_row)

        # Скрытая панель перевода вызова
        self.transfer_box = QFrame()
        self.transfer_box.setObjectName("transferBox")
        t_layout = QVBoxLayout(self.transfer_box)
        t_layout.setContentsMargins(10, 10, 10, 10)
        t_layout.setSpacing(6)
        self.transfer_combo = QComboBox()
        self.transfer_combo.setToolTip(
            tr("Choose a contact from the address book"))
        self.transfer_combo.currentIndexChanged.connect(
            self._on_transfer_contact_chosen)
        t_layout.addWidget(self.transfer_combo)
        self.transfer_entry = QLineEdit()
        self.transfer_entry.setPlaceholderText(tr("number to transfer"))
        t_layout.addWidget(self.transfer_entry)
        t_row = QHBoxLayout()
        t_row.setSpacing(6)
        self.transfer_go_btn = QPushButton(tr("Transfer"))
        self.transfer_go_btn.setIcon(icons.icon("transfer", c["text"]))
        self.transfer_go_btn.clicked.connect(self._on_transfer_clicked)
        self.transfer_cancel_btn = QPushButton(tr("Cancel"))
        self.transfer_cancel_btn.clicked.connect(self.transfer_box.hide)
        t_row.addWidget(self.transfer_go_btn, 1)
        t_row.addWidget(self.transfer_cancel_btn, 1)
        t_layout.addLayout(t_row)
        self.transfer_box.hide()
        root.addWidget(self.transfer_box)

        keypad = QGridLayout()
        keypad.setSpacing(6)
        for i, ch in enumerate(["1", "2", "3", "4", "5", "6",
                                "7", "8", "9", "*", "0", "#"]):
            b = QPushButton(ch)
            b.setObjectName("keypadButton")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(b.sizePolicy().Policy.Expanding,
                            b.sizePolicy().Policy.Fixed)
            b.setMinimumHeight(40)
            b.clicked.connect(
                lambda _checked=False, key=ch: self._on_key_clicked(key))
            keypad.addWidget(b, i // 3, i % 3)
        root.addLayout(keypad)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        self.hold_btn = IconButton(
            "pause", tr("Hold (during a call)"), color=c["text"],
            size="md", callback=self._on_hold_clicked)
        self.hold_btn.setEnabled(False)
        self.mute_btn = IconButton(
            "mic", tr("Mute microphone (during a call)"),
            color=c["text"], size="md", callback=self._on_mute_clicked)
        self.mute_btn.setEnabled(False)
        self.dnd_btn = IconButton(
            "dnd", tr("Do not disturb"), color=c["text"], size="md",
            checkable=True, callback=self._toggle_dnd)
        self.rec_btn = IconButton(
            "record", tr("Record call"), color=c["amber"], size="md",
            callback=self._toggle_record)
        for btn in (self.hold_btn, self.mute_btn,
                    self.dnd_btn, self.rec_btn):
            bottom.addWidget(btn, 1, Qt.AlignmentFlag.AlignHCenter)
        root.addLayout(bottom)
        root.addStretch(1)

        self.status_bar = QFrame()
        self.status_bar.setObjectName("statusBar")
        sb = QHBoxLayout(self.status_bar)
        sb.setContentsMargins(2, 4, 2, 0)
        sb.setSpacing(6)
        self.status_dot = StatusDot()
        sb.addWidget(self.status_dot)
        self.status_combo = QComboBox()
        self.status_combo.addItem(tr("Online"), "online")
        self.status_combo.addItem(tr("Offline"), "offline")
        self.status_combo.setCurrentIndex(1)
        self.status_combo.setToolTip(tr("Connection status"))
        self.status_combo.currentIndexChanged.connect(self._on_status_combo)
        sb.addWidget(self.status_combo, 1)
        self.account_combo = QComboBox()
        self.account_combo.setToolTip(tr("Active account"))
        self.account_combo.currentIndexChanged.connect(self._on_account_combo)
        sb.addWidget(self.account_combo, 1)
        root.addWidget(self.status_bar)

        self._update_dnd_button()
        self._refresh_account_combo()
        outer.addStretch(1)
        outer.addWidget(content, 100)
        outer.addStretch(1)
        return page

    def _build_contacts_page(self) -> QWidget:
        c = self._c
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(4, 8, 4, 4)
        root.setSpacing(8)

        self.cont_search = QLineEdit()
        self.cont_search.setPlaceholderText(tr("Search by name or number"))
        self.cont_search.setClearButtonEnabled(True)
        self.cont_search.textChanged.connect(self._filter_contacts)
        root.addWidget(self.cont_search)

        self.cont_table = QTableWidget(0, 3)
        self.cont_table.setHorizontalHeaderLabels(
            [tr("Name"), tr("Number"), tr("Status")])
        self._setup_table(self.cont_table)
        hh = self.cont_table.horizontalHeader()
        hh.setMinimumSectionSize(20)
        # Имя занимает свободное место, номер и статус — по содержимому.
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.cont_table.itemSelectionChanged.connect(self._on_contact_selected)
        self.cont_table.cellDoubleClicked.connect(self._on_contact_activated)
        self.cont_table.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.cont_table.customContextMenuRequested.connect(
            self._on_contact_context_menu)
        root.addWidget(self.cont_table, 1)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.blf_check = QCheckBox(tr("Statuses (BLF)"))
        self.blf_check.setToolTip(tr("blf_help"))
        self.blf_check.setChecked(self._blf_enabled)
        self.blf_check.toggled.connect(self._on_blf_toggled)
        controls.addWidget(self.blf_check)
        controls.addStretch(1)
        self.cont_add = IconButton(
            "plus", tr("Add contact"), color=c["green"], size="md",
            accent="green", callback=self._on_contact_add)
        self.cont_edit = IconButton(
            "edit", tr("Edit selected contact"), color=c["text"],
            size="md", callback=self._on_contact_edit)
        self.cont_del = IconButton(
            "trash", tr("Delete selected contact"), color=c["red"],
            size="md", accent="red", callback=self._on_contact_del)
        controls.addWidget(self.cont_add)
        controls.addWidget(self.cont_edit)
        controls.addSpacing(8)
        controls.addWidget(self.cont_del)
        root.addLayout(controls)
        self._update_contact_actions()
        return page

    def _build_history_page(self) -> QWidget:
        c = self._c
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 8, 0, 4)
        root.setSpacing(8)

        self.hist_table = QTableWidget(0, 6)
        self.hist_table.setHorizontalHeaderLabels(
            [tr("Time"), "", tr("Number"), tr("Status"), tr("Duration"), ""])
        rec_header = self.hist_table.horizontalHeaderItem(5)
        if rec_header is not None:
            rec_header.setToolTip(tr("Call recording"))
        self._setup_table(self.hist_table)
        self.hist_table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.hist_table.setTextElideMode(Qt.TextElideMode.ElideNone)
        hh = self.hist_table.horizontalHeader()
        hh.setMinimumSectionSize(20)
        # Ширины колонок подбираются адаптивно: по содержимому, а на
        # широком окне свободное место распределяется между колонками.
        for col in (0, 1, 2, 3, 4, 5):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        hh.setStretchLastSection(False)
        self.hist_table.viewport().installEventFilter(self)
        self.hist_table.itemSelectionChanged.connect(self._on_history_selected)
        self.hist_table.cellDoubleClicked.connect(
            self._on_history_double_clicked)
        root.addWidget(self.hist_table, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.redial_btn = IconButton(
            "redial", tr("Call again"), color=c["green"], size="md",
            accent="green", callback=self._on_redial_clicked)
        self.open_rec_btn = IconButton(
            "folder", tr("Open recording"), color=c["text"], size="md",
            callback=self._on_open_rec_clicked)
        row.addWidget(self.redial_btn)
        row.addWidget(self.open_rec_btn)
        row.addStretch(1)
        root.addLayout(row)
        self._update_history_actions()
        return page

    @staticmethod
    def _setup_table(table: QTableWidget) -> None:
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(34)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        table.horizontalHeader().setHighlightSections(False)
        table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    # ---------- пустые состояния и активность кнопок ----------

    def _empty_label(self, table: QTableWidget) -> QLabel:
        """Подпись-заглушка по центру пустой таблицы."""
        lbl = getattr(table, "_empty_label", None)
        if lbl is None:
            lbl = QLabel(table.viewport())
            lbl.setObjectName("emptyLabel")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setWordWrap(True)
            lbl.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            table._empty_label = lbl
            table.viewport().installEventFilter(self)
        return lbl

    def _set_empty(self, table: QTableWidget, text: str | None) -> None:
        lbl = self._empty_label(table)
        lbl.setText(text or "")
        lbl.setVisible(bool(text))
        lbl.setGeometry(table.viewport().rect())

    def _update_contacts_empty(self) -> None:
        table = self.cont_table
        if table.rowCount() == 0:
            self._set_empty(table, tr("no contacts yet — add one with +"))
            return
        visible = any(not table.isRowHidden(r)
                      for r in range(table.rowCount()))
        self._set_empty(table, None if visible else tr("nothing found"))

    def _update_contact_actions(self) -> None:
        has = bool(getattr(self, "_selected_contact", None))
        for name in ("cont_edit", "cont_del"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setEnabled(has)

    def _update_history_actions(self) -> None:
        has = getattr(self, "_history_row", None) is not None
        for name in ("redial_btn", "open_rec_btn"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setEnabled(has)

    # ---------- статус и аккаунты ----------

    def _choose_status(self, status_id: str) -> None:
        """Выбор статуса: «Отключён» не останавливает baresip."""
        online = status_id == "online"
        status_text = tr("Online") if online else tr("Offline")
        self._status_manual = True
        self._set_status(status_text, online=online)
        self._log(tr("status: {status}", status=status_text))

        if online and (not self.baresip.alive or not self.client.connected):
            self._do_restart()
            return

        if self.client.connected:
            self._send("presence", "online" if online else "offline")
        else:
            self._log(tr("presence not sent: no connection to baresip"))

    def _on_status_combo(self, _index: int) -> None:
        if getattr(self, "_status_syncing", False):
            return
        sid = self.status_combo.currentData()
        if sid:
            self._choose_status(str(sid))

    def _set_status(self, text: str, online: bool | None = None) -> None:
        if online is None:
            online = text in (tr("Online"), "В сети")
        self._online = bool(online)
        sid = "online" if online else "offline"
        combo = getattr(self, "status_combo", None)
        if combo is not None:
            idx = combo.findData(sid)
            if idx >= 0 and combo.currentIndex() != idx:
                self._status_syncing = True
                try:
                    combo.setCurrentIndex(idx)
                finally:
                    self._status_syncing = False
        dot = getattr(self, "status_dot", None)
        if dot is not None:
            dot.set_online(self._online)

    def _accounts(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for part in self.settings.data.get("accounts", "").split(";"):
            part = part.strip()
            if not part:
                continue
            user, _, disp = part.partition("|")
            user = user.strip()
            if user:
                out.append((user, disp.strip() or user))
        return out

    def _refresh_account_combo(self) -> None:
        combo = getattr(self, "account_combo", None)
        if combo is None:
            return
        self._seed_accounts()
        items = self._accounts()
        ids = [u for u, _ in items]
        active = self.settings.data.get("active_account", "")
        self._account_syncing = True
        blocked = combo.blockSignals(True)
        try:
            combo.clear()
            if not items:
                combo.addItem(tr("No accounts"), "")
            for user, disp in items:
                label = f"{disp} ({user})" if disp != user else user
                combo.addItem(label, user)
            if active in ids:
                combo.setCurrentIndex(ids.index(active))
            elif ids:
                combo.setCurrentIndex(0)
                self.settings.data["active_account"] = ids[0]
        finally:
            combo.blockSignals(blocked)
            self._account_syncing = False

    def _on_account_combo(self, _index: int) -> None:
        if getattr(self, "_account_syncing", False):
            return
        user = self.account_combo.currentData()
        if user and user != self.settings.data.get("active_account"):
            self._switch_account(str(user))

    def _switch_account(self, user: str) -> None:
        entry = next(((u, d) for u, d in self._accounts() if u == user), None)
        if entry is None:
            return
        self.settings.data["active_account"] = user
        self.settings.data["user"] = user
        self.settings.data["display_name"] = entry[1]
        try:
            pwd = self.settings.load_password_for(
                f"{user}@{self.settings.data['domain']}")
        except Exception:
            pwd = None
        # Не оставляем пароль предыдущего аккаунта: если для нового
        # аккаунта пароля в хранилище нет, поле должно быть пустым.
        self.settings.data["password"] = pwd or ""
        self.settings.save()
        self._log(tr("account: {name} ({user})", name=entry[1], user=user))
        for k, e in getattr(self, "entries", {}).items():
            if k in ("user", "display_name", "password"):
                e.setText(self.settings.data.get(k, ""))
        if self.baresip.alive or self.client.connected:
            self._do_restart()

    def _seed_accounts(self) -> None:
        if getattr(self, "_accounts_seeded", False):
            return
        self._accounts_seeded = True
        if self._accounts():
            return
        user = (self.settings.data.get("user") or "").strip()
        if not user:
            return
        disp = (self.settings.data.get("display_name") or "").strip() or user
        self._save_accounts([(user, disp)])

    def _save_accounts(self, items: list[tuple[str, str]]) -> None:
        safe_items = []
        for u, d in items:
            u = (u or "").replace(";", "").replace("|", "").strip()
            d = (d or "").replace(";", " ").replace("|", "/").strip()
            if u:
                safe_items.append((u, d or u))
        self.settings.data["accounts"] = ";".join(
            f"{u}|{d}" for u, d in safe_items)
        self.settings.save()

    def _remember_account(self) -> None:
        user = (self.settings.data.get("user") or "").strip()
        if not user:
            return
        disp = (self.settings.data.get("display_name") or "").strip() or user
        items = [(u, disp if u == user else d) for u, d in self._accounts()]
        if user not in [u for u, _ in items]:
            items.append((user, disp))
        self._save_accounts(items)
        self.settings.data["active_account"] = user
        self.settings.save()
        self._refresh_account_combo()

    def _delete_account(self, user: str) -> bool:
        current = self._accounts()
        if user not in [u for u, _ in current]:
            return False
        items = [(u, d) for u, d in current if u != user]
        self._save_accounts(items)
        if self.settings.data.get("active_account") == user:
            remaining = [u for u, _ in items]
            if remaining:
                self.settings.data["active_account"] = remaining[0]
                self.settings.save()
                self._refresh_account_combo()
                self._switch_account(remaining[0])
                return True
            old_key = f"{user}@{self.settings.data.get('domain', '')}"
            old_pwd = self.settings.data.get("password", "")
            self.settings.data["active_account"] = ""
            self.settings.data["user"] = ""
            self.settings.data["display_name"] = ""
            self.settings.remember_password_only(old_key, old_pwd)
            self.settings.data["password"] = ""
            self.settings.save()
            if self.baresip.alive or self.client.connected:
                self.client.stop()
                self.baresip.stop()
            self._reset_call_state()
            self._status_manual = False
            self._set_status(tr("Offline"), online=False)
            self._refresh_account_combo()
            for k, e in getattr(self, "entries", {}).items():
                if k in ("user", "display_name", "password"):
                    e.setText(self.settings.data.get(k, ""))
        else:
            self._refresh_account_combo()
        return True

    def _confirm(self, title: str, text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(tr("Yes"), QMessageBox.ButtonRole.YesRole)
        no = box.addButton(tr("No"), QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return clicked is yes

    def _on_delete_account_clicked(self, *_args) -> None:
        user = (self.settings.data.get("user") or "").strip()
        if not user:
            self.account_status.setText(tr("nothing to delete"))
            return
        if user not in [u for u, _ in self._accounts()]:
            self.account_status.setText(tr("already not in list"))
            return
        if self._confirm(tr("Delete account"),
                         tr("Delete account {user}?", user=user)):
            self._delete_account(user)
            self._log(tr("account removed from list: {user}", user=user))
            self.account_status.setText(tr("account removed"))

    # ---------- контакты ----------

    def _contact_presence_key(self, number: str) -> str:
        """Ключ `user@host` для сопоставления с выводом presence."""
        s = str(number or "").strip()
        s = re.sub(r"^sips?:", "", s, flags=re.IGNORECASE)
        s = s.split(";", 1)[0].split("?", 1)[0]
        if "@" not in s:
            s = f"{s}@{self.settings.data.get('domain', '')}"
        user, _, host = s.partition("@")
        host = host.split(":", 1)[0]
        return f"{user}@{host}"

    def _presence_key_from_uri(self, uri: str) -> str:
        u = re.sub(r"^sips?:", "", uri or "", flags=re.IGNORECASE)
        u = u.split(";", 1)[0].split("?", 1)[0]
        if "@" in u:
            user, _, host = u.partition("@")
            u = f"{user}@{host.split(':', 1)[0]}"
        return u

    def _forget_presence(self, number: str) -> None:
        key = self._contact_presence_key(number)
        for uri in list(self._presence):
            if self._presence_key_from_uri(uri) == key:
                self._presence.pop(uri, None)

    def _refresh_contacts(self) -> bool:
        items = load_contacts()
        colors = {"online": self._c["green"],
                  "offline": self._c["muted"],
                  "busy": self._c["red"],
                  "unknown": self._c["muted"]}
        new_rows: list[tuple[str, str, str, str, str]] = []
        for c in items:
            num = str(c.get("number", "") or "")
            key = self._contact_presence_key(num)
            st = None
            for uri, value in self._presence.items():
                if self._presence_key_from_uri(uri) == key:
                    st = value
                    break
            if st is None:
                st = c.get("status") or "unknown"
            new_rows.append((
                c.get("name", "") or num,
                num,
                status_label(st),
                colors.get(st, self._c["muted"]),
                st,
            ))
        if new_rows != self._contact_cache:
            self._contact_cache = new_rows
            sel = getattr(self, "_selected_contact", None)
            table = self.cont_table
            blocked = table.blockSignals(True)
            table.setRowCount(len(new_rows))
            for r, (name, num, label, color, _raw) in enumerate(new_rows):
                i0 = QTableWidgetItem(name)
                i1 = QTableWidgetItem(num)
                i2 = QTableWidgetItem(label)
                i2.setForeground(QColor(color))
                for it in (i0, i1, i2):
                    it.setData(Qt.ItemDataRole.UserRole, num)
                table.setItem(r, 0, i0)
                table.setItem(r, 1, i1)
                table.setItem(r, 2, i2)
                if sel == num:
                    table.selectRow(r)
            table.blockSignals(blocked)
            self._filter_contacts(self.cont_search.text())
        self._fill_transfer_contacts(items)
        self._update_contacts_empty()
        self._update_contact_actions()
        return False

    def _filter_contacts(self, text: str) -> None:
        if not hasattr(self, "cont_table"):
            return
        query = (text or "").strip().lower()
        table = self.cont_table
        for row in range(table.rowCount()):
            i0 = table.item(row, 0)
            i1 = table.item(row, 1)
            hay = ((i0.text() if i0 else "") + " " +
                   (i1.text() if i1 else "")).lower()
            table.setRowHidden(row, bool(query) and query not in hay)
        self._update_contacts_empty()

    def _fill_transfer_contacts(self, items: list[dict] | None = None) -> None:
        if not hasattr(self, "transfer_combo"):
            return
        if items is None:
            items = load_contacts()
        # Сохраняем выбор: _refresh_contacts зовёт нас на каждое обновление
        # и не должен сбрасывать выбранный контакт в «Contacts…».
        prev = self.transfer_combo.currentData()
        blocked = self.transfer_combo.blockSignals(True)
        try:
            self.transfer_combo.clear()
            self.transfer_combo.addItem(tr("Contacts…"), "")
            seen: set[str] = set()
            for c in items:
                num = str(c.get("number", "")).strip()
                if not num or num in seen:
                    continue
                seen.add(num)
                name = c.get("name") or num
                self.transfer_combo.addItem(f"{name} ({num})", num)
            idx = self.transfer_combo.findData(prev) if prev else 0
            self.transfer_combo.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.transfer_combo.blockSignals(blocked)

    def _on_transfer_contact_chosen(self, index: int) -> None:
        num = self.transfer_combo.itemData(index)
        if num and hasattr(self, "transfer_entry"):
            self.transfer_entry.setText(str(num))

    def _on_contact_selected(self) -> None:
        selected = self.cont_table.selectedItems()
        if not selected:
            self._selected_contact = None
            self._update_contact_actions()
            return
        row = selected[0].row()
        item = self.cont_table.item(row, 1)
        self._selected_contact = item.text() if item is not None else None
        self._update_contact_actions()

    def _on_contact_activated(self, row: int, _col: int = 0) -> None:
        item = self.cont_table.item(row, 1)
        if item is None:
            return
        num = item.text()
        if (self._incoming_peer
                and self._short_number(self._incoming_peer)
                == self._short_number(num)):
            self._send("accept")
            self._incoming_peer = None
        else:
            self.tabs.setCurrentIndex(0)
            self.number_entry.setText(num)
            self._do_call()

    def _on_contact_context_menu(self, pos) -> None:
        table = self.cont_table
        row = table.rowAt(pos.y())
        if row < 0:
            return
        item = table.item(row, 1)
        if item is None:
            return
        num = item.text()
        table.selectRow(row)
        self._selected_contact = num
        menu = QMenu(self)
        menu.addAction(tr("Online"),
                       lambda: self._set_contact_status(num, "online"))
        menu.addAction(tr("Offline"),
                       lambda: self._set_contact_status(num, "offline"))
        menu.addSeparator()
        menu.addAction(tr("Call"), lambda: self._call_contact(num))
        menu.addAction(tr("Edit…"), lambda: self._edit_contact(num))
        menu.addAction(tr("Delete"), self._on_contact_del)
        menu.exec(table.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _call_contact(self, num: str) -> None:
        self.tabs.setCurrentIndex(0)
        self.number_entry.setText(num)
        self._do_call()

    def _set_contact_status(self, number: str, status: str) -> None:
        items = load_contacts()
        for c in items:
            if c.get("number") == number:
                # `presence` — флаг BLF-подписки (см. ContactDialog
                # «Show status (BLF)» и write_contacts: ";presence=p2p"),
                # а не текущее состояние. Раньше сюда записывали
                # (status == "online"), и смена статуса на «Offline»
                # молча снимала BLF-подписку, а «Online» — навязывала
                # её контактам, где она не нужна.
                # Статус держим отдельно: он используется как фолбэк,
                # пока нет живого presence (см. _refresh_contacts).
                c["status"] = status
        self._forget_presence(number)
        if not self._save_contacts_file(items):
            return
        self._configure_baresip()
        self._refresh_contacts()
        self._log(tr("contact status {number}: {status}",
                     number=number, status=status_label(status)))

    def _configure_baresip(self) -> bool:
        try:
            self.baresip.configure(self.settings, blf=self._blf_enabled)
            return True
        except OSError as exc:
            self._log(tr("baresip config error: {exc}", exc=exc))
            return False

    def _save_contacts_file(self, items: list[dict]) -> bool:
        try:
            save_contacts(items)
            return True
        except OSError as exc:
            self._log(tr("contacts save error: {exc}", exc=exc))
            return False

    def _on_autorec_toggled(self, checked: bool) -> None:
        self._auto_record = bool(checked)
        self.settings.data["auto_record"] = "true" if self._auto_record else "false"
        self.settings.save()

    def _on_blf_toggled(self, checked: bool) -> None:
        self._blf_enabled = bool(checked)
        self.settings.data["blf"] = "true" if self._blf_enabled else "false"
        self.settings.save()
        self._configure_baresip()
        self._log(tr("BLF enabled (applies after reconnect)")
                  if self._blf_enabled
                  else tr("BLF disabled (applies after reconnect)"))
        self._refresh_contacts()

    def _on_contact_add(self, *_args) -> None:
        dlg = ContactDialog(self, title=tr("New contact"))
        ok = dlg.exec()
        values = dlg.values()
        dlg.deleteLater()
        if not ok:
            return
        name, num, presence = values
        if not num:
            return
        items = load_contacts()
        existing = next((c for c in items if c.get("number") == num), None)
        if existing is not None:
            if bool(existing.get("presence", True)) != bool(presence):
                existing.pop("status", None)
                self._forget_presence(num)
            existing["name"] = name or num
            existing["presence"] = presence
        else:
            items.append({"name": name or num, "number": num,
                          "presence": presence})
        if not self._save_contacts_file(items):
            return
        self._configure_baresip()
        self._refresh_contacts()
        self._log(tr("contact added: {num}", num=num))

    def _edit_contact(self, number: str) -> None:
        items = load_contacts()
        contact = next((c for c in items if c.get("number") == number), None)
        if contact is None:
            return
        dlg = ContactDialog(
            self,
            title=tr("Edit contact"),
            name=contact.get("name", "") or number,
            number=number,
            presence=bool(contact.get("presence", True)),
        )
        ok = dlg.exec()
        values = dlg.values()
        dlg.deleteLater()
        if not ok:
            return
        name, new_num, presence = values
        if not new_num:
            return
        # Убираем возможный дубликат с новым номером (кроме редактируемого)
        items = [c for c in items
                 if c is contact or c.get("number") != new_num]
        if bool(contact.get("presence", True)) != bool(presence):
            contact.pop("status", None)
            self._forget_presence(number)
            self._forget_presence(new_num)
        elif number != new_num:
            self._forget_presence(number)
            self._forget_presence(new_num)
        contact["name"] = name or new_num
        contact["number"] = new_num
        contact["presence"] = presence
        if not self._save_contacts_file(items):
            return
        self._selected_contact = new_num
        self._configure_baresip()
        self._refresh_contacts()
        self._log(tr("contact updated: {num}", num=new_num))

    def _on_contact_edit(self, *_args) -> None:
        num = getattr(self, "_selected_contact", None)
        if not num:
            self._log(tr("select a contact in the list first, then edit it"))
            return
        self._edit_contact(num)

    def _delete_contact(self, number: str) -> None:
        items = [c for c in load_contacts() if c.get("number") != number]
        if not self._save_contacts_file(items):
            return
        self._forget_presence(number)
        if self._selected_contact == number:
            self._selected_contact = None
        self._configure_baresip()
        self._refresh_contacts()
        self._log(tr("contact deleted: {number}", number=number))

    def _on_contact_del(self, *_args) -> None:
        num = getattr(self, "_selected_contact", None)
        if not num:
            return
        if self._confirm(tr("Delete contact"),
                         tr("Delete contact {num}?", num=num)):
            self._delete_contact(num)

    # ---------- история звонков ----------

    def _load_history(self) -> bool:
        rows = list(reversed(self.calllog.load()))
        self._history_rows = rows
        self._history_row = None
        dirs = {"outgoing": "arrow_out", "incoming": "arrow_in"}
        statuses = {key: tr(key) for key in
                    ("answered", "missed", "outgoing", "failed")}
        colors = {
            "missed": self._c["red"],
            "answered": self._c["green"],
            "outgoing": self._c["blue"],
            "failed": self._c["muted"],
        }
        table = self.hist_table
        blocked = table.blockSignals(True)
        try:
            table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                status = row.get("status", "")
                rec_path = row.get("recording", "") or ""
                duration = CallLog.format_duration(row.get("duration"))
                tip = tr(
                    "history_tooltip",
                    timestamp=row.get("timestamp", ""),
                    peer=row.get("peer", ""),
                    duration=duration or "—",
                    recording=rec_path or tr("none"),
                )
                ts_item = QTableWidgetItem(row.get("timestamp", ""))
                dir_item = QTableWidgetItem("")
                dir_item.setIcon(icons.icon(
                    dirs.get(row.get("direction", ""), "arrow_out"),
                    colors.get(status, self._c["muted"]), size=16))
                dir_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                peer_item = QTableWidgetItem(row.get("peer", ""))
                status_item = QTableWidgetItem(statuses.get(status, status))
                status_item.setForeground(
                    QColor(colors.get(status, self._c["text"])))
                dur_item = QTableWidgetItem(duration)
                dur_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                rec_item = QTableWidgetItem("")
                rec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if rec_path:
                    rec_item.setIcon(icons.icon("record", self._c["red"],
                                                size=15))
                for it in (ts_item, dir_item, peer_item, status_item,
                           dur_item, rec_item):
                    it.setToolTip(tip)
                table.setItem(r, 0, ts_item)
                table.setItem(r, 1, dir_item)
                table.setItem(r, 2, peer_item)
                table.setItem(r, 3, status_item)
                table.setItem(r, 4, dur_item)
                table.setItem(r, 5, rec_item)
        finally:
            table.blockSignals(blocked)
        self._calc_history_widths()
        self._fit_history_columns()
        self._set_empty(self.hist_table,
                        tr("call history is empty") if not rows else None)
        self._update_history_actions()
        return False

    def _calc_history_widths(self) -> None:
        """Запоминает минимальные ширины колонок истории по содержимому."""
        table = self.hist_table
        table.resizeColumnsToContents()
        base = [table.columnWidth(i) for i in range(table.columnCount())]
        if len(base) >= 6:
            base[1] = max(base[1], 32)
            base[5] = max(base[5], 32)
        self._hist_base_widths = base

    def _fit_history_columns(self) -> None:
        """Растягивает колонки истории на свободную ширину окна."""
        if not hasattr(self, "hist_table"):
            return
        base = self._hist_base_widths
        if not base or len(base) != self.hist_table.columnCount():
            return
        avail = self.hist_table.viewport().width()
        if avail <= 0:
            return
        widths = list(base)
        total = sum(base)
        if avail > total:
            extra = avail - total
            weights = {0: 1, 2: 2, 3: 1, 4: 1}
            weight_sum = sum(weights.values())
            used = 0
            for col, weight in weights.items():
                add = int(extra * weight / weight_sum)
                widths[col] += add
                used += add
            widths[2] += extra - used
        for col, width in enumerate(widths):
            self.hist_table.setColumnWidth(col, width)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if (hasattr(self, "hist_table")
                    and obj is self.hist_table.viewport()):
                self._fit_history_columns()
            for attr in ("hist_table", "cont_table"):
                table = getattr(self, attr, None)
                if table is not None and obj is table.viewport():
                    lbl = getattr(table, "_empty_label", None)
                    if lbl is not None:
                        lbl.setGeometry(table.viewport().rect())
        return super().eventFilter(obj, event)

    def _on_history_selected(self) -> None:
        selected = self.hist_table.selectedItems()
        if not selected:
            self._history_row = None
            self._update_history_actions()
            return
        row = selected[0].row()
        if 0 <= row < len(self._history_rows):
            self._history_row = self._history_rows[row]
        else:
            self._history_row = None
        self._update_history_actions()

    def _on_history_double_clicked(self, row: int, _col: int = 0) -> None:
        if 0 <= row < len(self._history_rows):
            self._history_row = self._history_rows[row]
            self._on_redial_clicked()

    def _on_redial_clicked(self, *_args) -> None:
        row = getattr(self, "_history_row", None)
        if not row:
            return
        peer = row.get("peer", "")
        if not peer:
            return
        self.tabs.setCurrentIndex(0)
        self.number_entry.setText(peer)
        self._do_call()

    def _on_open_rec_clicked(self, *_args) -> None:
        row = getattr(self, "_history_row", None)
        if not row:
            return
        rec_path = row.get("recording", "") or ""
        if rec_path and Path(rec_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(rec_path))
            return
        day = row.get("timestamp", "").split(" ")[0].replace("-", "")
        peer = row.get("peer", "")
        for p in sorted(self.recorder.out_dir.glob(f"{day}-*.wav")):
            if peer and peer in p.name:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
                return
        self._log(tr("recording for this call not found"))

    # ---------- журнал и меню ----------

    def _ensure_log_window(self) -> LogWindow:
        if getattr(self, "_log_win", None) is None:
            log_path = (real_home() / ".local" / "share" / "siphone"
                        / "eventlog.txt")
            self._log_win = LogWindow(log_path, self)
        return self._log_win

    def _show_log_window(self) -> None:
        win = self._ensure_log_window()
        win.show()
        win.raise_()
        win.activateWindow()

    def _show_about(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(tr("About Siphon"))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(tr("about_html"))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
        box.deleteLater()

    def _fill_audio_combo(self, combo: QComboBox,
                          devices: list[tuple[str, str]],
                          current: str) -> None:
        current = current or audio_devices.DEFAULT_AUDIO
        options: list[tuple[str, str]] = [
            (audio_devices.DEFAULT_AUDIO, tr("System default (ALSA)")),
            ("pulse,", tr("System default (PipeWire/Pulse)")),
        ]
        options.extend(devices)
        values = {v for v, _ in options}
        if current not in values:
            options.insert(0, (current,
                               tr("{value} (unavailable)", value=current)))
        blocked = combo.blockSignals(True)
        try:
            combo.clear()
            for value, label in options:
                combo.addItem(label, value)
                idx = combo.count() - 1
                combo.setItemData(idx, value, Qt.ItemDataRole.ToolTipRole)
            target = combo.findData(current)
            combo.setCurrentIndex(target if target >= 0 else 0)
        finally:
            combo.blockSignals(blocked)

    def _refresh_audio_combos(self, refresh: bool = False,
                              load_devices: bool = True) -> None:
        if not hasattr(self, "audio_source_combo"):
            return
        if load_devices:
            devices = audio_devices.list_devices(refresh=refresh)
        else:
            devices = {"sources": [], "sinks": []}
        cur_src = (self.audio_source_combo.currentData()
                   if self.audio_source_combo.count()
                   else self.settings.data.get("audio_source"))
        cur_play = (self.audio_player_combo.currentData()
                    if self.audio_player_combo.count()
                    else self.settings.data.get("audio_player"))
        self._fill_audio_combo(
            self.audio_source_combo, devices.get("sources", []),
            str(cur_src or audio_devices.DEFAULT_AUDIO))
        self._fill_audio_combo(
            self.audio_player_combo, devices.get("sinks", []),
            str(cur_play or audio_devices.DEFAULT_AUDIO))

    def _account_dialog_dirty(self) -> bool:
        """Есть ли в форме настроек несохранённые изменения."""
        d = self.settings.data
        for key, entry in getattr(self, "entries", {}).items():
            cur = entry.text()
            if key != "password":
                cur = cur.strip()
            if cur != str(d.get(key, "")):
                return True
        combos = (
            ("transport", getattr(self, "transport_combo", None)),
            ("answermode", getattr(self, "answermode_combo", None)),
            ("audio_source", getattr(self, "audio_source_combo", None)),
            ("audio_player", getattr(self, "audio_player_combo", None)),
            ("language", getattr(self, "language_combo", None)),
        )
        for key, combo in combos:
            if combo is None:
                continue
            cur = combo.currentData()
            if str(cur or "") != str(d.get(key, "") or ""):
                return True
        return False

    def _account_dialog_can_close(self) -> bool:
        if not self._account_dialog_dirty():
            return True
        return self._confirm(
            tr("Unsaved changes"),
            tr("Close settings without saving?"),
        )

    def _show_account_window(self) -> None:
        self._refresh_audio_combos(refresh=True)
        self._account_win.show()
        self._account_win.raise_()
        self._account_win.activateWindow()

    def _build_main_menu(self) -> QMenu:
        """Меню дополнительных действий.

        Настройки и журнал уже доступны отдельными кнопками в шапке,
        поэтому в меню их не дублируем.
        """
        c = self._c
        menu = QMenu(self)
        act = menu.addAction(icons.icon("info", c["text"]), tr("About"))
        act.triggered.connect(lambda: self._show_about())
        menu.addSeparator()
        act = menu.addAction(icons.icon("close", c["red"]), tr("Exit"))
        act.triggered.connect(lambda: self._quit())
        return menu

    def _show_main_menu(self) -> None:
        menu = self._build_main_menu()
        menu.exec(self.menu_btn.mapToGlobal(
            QPoint(0, self.menu_btn.height() + 4)))
        menu.deleteLater()

    def _open_settings_section(self, idx: int) -> None:
        self._show_account_window()
        if idx == -1:
            self.autorec_check.setFocus()
            self._log(tr("Settings → Call recording"))
        elif idx == -2:
            self.ask_close_check.setFocus()
            self._log(tr("Settings → Interface"))
        else:
            self.entries["domain"].setFocus()

    def _log(self, text: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {text}"
        win = self._ensure_log_window()
        win.append_line(line)
        log_path = (real_home() / ".local" / "share" / "siphone"
                    / "eventlog.txt")
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                          0o600)
            try:
                os.chmod(log_path, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    # ---------- состояние вызова и действия ----------

    def _update_call_controls(self) -> None:
        c = self._c
        phase = getattr(self, "_phase", "idle")
        active = phase == "active"
        self.answer_btn.setEnabled(phase == "incoming")
        self.hangup_btn.setEnabled(phase != "idle" or bool(self._calls))
        self.hold_btn.setEnabled(active)
        self.mute_btn.setEnabled(active)
        self.transfer_btn.setEnabled(active)
        if not active:
            self._held = False
            self._muted = False
            box = getattr(self, "transfer_box", None)
            if box is not None and not box.isHidden():
                box.hide()
        if self._held:
            self.hold_btn.set_icon("play", c["amber"])
            self.hold_btn.set_accent("amber")
            self.hold_btn.setToolTip(tr("Unhold"))
        else:
            self.hold_btn.set_icon("pause", c["text"])
            self.hold_btn.set_accent(None)
            self.hold_btn.setToolTip(tr("Hold (during a call)"))
        if self._muted:
            self.mute_btn.set_icon("mic_off", c["red"])
            self.mute_btn.set_accent("red")
            self.mute_btn.setToolTip(tr("Unmute microphone"))
        else:
            self.mute_btn.set_icon("mic", c["text"])
            self.mute_btn.set_accent(None)
            self.mute_btn.setToolTip(
                tr("Mute microphone (during a call)"))

    def _reset_call_state(self) -> None:
        """Сбрасывает состояние звонка при остановке/перезапуске baresip."""
        # Сначала фиксируем запись и закрываем открытые звонки в журнале:
        # CALL_CLOSED после перезапуска уже не придёт, а раньше звонок
        # терял и путь записи, и длительность.
        recording = None
        if self.recorder.active or getattr(self.recorder, "current_path", None):
            p = self.recorder.stop()
            recording = str(p) if p else None
        self._last_recording = None
        self._calls = {}
        self.calllog.close_active(recording=recording)
        self._incoming_peer = None
        self._pending_dtmf = ""
        self._held = False
        self._muted = False
        self._set_call_phase("idle")
        self._show_call_state("")

    def _set_call_phase(self, phase: str) -> None:
        changed = phase != getattr(self, "_phase", "idle")
        self._phase = phase
        self._update_call_controls()
        if changed and hasattr(self, "tray"):
            self.tray.set_call_state(
                phase == "active",
                incoming=(phase == "incoming"),
                outgoing=(phase == "outgoing"),
                dnd=self._dnd,
            )

    def _on_key_clicked(self, ch: str) -> None:
        if self._phase == "active":
            self._send("sndcode", ch)
            self._log(tr("DTMF: {seq}", seq=ch))
        else:
            cur = self.number_entry.text()
            self.number_entry.setText(cur + ch)

    def _on_hold_clicked(self, *_args) -> None:
        if self._phase != "active":
            self._log(tr("hold is available only during a call"))
            return
        want_hold = not self._held
        if not self._send("hold" if want_hold else "resume"):
            return
        self._held = want_hold
        self._log(tr("hold enabled") if self._held else tr("hold released"))
        self._update_call_controls()

    def _on_mute_clicked(self, *_args) -> None:
        if self._phase != "active":
            self._log(tr("mute is available only during a call"))
            return
        want_mute = not self._muted
        if not self._send("mute"):
            return
        self._muted = want_mute
        self._log(tr("microphone muted") if self._muted
                  else tr("microphone unmuted"))
        self._update_call_controls()

    def _on_transfer_toggle(self, *_args) -> None:
        if self.transfer_box.isVisible():
            self.transfer_box.hide()
        else:
            self._fill_transfer_contacts()
            self.transfer_box.show()
            self.transfer_entry.setFocus()

    def _show_call_state(self, kind: str, peer: str = "") -> None:
        if not hasattr(self, "call_state"):
            return
        texts = {
            "incoming": tr("Incoming call: {peer}", peer=peer),
            "outgoing": tr("Outgoing call: {peer}", peer=peer),
            "active": tr("In call: {peer}", peer=peer),
            "transfer": tr("Transferring call: {peer}", peer=peer),
            "": "",
        }
        text = texts.get(kind, "")
        self.call_state.setText(text)
        self.call_state.setProperty("state", kind)
        repolish(self.call_state)
        self.call_state.setVisible(bool(text))

    def _set_call_state(self, text: str, style: str | None = None) -> None:
        """Совместимый алиас: text — строка, style — вид состояния."""
        self.call_state.setText(text)
        self.call_state.setProperty("state", style or "")
        repolish(self.call_state)
        self.call_state.setVisible(bool(text))

    def _on_transfer_clicked(self, *_args) -> None:
        target = self.transfer_entry.text().strip()
        if not target:
            return
        if self._phase != "active":
            self._log(tr("transfer is available only during an active call"))
            return
        if not re.match(r"^sips?:", target, flags=re.IGNORECASE):
            target = self._dial_target_for(target)
        if not self._send("transfer", target):
            return
        self._show_call_state("transfer", self._short_number(target))
        self._log(tr("transfer call to {target}", target=target))
        self.transfer_entry.setText("")
        self.transfer_box.hide()

    def _dial_target_for(self, number: str) -> str:
        if not number:
            return ""
        domain = self.settings.data["domain"].strip()
        outbound = self.settings.data.get("outbound", "").strip()
        host = domain
        if outbound.startswith("sip:") and "@" not in number:
            ob_host = outbound[4:].split(";", 1)[0].strip()
            if (domain.split(":", 1)[0] == ob_host.split(":", 1)[0]
                    and ":" in ob_host):
                host = f"{domain.split(':', 1)[0]}:{ob_host.split(':', 1)[1]}"
        if "@" in number:
            if re.match(r"^sips?:", number, flags=re.IGNORECASE):
                return number
            return f"sip:{number}"
        if "@" not in number:
            return f"sip:{number}@{host}"
        return number

    def _dial_target(self) -> str:
        raw = self.number_entry.text().strip()
        number, _, dtmf = raw.partition(",")
        self._pending_dtmf = dtmf.replace(" ", "").strip() if dtmf else ""
        return self._dial_target_for(number.strip())

    # Команды, которых нет в ctrl baresip 1.1.0 (проверено через /help
    # и исходники v1.1.0). hold/mute/resume/sndcode/transfer доступны
    # только во время активного вызова (регистрируются menu.so динамически).
    UNSUPPORTED = {"dtmf", "conf_reload", "status"}

    def _send_pending_dtmf(self) -> None:
        seq = getattr(self, "_pending_dtmf", "")
        self._pending_dtmf = ""
        if seq:
            self._send("sndcode", seq)
            self._log(tr("DTMF: {seq}", seq=seq))

    def _do_call(self) -> None:
        target = self._dial_target()
        if target:
            self._send("dial", target)

    def _auto_connect(self) -> None:
        if not self.baresip.alive:
            self.connect_btn.setEnabled(False)
            self.account_status.setText(tr("connecting…"))
            self._do_restart()

    def _on_connect_clicked(self, *_args) -> None:
        old_data = dict(self.settings.data)
        old_key = self.settings._account_key()
        old_lang = i18n.get_language()
        for k, entry in self.entries.items():
            value = entry.text()
            if k != "password":
                value = value.strip()
            self.settings.data[k] = value
        self.settings.data["transport"] = (
            self.transport_combo.currentData() or "udp")
        self.settings.data["answermode"] = (
            self.answermode_combo.currentData() or "manual")
        if hasattr(self, "audio_source_combo"):
            self.settings.data["audio_source"] = str(
                self.audio_source_combo.currentData()
                or audio_devices.DEFAULT_AUDIO)
            self.settings.data["audio_player"] = str(
                self.audio_player_combo.currentData()
                or audio_devices.DEFAULT_AUDIO)
            # звук вызова идёт на то же устройство вывода
            self.settings.data["audio_alert"] = self.settings.data["audio_player"]
        if hasattr(self, "language_combo"):
            self.settings.data["language"] = str(
                self.language_combo.currentData() or old_lang)
        try:
            regint = int(str(self.settings.data.get("regint", "120")).strip())
            self.settings.data["regint"] = str(max(0, regint))
        except (TypeError, ValueError):
            self.settings.data["regint"] = "120"
        if "regint" in self.entries:
            self.entries["regint"].setText(self.settings.data["regint"])
        # Пустой аккаунт write_accounts молча пропускает, и baresip
        # оставался бы без учётки («waiting for registration» вечно).
        # Не сохраняем и не перезапускаемся без логина/домена.
        if (not self.settings.data.get("user", "").strip()
                or not self.settings.data.get("domain", "").strip()):
            self.account_status.setText(tr("enter login and domain"))
            self._log(tr("enter login and domain"))
            return
        new_lang = self.settings.data.get("language") or old_lang
        self.settings.save()
        self._remember_account()
        new_key = self.settings._account_key()
        if self.settings.keyring_ok and old_key != new_key:
            # Пароль храним per-аккаунт, а `_remember_account` оставляет
            # старый аккаунт в списке. Удалять его credentials можно
            # только если аккаунта действительно не стало, иначе при
            # возврате к старому аккаунту (мультиаккаунт) пароль стёрт.
            old_user = old_key.split("@", 1)[0]
            listed = {u for u, _ in self._accounts()}
            if old_user and old_user not in listed:
                credentials.delete_password(old_key)

        reconnect_keys = (
            "domain", "user", "password", "display_name", "regint",
            "outbound", "transport", "answermode", "audio_source",
            "audio_player", "audio_alert",
        )
        connection_changed = any(
            old_data.get(k) != self.settings.data.get(k)
            for k in reconnect_keys
        )
        blf_changed = self._blf_enabled != self._blf_applied
        need_restart = (connection_changed or blf_changed
                        or not self.baresip.alive
                        or not self.client.connected)
        if need_restart:
            # Блокирующие stop/start уйдут в фоновый поток внутри
            # _do_restart — иначе GUI замирал бы на секунды.
            self.connect_btn.setEnabled(False)
            self.account_status.setText(tr("restarting…"))
            QTimer.singleShot(400, self._do_restart)
        if new_lang != old_lang:
            i18n.set_language(new_lang)
            QTimer.singleShot(0, self._rebuild_for_language)

    def _rebuild_for_language(self) -> None:
        """Пересобирает интерфейс после смены языка."""
        if self._closing:
            return
        old_tab = self.tabs.currentIndex() if hasattr(self, "tabs") else 0
        old_win = getattr(self, "_account_win", None)
        old_central = self.centralWidget()
        self._c = theme.colors()
        self._build_ui()
        if old_central is not None:
            old_central.hide()
            old_central.deleteLater()
        if old_win is not None:
            old_win.hide()
            old_win.deleteLater()
        self._contact_cache = []  # новая таблица контактов пустая
        self.autorec_check.blockSignals(True)
        self.autorec_check.setChecked(self._auto_record)
        self.autorec_check.blockSignals(False)
        self._refresh_contacts()
        self._load_history()
        self._set_status(tr("Online") if self._online else tr("Offline"),
                         online=self._online)
        if hasattr(self, "tabs") and 0 <= old_tab < self.tabs.count():
            self.tabs.setCurrentIndex(old_tab)
        self._update_call_controls()
        self._update_dnd_button()
        if self.recorder.active:
            self.rec_btn.set_icon("stop", self._c["amber"])
            self.rec_btn.set_accent("amber")
            self.rec_btn.setToolTip(tr("Stop recording"))
        if self._phase != "idle":
            call = next(iter(self._calls.values()), None)
            peer = (call["number"] if call else
                    self._short_number(self._incoming_peer or ""))
            self._show_call_state(self._phase, peer)
        else:
            self._show_call_state("")
        if getattr(self, "_log_win", None) is not None:
            self._log_win.setWindowTitle(tr("Log"))
        if hasattr(self, "tray"):
            self.tray.retranslate()
            self.tray.set_call_state(
                self._phase == "active",
                incoming=(self._phase == "incoming"),
                outgoing=(self._phase == "outgoing"),
                dnd=self._dnd,
            )
        # статус регистрации кэшируется уже переведённой строкой
        self.baresip._reg_cache_key = None
        self.baresip._reg_cache = None
        if self.baresip.alive:
            status = self.baresip.registration_status()
            if status:
                self.account_status.setText(status)

    def _sync_recorder_audio(self) -> None:
        if hasattr(self, "recorder"):
            self.recorder.set_audio_devices(
                self.settings.data.get("audio_source"),
                self.settings.data.get("audio_player"),
            )

    def _do_restart(self) -> None:
        """Асинхронный перезапуск baresip.

        Блокирующие client.stop()/baresip.stop()/configure()/start() и
        pactl-вызовы уходят в фоновый поток, иначе GUI замирал на ~10 с
        (join клиента до 3.5 с + wait 3 с + _kill_stale). Результат
        приходит через _bridge.restart_done в GUI-поток.
        """
        if self._restarting:
            # Перезапуск уже идёт: запомним, что нужен ещё один круг
            # (например, пользователь успел сохранить новые настройки).
            self._restart_pending = True
            return
        self._restarting = True
        self.connect_btn.setEnabled(False)
        self.account_status.setText(tr("restarting…"))
        # Состояние звонка и запись трогают Qt-виджеты — только GUI-поток.
        self._reset_call_state()
        threading.Thread(target=self._restart_worker,
                         name="siphon-restart", daemon=True).start()

    def _restart_worker(self) -> None:
        ok, err = True, ""
        try:
            self.client.stop()
            self.baresip.stop()
            self.baresip.configure(self.settings, blf=self._blf_enabled)
            self._sync_recorder_audio()
            self.baresip.start()
            self._blf_applied = self._blf_enabled
            self.client = CtrlClient(port=CTRL_PORT,
                                     on_event=self._on_event,
                                     on_response=self._on_response)
            self.client.start()
        except OSError as exc:
            ok, err = False, str(exc)
        except Exception as exc:  # noqa: BLE001 — поток не должен падать молча
            ok, err = False, str(exc)
        try:
            self._bridge.restart_done.emit(ok, err)
        except RuntimeError:
            pass  # окно уже закрыто/удалено

    def _handle_restart_done(self, ok: bool, err: str) -> None:
        self._restarting = False
        if self._closing:
            return
        if not ok:
            self.connect_btn.setEnabled(True)
            self.account_status.setText(
                tr("baresip not found or failed to start"))
            self._log(tr("baresip start error: {exc}", exc=err))
            self._status_manual = False
            self._set_status(tr("Offline"), online=False)
        else:
            self._dnd_synced = False
            self.connect_btn.setEnabled(True)
            self.account_status.setText(
                tr("starting, waiting for registration…"))
            pid = self.baresip.proc.pid if self.baresip.proc else "?"
            self._log(tr("baresip started, pid={pid}", pid=pid))
            QTimer.singleShot(1000, self._check_baresip_alive)
        if self._restart_pending:
            self._restart_pending = False
            self._do_restart()

    def _check_baresip_alive(self) -> None:
        if not self.baresip.alive:
            self.account_status.setText(tr("baresip failed to start"))
            self._log(tr("baresip exited immediately after start: port busy or config error (see baresip.log)"))

    def _send(self, command: str, params: str | None = None) -> bool:
        """Отправляет команду; True если ушла, False при CtrlError.

        Вызывающий код должен менять UI-состояние только по True, иначе
        при обрыве ctrl-соединения hold/mute/transfer рисуют состояние,
        которого на backend'е нет.
        """
        try:
            self.client.send(command, params)
            return True
        except CtrlError as exc:
            self._log(tr("error sending {command}: {exc}",
                         command=command, exc=exc))
            return False

    # ---------- события/ответы от baresip ----------

    def _on_response(self, msg: dict) -> None:
        self._bridge.response.emit(msg)

    def _handle_response(self, msg: dict) -> bool:
        if not msg.get("ok"):
            self._log(tr("error: {data}",
                         data=str(msg.get("data", ""))[:200]))
            return False
        data = msg.get("data") or ""
        if isinstance(data, str) and (
                "--- Active calls" in data or "--- No active calls" in data):
            self._apply_calls(self._parse_calls(data))
        elif isinstance(data, str) and "--- Contacts" in data:
            # Ответ — полный снимок списка контактов, поэтому заменяем
            # карту, а не подмешиваем: исчезнувшие URI не должны залипать.
            self._presence = parse_contacts_response(data)
            self._refresh_contacts()
        return False

    def _phase_from_calls(self) -> str:
        if not self._calls:
            return "idle"
        states = {c["state"].upper() for c in self._calls.values()}
        if "ESTABLISHED" in states:
            return "active"
        if "INCOMING" in states:
            return "incoming"
        return "outgoing"

    def _apply_calls(self, calls: list[tuple[str, str, str]]) -> None:
        self._calls = {
            cid: {"uri": uri, "state": state,
                  "number": self._short_number(uri)}
            for cid, uri, state in calls
        }
        self._set_call_phase(self._phase_from_calls())

    @staticmethod
    def _short_number(uri: str) -> str:
        s = re.sub(r"^sips?:", "", uri or "", flags=re.IGNORECASE)
        s = s.split(";", 1)[0].split("?", 1)[0]
        return s.split("@", 1)[0] if "@" in s else s

    def _on_event(self, msg: dict) -> None:
        self._bridge.event.emit(msg)

    def _handle_event(self, msg: dict) -> bool:
        etype = msg.get("type", "")
        if etype != "CALL_RTCP":
            self._log(tr("event {etype}", etype=etype))

        recording = None
        if etype in ("CALL_ESTABLISHED", "CALL_ANSWERED"):
            if self._auto_record and not self.recorder.active:
                peer = self._short_number(msg.get("peeruri", "call"))
                self.recorder.start(peer)
            self._send_pending_dtmf()
            self._last_recording = None
        elif etype == "CALL_INCOMING":
            self._incoming_peer = msg.get("peeruri")
            self._last_recording = None
        elif etype == "CALL_CLOSED":
            if self.recorder.active or getattr(
                    self.recorder, "current_path", None):
                p = self.recorder.stop()
                self._last_recording = str(p) if p else None
            recording = self._last_recording
            self._last_recording = None

        if (msg.get("class") == "call" and etype in (
                "CALL_INCOMING", "CALL_OUTGOING", "CALL_RINGING",
                "CALL_PROGRESS", "CALL_ESTABLISHED", "CALL_ANSWERED",
                "CALL_CLOSED")):
            try:
                self.calllog.on_event(msg, recording)
                self._load_history()
            except OSError as exc:
                # Сбой записи CSV (диск полон/права) не должен ломать
                # обработку события звонка и обновление UI.
                self._log(tr("error writing call history: {exc}", exc=exc))

        peer = self._short_number(msg.get("peeruri", ""))
        if etype == "CALL_INCOMING":
            self._incoming_peer = msg.get("peeruri")
            self._set_call_phase("incoming")
            self._log(tr("incoming call: {peer}", peer=peer))
            self._show_call_state("incoming", peer)
            # Если окно было свёрнуто в трей/свёрнуто — показываем его,
            # чтобы пользователь увидел входящий вызов.
            if self.isHidden() or self.isMinimized():
                self._show_window()
        elif etype == "CALL_OUTGOING":
            self._set_call_phase("outgoing")
            self._log(tr("outgoing call: {peer}", peer=peer))
            self._show_call_state("outgoing", peer)
        elif etype in ("CALL_RINGING", "CALL_PROGRESS"):
            if self._incoming_peer is not None:
                self._set_call_phase("incoming")
                self._show_call_state("incoming", peer)
            else:
                self._set_call_phase("outgoing")
                self._show_call_state("outgoing", peer)
        elif etype in ("CALL_ESTABLISHED", "CALL_ANSWERED"):
            self._set_call_phase("active")
            self._show_call_state("active", peer)
        elif etype == "CALL_CLOSED":
            self._calls.pop(msg.get("id"), None)
            phase = self._phase_from_calls()
            if phase != "incoming":
                self._incoming_peer = None
            if phase == "idle":
                self._held = False
                self._muted = False
            self._set_call_phase(phase)
            if phase == "idle":
                self._pending_dtmf = ""
                self._show_call_state("", "")
            else:
                call = next(iter(self._calls.values()))
                self._show_call_state(phase, call["number"])
            self._log(tr("call ended"))
        elif etype == "TRANSFER":
            param = msg.get("param", "")
            self._log(tr("transfer call: {peer}", peer=peer or param))
            self._show_call_state("transfer", peer or str(param))
        elif etype == "TRANSFER_FAILED":
            self._log(tr("transfer failed: {param}",
                         param=msg.get("param", "")))
            if self._phase == "active":
                self._show_call_state("active", peer)
        elif etype in ("REGISTER_OK", "FALLBACK_OK"):
            if not self._status_manual:
                self._set_status(tr("Online"), online=True)
            if not self.account_status.text().startswith(tr("registered")):
                self.account_status.setText(
                    tr("registered") + " (" + str(msg.get("param", "")) + ")")
        elif etype in ("REGISTER_FAIL", "FALLBACK_FAIL"):
            param = str(msg.get("param", ""))
            self._status_manual = False
            self._set_status(tr("Offline"), online=False)
            self.account_status.setText(
                tr("registration error: {param}", param=param))
            self._log(tr("registration error: {param}", param=param))

        if etype in (
            "CALL_INCOMING", "CALL_OUTGOING", "CALL_RINGING",
            "CALL_PROGRESS", "CALL_ESTABLISHED", "CALL_ANSWERED",
            "CALL_CLOSED", "TRANSFER", "TRANSFER_FAILED",
        ):
            self._refresh_calls()
        return False

    def _on_rec_state(self, active: bool, text: str) -> None:
        self._bridge.rec_state.emit(active, text)

    def _handle_rec_state(self, active: bool, text: str) -> bool:
        c = self._c
        if active:
            self.rec_btn.set_icon("stop", c["amber"])
            self.rec_btn.set_accent("amber")
        else:
            self.rec_btn.set_icon("record", c["amber"])
            self.rec_btn.set_accent(None)
        self.rec_btn.setToolTip(
            tr("Stop recording") if active else tr("Record call"))
        if hasattr(self, "tray"):
            self.tray.set_tooltip(f"{APP_NAME} — {text}")
            if not active:
                # возвращаем в трей актуальный статус звонка вместо
                # сообщения о сохранении записи
                self.tray.set_call_state(
                    self._phase == "active",
                    incoming=(self._phase == "incoming"),
                    outgoing=(self._phase == "outgoing"),
                    dnd=self._dnd,
                )
        self._log(text)
        return False

    def _toggle_dnd(self, *_args) -> None:
        self._dnd = not self._dnd
        self.settings.data["dnd"] = "true" if self._dnd else "false"
        self.settings.save()
        if self.client.connected:
            self._send("dnd", self.settings.data["dnd"])
            self._dnd_synced = True
        else:
            self._dnd_synced = False
            self._log(tr("DND saved, but baresip is not connected"))
        self._update_dnd_button()
        if hasattr(self, "tray"):
            self.tray.set_call_state(
                self._phase == "active",
                incoming=(self._phase == "incoming"),
                outgoing=(self._phase == "outgoing"),
                dnd=self._dnd,
            )
        self._log(tr("DND: on") if self._dnd else tr("DND: off"))

    def _update_dnd_button(self) -> None:
        c = self._c
        if not hasattr(self, "dnd_btn"):
            return
        self.dnd_btn.set_checked_silent(self._dnd)
        if self._dnd:
            self.dnd_btn.set_icon("dnd", c["red"])
            self.dnd_btn.set_accent("red")
            self.dnd_btn.setToolTip(tr("Do not disturb: on"))
        else:
            self.dnd_btn.set_icon("dnd", c["text"])
            self.dnd_btn.set_accent(None)
            self.dnd_btn.setToolTip(tr("Do not disturb"))

    def _toggle_record(self) -> None:
        if self.recorder.active:
            self.recorder.stop()
        else:
            self.recorder.start("manual")

    # ---------- окно, закрытие, таймер ----------

    def _minimize_window(self) -> None:
        if self.tray.available():
            self.hide()
        else:
            self.showMinimized()

    def _maximize_window(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _close_window(self) -> None:
        self.close()

    def _show_window(self) -> None:
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_autostart_toggled(self, checked: bool) -> None:
        ok = enable_autostart(bool(checked))
        self._log(tr("autostart: on") if ok else tr("autostart: off"))

    def _on_ask_close_toggled(self, checked: bool) -> None:
        if getattr(self, "_suppress_ask_close", False):
            return
        if checked:
            self.settings.data["close_action"] = "ask"
        elif self.settings.data.get("close_action") == "ask":
            self.settings.data["close_action"] = (
                "tray" if self.tray.available() else "quit")
        self.settings.save()

    def _on_delete_event(self, _win=None, _event=None) -> bool:
        """True — событие обработано (окно скрыто/показан вопрос),
        False — программу нужно закрыть."""
        if getattr(self, "_closing", False):
            return False
        action = self.settings.data.get("close_action", "ask")
        if action == "quit" or not self.tray.available():
            return False
        if action == "tray":
            self.hide()
            return True
        self._show_close_dialog()
        return True

    def _show_close_dialog(self) -> None:
        if self._close_dialog is not None:
            self._close_dialog.raise_()
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("Close window"))
        box.setText(tr("What should happen when the window is closed?"))
        box.setInformativeText(tr("Next time the window will behave this way."))
        btn_cancel = box.addButton(tr("Cancel"),
                                   QMessageBox.ButtonRole.RejectRole)
        btn_quit = box.addButton(
            tr("Quit application"), QMessageBox.ButtonRole.DestructiveRole)
        btn_tray = box.addButton(
            tr("Minimize to tray"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(btn_tray)
        box.setEscapeButton(btn_cancel)

        def on_finished(_result: int) -> None:
            clicked = box.clickedButton()
            self._close_dialog = None
            box.deleteLater()
            if clicked is btn_tray:
                self.settings.data["close_action"] = "tray"
                self.settings.save()
                self._suppress_ask_close = True
                self.ask_close_check.setChecked(False)
                self._suppress_ask_close = False
                if self.tray.available():
                    self.hide()
                else:
                    self.showMinimized()
            elif clicked is btn_quit:
                self.settings.data["close_action"] = "quit"
                self.settings.save()
                self._suppress_ask_close = True
                self.ask_close_check.setChecked(False)
                self._suppress_ask_close = False
                self._quit()

        box.finished.connect(on_finished)
        self._close_dialog = box
        box.open()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing or not self._on_delete_event(self, event):
            event.accept()
            self._cleanup()
            if not self._closing:
                app = QApplication.instance()
                if app is not None:
                    app.quit()
        else:
            event.ignore()

    def _quit(self) -> None:
        self._closing = True
        self.close()
        self._cleanup()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _cleanup(self) -> None:
        if getattr(self, "_cleaned", False):
            return
        self._cleaned = True
        timer = getattr(self, "_timer", None)
        if timer is not None:
            timer.stop()
        # Очистка записи не должна ронять shutsown: если recorder.cleanup()
        # бросит OSError (гонка path.stat()), client/baresip всё равно
        # должны остановиться, иначе осиротевший baresip держит порт,
        # а повторная очистка уже блокируется флагом _cleaned.
        try:
            self.recorder.cleanup()
        except Exception:
            pass
        if hasattr(self, "tray"):
            self.tray.set_visible(False)
        log_win = getattr(self, "_log_win", None)
        if log_win is not None:
            log_win.hide()
        account_win = getattr(self, "_account_win", None)
        if account_win is not None:
            account_win.hide()
        close_dialog = getattr(self, "_close_dialog", None)
        if close_dialog is not None:
            try:
                close_dialog.close()
            except Exception:
                pass
            self._close_dialog = None
        try:
            self.client.stop()
        except Exception:
            pass
        try:
            self.baresip.stop()
        except Exception:
            pass

    def _on_destroy(self, *_args) -> None:
        self._cleanup()

    def _tick(self) -> bool:
        self._tick_count += 1
        if self._restarting:
            # Идёт перезапуск baresip в фоновом потоке — не перетираем
            # статус «restarting…» и не шлём команды в полуживой клиент.
            return True
        if self.baresip.alive:
            status = self.baresip.registration_status()
            if status:
                if status != self.account_status.text():
                    self.account_status.setText(status)
                    self._log(tr("registration: {status}", status=status))
                if status.startswith(tr("registration error")):
                    self._status_manual = False
                    self._set_status(tr("Offline"), online=False)
                elif (status.startswith(tr("registered"))
                      and not self._status_manual):
                    self._set_status(tr("Online"), online=True)
            elif not self.client.connected:
                self.account_status.setText(tr("waiting for baresip…"))
        else:
            if not self._status_manual:
                self._set_status(tr("Offline"), online=False)
        if self.client.connected:
            if not self._dnd_synced:
                # применяем сохранённый DND, как только ctrl-соединение готово
                self._send("dnd", self.settings.data.get("dnd", "false"))
                self._dnd_synced = True
        else:
            self._dnd_synced = False
        if self.client.connected:
            self._refresh_calls()
            if self._blf_enabled and self._tick_count % 4 == 0:
                self._send("contacts")
        return True

    def _refresh_calls(self) -> None:
        self._send("listcalls")

    _CALL_RE = re.compile(
        r"^\s*[>*]?\s*\[line\s+\d+,\s+id\s+(?P<cid>[0-9a-zA-Z._-]+)\]\s+"
        r"(?P<dur>\S+)\s+(?P<state>[A-Z_]+)\s+"
        r"(?:\(on hold\)\s+)?(?P<uri>\S+)\s*$"
    )

    @classmethod
    def _parse_calls(cls, data: str) -> list[tuple[str, str, str]]:
        """Разбирает текстовую таблицу ответа listcalls."""
        result: list[tuple[str, str, str]] = []
        for line in data.splitlines():
            m = cls._CALL_RE.match(line)
            if m:
                result.append((m.group("cid"), m.group("uri"),
                               m.group("state")))
        return result

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_F2:
            self._send("accept")
            event.accept()
            return
        if key == Qt.Key.Key_F4:
            self._send("hangupall")
            event.accept()
            return
        if (key == Qt.Key.Key_Escape
                and getattr(self, "transfer_box", None) is not None
                and self.transfer_box.isVisible()):
            self.transfer_box.hide()
            event.accept()
            return
        super().keyPressEvent(event)


def acquire_single_instance() -> int | None:
    """Берёт неблокирующую блокировку, чтобы не запускать два Siphon.

    flock снимается ядром автоматически при завершении процесса,
    поэтому «вечных» stale-lock файлов не бывает.
    """
    try:
        import fcntl
    except ImportError:
        return -1  # не Linux — не мешаем запуску
    lock_dir = real_home() / ".cache" / "siphone"
    try:
        lock_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(lock_dir / "app.lock",
                     os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return -1
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("siphon")
    theme.apply_theme(app)
    app.setWindowIcon(icons.app_icon())

    lock_fd = acquire_single_instance()
    if lock_fd is None:
        i18n.set_language(i18n.detect_language())
        box = QMessageBox(None)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(APP_NAME)
        box.setText(tr("Siphon is already running"))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
        box.deleteLater()
        return 0

    try:
        win = MainWindow()
        app.aboutToQuit.connect(win._cleanup)

        def _on_signal(_signum, _frame) -> None:
            QTimer.singleShot(0, win._quit)

        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(sig, _on_signal)
            except (ValueError, OSError):
                pass

        start_minimized = "/minimized" in sys.argv
        if not start_minimized or not win.tray.available():
            win.show()

        if win.settings.data.get("user") and win.settings.data.get("domain"):
            QTimer.singleShot(300, win._auto_connect)
        return app.exec()
    finally:
        if lock_fd is not None and lock_fd >= 0:
            try:
                os.close(lock_fd)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
