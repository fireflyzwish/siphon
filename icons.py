"""Встроенные SVG-иконки Siphon.

Иконки рисуются из собственных SVG-строк и не зависят от системной темы
иконок (Adwaita/Breeze и т.п.), поэтому одинаково выглядят в любом окружении.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

APP_DIR = Path(__file__).resolve().parent
ICON_PATH = APP_DIR / "siphon.svg"

# Внутреннее содержимое SVG 24x24. Плейсхолдер {color} заменяется на цвет.
ICON_BODIES: dict[str, str] = {
    "call": (
        '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 '
        '19.5 19.5 0 0 1-6-6A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3'
        'a2 2 0 0 1 2 1.72c.12.9.35 1.78.68 2.61a2 2 0 0 1-.45 2.11L8.09 9.91'
        'a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.83.33 1.71.56 2.61.68'
        'A2 2 0 0 1 22 16.92z"/>'
    ),
    "answer": (
        '<polyline points="16 2 16 8 22 8"/>'
        '<line x1="23" y1="1" x2="16" y2="8"/>'
        '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 '
        '19.5 19.5 0 0 1-6-6A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3'
        'a2 2 0 0 1 2 1.72c.12.9.35 1.78.68 2.61a2 2 0 0 1-.45 2.11L8.09 9.91'
        'a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.83.33 1.71.56 2.61.68'
        'A2 2 0 0 1 22 16.92z"/>'
    ),
    "hangup": (
        '<path d="M10.68 13.31a16 16 0 0 0 3.41 2.6l1.27-1.27a2 2 0 0 1 '
        '2.11-.45c.83.33 1.71.56 2.61.68A2 2 0 0 1 22 16.92v3a2 2 0 0 1-2.18 2 '
        '19.79 19.79 0 0 1-8.63-3.07 19.42 19.42 0 0 1-3.33-2.67m-2.67-3.34'
        'A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72'
        'c.12.9.35 1.78.68 2.61a2 2 0 0 1-.45 2.11L8.09 9.91"/>'
        '<line x1="23" y1="1" x2="1" y2="23"/>'
    ),
    "transfer": (
        '<polyline points="19 1 23 5 19 9"/>'
        '<line x1="15" y1="5" x2="23" y2="5"/>'
        '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 '
        '19.5 19.5 0 0 1-6-6A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3'
        'a2 2 0 0 1 2 1.72c.12.9.35 1.78.68 2.61a2 2 0 0 1-.45 2.11L8.09 9.91'
        'a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.83.33 1.71.56 2.61.68'
        'A2 2 0 0 1 22 16.92z"/>'
    ),
    "pause": (
        '<rect x="6" y="4" width="4" height="16" rx="1" '
        'fill="{color}" stroke="none"/>'
        '<rect x="14" y="4" width="4" height="16" rx="1" '
        'fill="{color}" stroke="none"/>'
    ),
    "play": '<polygon points="7 4 20 12 7 20 7 4" fill="{color}" stroke="none"/>',
    "mic": (
        '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>'
        '<path d="M19 10v2a7 7 0 0 1-14 0v-2"/>'
        '<line x1="12" y1="19" x2="12" y2="22"/>'
    ),
    "mic_off": (
        '<line x1="2" y1="2" x2="22" y2="22"/>'
        '<path d="M18.89 13.23A7.12 7.12 0 0 0 19 12v-2"/>'
        '<path d="M5 10v2a7 7 0 0 0 12 5"/>'
        '<path d="M15 9.34V5a3 3 0 0 0-5.68-1.33"/>'
        '<path d="M9 9v3a3 3 0 0 0 5.12 2.12"/>'
        '<line x1="12" y1="19" x2="12" y2="22"/>'
    ),
    "dnd": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="8" y1="12" x2="16" y2="12"/>'
    ),
    "record": (
        '<circle cx="12" cy="12" r="9"/>'
        '<circle cx="12" cy="12" r="4.5" fill="{color}" stroke="none"/>'
    ),
    "stop": (
        '<rect x="5" y="5" width="14" height="14" rx="3" '
        'fill="{color}" stroke="none"/>'
    ),
    "plus": (
        '<line x1="12" y1="5" x2="12" y2="19"/>'
        '<line x1="5" y1="12" x2="19" y2="12"/>'
    ),
    "edit": (
        '<path d="M12 20h9"/>'
        '<path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>'
    ),
    "trash": (
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6M14 11v6"/>'
        '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>'
    ),
    "redial": (
        '<polyline points="17 1 21 5 17 9"/>'
        '<path d="M3 11V9a4 4 0 0 1 4-4h14"/>'
        '<polyline points="7 23 3 19 7 15"/>'
        '<path d="M21 13v2a4 4 0 0 1-4 4H3"/>'
    ),
    "folder": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2'
        'H5a2 2 0 0 1-2-2z"/>'
        '<polyline points="10 11 15 14 10 17 10 11"/>'
    ),
    "settings": (
        '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25'
        'a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73'
        'l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 '
        '2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 '
        '1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43'
        '-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-'
        '2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 '
        '0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-'
        '.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    "log": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<line x1="8" y1="13" x2="16" y2="13"/>'
        '<line x1="8" y1="17" x2="14" y2="17"/>'
    ),
    "contacts": (
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
    "history": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="12 7 12 12 15.5 14"/>'
    ),
    "keypad": (
        '<circle cx="6" cy="6" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="12" cy="6" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="18" cy="6" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="6" cy="12" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="18" cy="12" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="6" cy="18" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="12" cy="18" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="18" cy="18" r="1.6" fill="{color}" stroke="none"/>'
    ),
    "arrow_in": (
        '<line x1="17" y1="7" x2="7" y2="17"/>'
        '<polyline points="17 17 7 17 7 7"/>'
    ),
    "arrow_out": (
        '<line x1="7" y1="17" x2="17" y2="7"/>'
        '<polyline points="7 7 17 7 17 17"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="7"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
    ),
    "more": (
        '<circle cx="5" cy="12" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.6" fill="{color}" stroke="none"/>'
        '<circle cx="19" cy="12" r="1.6" fill="{color}" stroke="none"/>'
    ),
    "close": (
        '<line x1="6" y1="6" x2="18" y2="18"/>'
        '<line x1="18" y1="6" x2="6" y2="18"/>'
    ),
    "check": '<polyline points="5 12 10 17 19 7"/>',
    "info": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="12" y1="11" x2="12" y2="16"/>'
        '<circle cx="12" cy="8" r="0.8" fill="{color}" stroke="none"/>'
    ),
}

# Цвета градиента логотипа для разных состояний трея.
_APP_GRADIENTS = {
    "idle": ("#22c55e", "#0d9488"),
    "active": ("#16a34a", "#0ea5e9"),
    "incoming": ("#3b82f6", "#6366f1"),
    "outgoing": ("#f59e0b", "#f97316"),
    "dnd": ("#ef4444", "#f97316"),
}

_HANDSET = (
    "M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2"
    "c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20"
    "c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5"
    "c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z"
)


def app_svg(variant: str = "idle") -> str:
    """SVG логотипа/иконки приложения."""
    c1, c2 = _APP_GRADIENTS.get(variant, _APP_GRADIENTS["idle"])
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" '
        'viewBox="0 0 128 128">'
        "<defs>"
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{c1}"/>'
        f'<stop offset="1" stop-color="{c2}"/>'
        "</linearGradient>"
        "</defs>"
        '<rect x="6" y="6" width="116" height="116" rx="30" fill="url(#bg)"/>'
        '<rect x="6" y="6" width="116" height="116" rx="30" fill="none" '
        'stroke="#ffffff" stroke-opacity="0.16" stroke-width="2"/>'
        f'<path transform="translate(27 25) scale(3.05)" fill="#ffffff" '
        f'd="{_HANDSET}"/>'
        '<path d="M86 36c7 6 11 14 11 24" fill="none" stroke="#ffffff" '
        'stroke-width="5" stroke-linecap="round" opacity="0.55"/>'
        '<path d="M86 48c3.5 3 5.5 7 5.5 12" fill="none" stroke="#ffffff" '
        'stroke-width="5" stroke-linecap="round" opacity="0.45"/>'
        "</svg>"
    )


def _icon_svg(name: str, color: str) -> str:
    body = ICON_BODIES.get(name)
    if body is None:
        body = ICON_BODIES["info"]
    body = body.replace("{color}", color)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        'viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


def _render(svg: str, size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 24) -> QPixmap:
    """Растровая иконка нужного цвета и размера (кэшируется)."""
    return _render(_icon_svg(name, color), size)


@lru_cache(maxsize=512)
def icon(name: str, color: str = "#e7ebf2", disabled_color: str = "#6b7280",
         size: int = 24) -> QIcon:
    """QIcon с несколькими размерами и отдельным disabled-состоянием."""
    result = QIcon()
    for px in (size, size * 2, 32, 48, 64):
        result.addPixmap(pixmap(name, color, px), QIcon.Mode.Normal)
        result.addPixmap(pixmap(name, disabled_color, px), QIcon.Mode.Disabled)
    return result


@lru_cache(maxsize=8)
def app_icon(variant: str = "idle") -> QIcon:
    icon_obj = QIcon()
    svg = app_svg(variant)
    for px in (16, 24, 32, 48, 64, 128, 256):
        icon_obj.addPixmap(_render(svg, px))
    return icon_obj


def app_pixmap(size: int = 64, variant: str = "idle") -> QPixmap:
    return _render(app_svg(variant), size)
