"""Трей Siphon на QSystemTrayIcon (StatusNotifierItem в KDE/Wayland) и автозапуск."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

import icons
from i18n import tr
from recorder import real_home

APP_NAME = "Siphon"
DESKTOP_NAME = "siphon.desktop"
ICON_PATH = Path(__file__).resolve().parent / "siphon.svg"


def autostart_path() -> Path:
    return real_home() / ".config" / "autostart" / DESKTOP_NAME


def desktop_entry_path() -> Path:
    return Path(__file__).resolve().parent / DESKTOP_NAME


def _run_script() -> Path:
    return Path(__file__).resolve().parent / "run.sh"


def _default_desktop_entry() -> str:
    script = _run_script()
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=SIP softphone (baresip)\n"
        f'Exec="{script}" /minimized\n'
        "Terminal=false\n"
        "Categories=Network;Telephony;\n"
        f"Icon={ICON_PATH}\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def _with_minimized(content: str) -> str:
    """Гарантирует, что Exec в автозапуске запускает приложение свёрнутым в трей."""
    out: list[str] = []
    for line in content.splitlines():
        if line.startswith("Exec=") and "/minimized" not in line:
            line = line.rstrip() + " /minimized"
        out.append(line)
    text = "\n".join(out)
    if content.endswith("\n"):
        text += "\n"
    return text


def enable_autostart(enable: bool) -> bool:
    """Создаёт/удаляет .desktop в ~/.config/autostart."""
    path = autostart_path()
    if enable:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Генерируем запись заново: путь к run.sh и иконке должен
        # соответствовать текущему расположению проекта, а не старому
        # siphon.desktop с зашитым путём.
        content = _with_minimized(_default_desktop_entry())
        # Атомарная запись: уникальный tmp + replace, чтобы не оставить
        # обрезанный .desktop при сбое.
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        return path.exists()
    if path.exists():
        path.unlink()
    return False


def is_autostart_enabled() -> bool:
    path = autostart_path()
    if not path.exists():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    # Файл есть, но может быть отключён изнутри (Hidden=true или
    # X-GNOME-Autostart-enabled=false) — тогда автозапуск выключен.
    for line in text.splitlines():
        line = line.strip()
        if line == "Hidden=true" or line == "X-GNOME-Autostart-enabled=false":
            return False
    return True


def menu_items() -> list[tuple[int, str]]:
    return [
        (1, tr("Show window")),
        (2, tr("Answer call")),
        (3, tr("Hang up calls")),
        (4, tr("Call recording")),
        (5, tr("Do not disturb")),
        (6, tr("Exit")),
    ]


class Tray:
    """Иконка в системном трее (QSystemTrayIcon / StatusNotifierItem)."""

    def __init__(
        self,
        on_show,
        on_answer,
        on_hangup,
        on_toggle_rec,
        on_toggle_dnd,
        on_quit,
    ) -> None:
        self.icon = False
        self._on_show = on_show
        self._callbacks = {
            1: on_show,
            2: on_answer,
            3: on_hangup,
            4: on_toggle_rec,
            5: on_toggle_dnd,
            6: on_quit,
        }
        self._dnd = False
        self._active = False
        self._incoming = False
        self._outgoing = False
        self._status_key = "ready for calls"
        self._tray = QSystemTrayIcon(icons.app_icon())
        self._tray.setToolTip(APP_NAME)
        self._menu = QMenu()
        self._actions: dict[int, QAction] = {}
        for idx, label in menu_items():
            act = QAction(label, self._menu)
            if idx == 5:
                act.setCheckable(True)
            act.triggered.connect(
                lambda _checked=False, i=idx: self._trigger(i))
            self._menu.addAction(act)
            self._actions[idx] = act
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()
            self._visible = True
            self.icon = True
        else:
            self._visible = False

    def _trigger(self, idx: int) -> None:
        cb = self._callbacks.get(idx)
        if cb is not None:
            cb()

    def _on_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._on_show()

    def available(self) -> bool:
        """Можно ли безопасно спрятать окно в трей."""
        return bool(
            self._tray is not None
            and self._visible
            and self.icon
            and QSystemTrayIcon.isSystemTrayAvailable()
        )

    def set_call_state(
        self,
        active: bool,
        incoming: bool = False,
        dnd: bool = False,
        outgoing: bool = False,
    ) -> None:
        self._active = bool(active)
        self._incoming = bool(incoming)
        self._outgoing = bool(outgoing)
        self._dnd = bool(dnd)
        if incoming:
            variant, self._status_key = "incoming", "incoming call"
        elif outgoing:
            variant, self._status_key = "outgoing", "outgoing call"
        elif active:
            variant, self._status_key = "active", "in a call"
        elif dnd:
            variant, self._status_key = "dnd", "do not disturb"
        else:
            variant, self._status_key = "idle", "ready for calls"
        try:
            self._tray.setIcon(icons.app_icon(variant))
        except Exception:
            pass
        self._update_tooltip()
        act = self._actions.get(5)
        if act is not None:
            blocked = act.blockSignals(True)
            act.setChecked(self._dnd)
            act.blockSignals(blocked)

    def _update_tooltip(self) -> None:
        self._tray.setToolTip(f"{APP_NAME} — {tr(self._status_key)}")

    def retranslate(self) -> None:
        for idx, label in menu_items():
            act = self._actions.get(idx)
            if act is not None:
                act.setText(label)
        self._update_tooltip()

    def set_tooltip(self, text: str) -> None:
        if self._tray is not None:
            self._tray.setToolTip(text)

    def set_visible(self, visible: bool) -> None:
        if self._tray is None:
            return
        if visible and QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()
            self._visible = True
            self.icon = True
        else:
            self._tray.hide()
            self._visible = False
            self.icon = False
