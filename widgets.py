"""Небольшие общие виджеты Siphon."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import icons
import theme
from i18n import tr


def repolish(widget: QWidget) -> None:
    """Переприменяет QSS после изменения динамического свойства."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class IconButton(QToolButton):
    """Круглая кнопка только с иконкой (без текста)."""

    def __init__(
        self,
        icon_name: str,
        tooltip: str,
        *,
        color: str | None = None,
        size: str = "md",
        accent: str | None = None,
        checkable: bool = False,
        callback=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        c = theme.colors()
        self._icon_name = icon_name
        self._color = color or c["text"]
        self._size = size
        self.setProperty("btnSize", size)
        self.setProperty("accent", accent or "none")
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        icon_px = 22 if size == "lg" else 18 if size == "md" else 15
        self.setIconSize(QSize(icon_px, icon_px))
        self.setCheckable(checkable)
        self.setIcon(icons.icon(icon_name, self._color))
        self._callback = callback
        if callback is not None:
            self.clicked.connect(lambda _checked=False: callback())

    def set_icon(self, name: str, color: str | None = None) -> None:
        self._icon_name = name
        if color is not None:
            self._color = color
        self.setIcon(icons.icon(name, self._color))

    def set_accent(self, accent: str | None) -> None:
        value = accent or "none"
        if self.property("accent") != value:
            self.setProperty("accent", value)
            repolish(self)

    def set_checked_silent(self, checked: bool) -> None:
        blocked = self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(blocked)


class StatusDot(QWidget):
    """Цветной индикатор подключения (зелёный/красный)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._online = False
        self.setFixedSize(14, 14)

    def set_online(self, online: bool) -> None:
        online = bool(online)
        if online != self._online:
            self._online = online
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        c = theme.colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(c["green"] if self._online else c["red"])
        cx, cy = self.width() / 2, self.height() / 2
        painter.setPen(Qt.PenStyle.NoPen)
        # лёгкий ореол
        halo = QColor(color)
        halo.setAlpha(55)
        painter.setBrush(halo)
        painter.drawEllipse(int(cx - 7), int(cy - 7), 14, 14)
        painter.setBrush(color)
        painter.drawEllipse(int(cx - 4), int(cy - 4), 8, 8)
        painter.end()


class LogWindow(QDialog):
    """Окно журнала событий; закрытие прячет окно, не удаляя его."""

    def __init__(self, log_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Log"))
        self.resize(720, 460)
        self._path = log_path
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.log_view.setMaximumBlockCount(8000)
        layout.addWidget(self.log_view)
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                # Читаем только хвост файла: лог может быть большим, а в
                # окне всё равно ограниченное число блоков.
                max_bytes = 262144
                size = self._path.stat().st_size
                with self._path.open("rb") as fh:
                    if size > max_bytes:
                        fh.seek(size - max_bytes)
                    raw = fh.read()
                text = raw.decode("utf-8", errors="replace")
                if size > max_bytes and "\n" in text:
                    # начало могло обрезаться посреди строки
                    text = text.split("\n", 1)[1]
                self.log_view.setPlainText(
                    text.replace("\x00", "").rstrip("\n"))
                bar = self.log_view.verticalScrollBar()
                bar.setValue(bar.maximum())
            except OSError:
                pass

    def append_line(self, line: str) -> None:
        self.log_view.appendPlainText(line.replace("\x00", "").rstrip("\n"))
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.hide()


class ConfirmCloseDialog(QDialog):
    """QDialog с подтверждением закрытия (например, несохранённые изменения).

    Спрашивает подтверждение и при закрытии крестиком, и по Escape.
    """

    def __init__(self, parent: QWidget | None = None, *,
                 confirm_close=None) -> None:
        super().__init__(parent)
        self._confirm_close = confirm_close

    def _allowed(self) -> bool:
        if self._confirm_close is None:
            return True
        try:
            return bool(self._confirm_close())
        except Exception:
            return True

    def reject(self) -> None:
        if self._allowed():
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        # У QDialog closeEvent сводится к reject() — проводим через него,
        # чтобы крестик окна тоже спрашивал подтверждение.
        event.ignore()
        self.reject()


class ContactDialog(QDialog):
    """Диалог добавления/редактирования контакта."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title: str | None = None,
        name: str = "",
        number: str = "",
        presence: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title or tr("Contact"))
        self.setModal(True)
        self.setMinimumWidth(320)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)
        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText(tr("Name"))
        self.number_edit = QLineEdit(number)
        self.number_edit.setPlaceholderText(tr("Number or SIP address"))
        form.addRow(tr("Name"), self.name_edit)
        form.addRow(tr("Number"), self.number_edit)
        root.addLayout(form)

        self.presence_check = QCheckBox(tr("Show status (BLF)"))
        self.presence_check.setChecked(bool(presence))
        root.addWidget(self.presence_check)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        ok = QPushButton(tr("Save"))
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        root.addLayout(row)
        self.number_edit.setFocus()

    def values(self) -> tuple[str, str, bool]:
        return (
            self.name_edit.text().strip(),
            self.number_edit.text().strip(),
            self.presence_check.isChecked(),
        )
