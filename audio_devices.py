"""Список аудиоустройств PipeWire/PulseAudio для настроек Siphon.

Устройства берутся из `pactl list sinks/sources` (PipeWire предоставляет
PulseAudio-совместимый интерфейс). Значения хранятся в формате baresip
`driver,device`, например `pulse,alsa_input.usb-...`.
"""
from __future__ import annotations

import shutil
import subprocess

DEFAULT_AUDIO = "alsa,default"

_cache: dict[str, list[tuple[str, str]]] = {}


def parse_pactl(output: str, kind: str = "sources") -> list[tuple[str, str]]:
    """Разбирает текстовый вывод `pactl list sources` / `sinks`.

    Возвращает список пар (значение для baresip, человекочитаемое имя).
    Для источников пропускает monitor-источники (они дублируют вывод).
    """
    items: list[tuple[str, str]] = []
    name = ""
    desc = ""
    monitor = False

    def flush() -> None:
        if not name:
            return
        if kind == "sources" and monitor:
            return
        label = desc or name
        items.append((f"pulse,{name}", label))

    for line in (output or "").splitlines():
        if line.startswith(("Sink #", "Source #")):
            flush()
            name = ""
            desc = ""
            monitor = False
        elif line.startswith("\tName: "):
            name = line[len("\tName: "):].strip()
        elif line.startswith("\tDescription: "):
            desc = line[len("\tDescription: "):].strip()
        elif line.startswith("\tMonitor of Sink: "):
            value = line[len("\tMonitor of Sink: "):].strip()
            monitor = bool(value) and value != "n/a"
    flush()
    return items


def _pactl_list(kind: str) -> str:
    if not shutil.which("pactl"):
        return ""
    try:
        proc = subprocess.run(
            ["pactl", "list", kind],
            capture_output=True, text=True, timeout=2.0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def list_devices(refresh: bool = False) -> dict[str, list[tuple[str, str]]]:
    """Возвращает {'sources': [...], 'sinks': [...]}.

    При сбое pactl (пустой вывод) не затираем ранее полученный кэш пустыми
    списками — иначе временный сбой оставлял бы приложение без устройств.
    """
    global _cache
    if _cache and not refresh:
        return {k: list(v) for k, v in _cache.items()}
    result: dict[str, list[tuple[str, str]]] = {}
    for kind in ("sources", "sinks"):
        raw = _pactl_list(kind)
        if raw.strip():
            result[kind] = parse_pactl(raw, kind)
        elif kind in _cache:
            result[kind] = list(_cache[kind])
        else:
            result[kind] = []
    _cache = result
    return {k: list(v) for k, v in result.items()}


def clear_cache() -> None:
    _cache.clear()
