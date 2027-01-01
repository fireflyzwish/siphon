"""Тема оформления Siphon для PyQt6 (Fusion + собственный QSS)."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

ASSETS_DIR = Path(__file__).resolve().parent

DARK = {
    "bg": "#12151a",
    "panel": "#181c22",
    "panel2": "#20252d",
    "hover": "#2a303a",
    "border": "#303744",
    "text": "#e7ebf2",
    "muted": "#98a2b3",
    "accent": "#4f8cff",
    "accent_soft": "#1d2b47",
    "green": "#22c55e",
    "green_soft": "#173225",
    "green_border": "#1f6b3a",
    "red": "#ef4444",
    "red_soft": "#3a1d1f",
    "red_border": "#7f2a2d",
    "amber": "#f59e0b",
    "amber_soft": "#3a2c14",
    "amber_border": "#7a561a",
    "blue": "#3b82f6",
    "blue_soft": "#1b2b46",
    "blue_border": "#2a4d7a",
    "input": "#14181e",
    "selection": "#2f5fa8",
    "row": "#15191f",
}

_current: dict[str, str] | None = None


def colors() -> dict[str, str]:
    """Текущая палитра (по умолчанию тёмная)."""
    return _current if _current is not None else DARK


def current() -> dict[str, str] | None:
    return _current


def _build_qss(c: dict[str, str]) -> str:
    chevron = (ASSETS_DIR / "chevron-light.svg").as_posix()
    check = (ASSETS_DIR / "check.svg").as_posix()
    return f"""
* {{
    font-family: "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {c['bg']};
    color: {c['text']};
}}
QWidget#central {{
    background: {c['bg']};
}}
QLabel {{
    color: {c['text']};
    background: transparent;
}}
QLabel#appTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {c['text']};
}}
QLabel#mutedLabel {{
    color: {c['muted']};
    font-size: 12px;
}}
QLabel#emptyLabel {{
    color: {c['muted']};
    font-size: 13px;
    padding: 24px;
}}
QLabel#sectionTitle {{
    color: {c['muted']};
    font-size: 11px;
    font-weight: 700;
}}
QLabel#callState {{
    background: {c['panel2']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 8px 10px;
    font-weight: 600;
    color: {c['text']};
}}
QLabel#callState[state="incoming"] {{
    background: {c['blue_soft']};
    border-color: {c['blue_border']};
    color: {c['blue']};
}}
QLabel#callState[state="outgoing"] {{
    background: {c['amber_soft']};
    border-color: {c['amber_border']};
    color: {c['amber']};
}}
QLabel#callState[state="active"] {{
    background: {c['green_soft']};
    border-color: {c['green_border']};
    color: {c['green']};
}}
QLabel#callState[state="transfer"] {{
    background: {c['amber_soft']};
    border-color: {c['amber_border']};
    color: {c['amber']};
}}

QTabWidget::pane {{
    border: none;
    background: transparent;
    top: 2px;
}}
QTabBar {{
    outline: none;
    background: transparent;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['muted']};
    padding: 6px 9px;
    margin: 2px 1px 4px 1px;
    border-radius: 9px;
    font-weight: 600;
}}
QTabBar::tab:focus {{
    outline: none;
}}
QTabBar::tab:hover {{
    color: {c['text']};
    background: {c['panel2']};
}}
QTabBar::tab:selected {{
    color: {c['text']};
    background: {c['panel2']};
    border: 1px solid {c['border']};
}}

QLineEdit, QComboBox {{
    background: {c['input']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 7px 10px;
    selection-background-color: {c['selection']};
    selection-color: {c['text']};
}}
QLineEdit:focus, QComboBox:focus {{
    border-color: {c['accent']};
}}
QLineEdit:disabled, QComboBox:disabled {{
    color: {c['muted']};
    background: {c['panel']};
}}
QLineEdit#dialEntry {{
    font-size: 16px;
    font-weight: 600;
    padding: 9px 12px;
}}
QComboBox {{
    padding-right: 24px;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 22px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{chevron}");
    width: 12px;
    height: 12px;
}}
QComboBox::down-arrow:disabled {{
    opacity: 0.5;
}}
QComboBox QAbstractItemView {{
    background: {c['panel']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
    outline: 0;
    padding: 3px;
}}

QPushButton {{
    background: {c['panel2']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 8px 12px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {c['hover']};
}}
QPushButton:pressed {{
    background: {c['border']};
}}
QPushButton:disabled {{
    color: {c['muted']};
    background: {c['panel']};
    border-color: {c['border']};
}}
QPushButton#primary {{
    background: {c['accent']};
    border-color: {c['accent']};
    color: #ffffff;
}}
QPushButton#primary:hover {{
    background: {c['blue']};
}}
QPushButton#danger {{
    background: {c['red_soft']};
    border-color: {c['red_border']};
    color: {c['red']};
}}
QPushButton#danger:hover {{
    background: {c['red_border']};
    color: #ffffff;
}}
QPushButton#keypadButton {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    font-size: 17px;
    font-weight: 600;
    padding: 0px;
    min-height: 38px;
}}
QPushButton#keypadButton:hover {{
    background: {c['panel2']};
    border-color: {c['accent']};
}}
QPushButton#keypadButton:pressed {{
    background: {c['accent_soft']};
}}

QToolButton {{
    background: {c['panel2']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 20px;
    padding: 0px;
}}
QToolButton:hover {{
    background: {c['hover']};
    border-color: {c['muted']};
}}
QToolButton:pressed {{
    background: {c['border']};
}}
QToolButton:disabled {{
    background: {c['panel']};
    border-color: {c['border']};
}}
QToolButton[btnSize="lg"] {{
    min-width: 48px;
    min-height: 48px;
    max-width: 48px;
    max-height: 48px;
    border-radius: 24px;
}}
QToolButton[btnSize="md"] {{
    min-width: 38px;
    min-height: 38px;
    max-width: 38px;
    max-height: 38px;
    border-radius: 19px;
}}
QToolButton[btnSize="sm"] {{
    min-width: 30px;
    min-height: 30px;
    max-width: 30px;
    max-height: 30px;
    border-radius: 15px;
}}
QToolButton[accent="green"] {{
    background: {c['green_soft']};
    border-color: {c['green_border']};
}}
QToolButton[accent="green"]:hover {{
    background: {c['green_border']};
}}
QToolButton[accent="red"] {{
    background: {c['red_soft']};
    border-color: {c['red_border']};
}}
QToolButton[accent="red"]:hover {{
    background: {c['red_border']};
}}
QToolButton[accent="blue"] {{
    background: {c['blue_soft']};
    border-color: {c['blue_border']};
}}
QToolButton[accent="blue"]:hover {{
    background: {c['blue_border']};
}}
QToolButton[accent="amber"] {{
    background: {c['amber_soft']};
    border-color: {c['amber_border']};
}}
QToolButton[accent="amber"]:hover {{
    background: {c['amber_border']};
}}
QToolButton:disabled {{
    background: {c['panel']};
    border-color: {c['border']};
}}
QToolButton[accent="red"]:disabled,
QToolButton[accent="green"]:disabled,
QToolButton[accent="blue"]:disabled,
QToolButton[accent="amber"]:disabled {{
    background: {c['panel']};
    border-color: {c['border']};
}}

QCheckBox {{
    color: {c['text']};
    spacing: 7px;
    background: transparent;
}}
QCheckBox:disabled {{
    color: {c['muted']};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {c['border']};
    background: {c['input']};
}}
QCheckBox::indicator:hover {{
    border-color: {c['accent']};
}}
QCheckBox::indicator:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    image: url("{check}");
}}
QCheckBox::indicator:disabled {{
    background: {c['panel']};
    border-color: {c['border']};
}}

QFrame#card, QFrame#transferBox {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#statusBar {{
    background: transparent;
}}
QFrame#divider {{
    background: {c['border']};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QTableView {{
    background: {c['panel']};
    alternate-background-color: {c['row']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    gridline-color: transparent;
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
    outline: 0;
    font-size: 12px;
}}
QTableView::item {{
    padding: 4px 2px;
    border: none;
}}
QTableView::item:hover {{
    background: {c['hover']};
}}
QTableView::item:selected {{
    background: {c['accent_soft']};
    color: {c['text']};
}}
QHeaderView {{
    background: transparent;
}}
QHeaderView::section {{
    background: {c['panel']};
    color: {c['muted']};
    border: none;
    border-bottom: 1px solid {c['border']};
    padding: 5px 4px;
    font-size: 11px;
    font-weight: 700;
}}
QTableCornerButton::section {{
    background: {c['panel']};
    border: none;
}}

QMenu {{
    background: {c['panel']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 18px 6px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c['hover']};
}}
QMenu::item:disabled {{
    color: {c['muted']};
}}
QMenu::separator {{
    height: 1px;
    background: {c['border']};
    margin: 4px 6px;
}}

QPlainTextEdit, QTextEdit {{
    background: {c['input']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 8px;
    selection-background-color: {c['selection']};
}}
QPlainTextEdit#logView {{
    font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace;
    font-size: 12px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border']};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['muted']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c['border']};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}
QToolTip {{
    background: {c['panel2']};
    color: {c['text']};
    border: 1px solid {c['border']};
    padding: 4px 6px;
}}
QMessageBox {{
    background: {c['panel']};
}}
QMessageBox QLabel {{
    color: {c['text']};
}}
"""


def apply_theme(app: QApplication, mode: str | None = None) -> dict[str, str]:
    """Применяет единственную тёмную тему Siphon (Fusion + QSS)."""
    global _current
    try:
        app.setStyle("Fusion")
    except Exception:
        pass
    c = dict(DARK)
    _current = c

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(c["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(c["input"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(c["panel"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(c["panel2"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["panel2"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(_build_qss(c))
    return c
