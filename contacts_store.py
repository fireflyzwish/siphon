"""Хранение контактов и разбор вывода команды `contacts` от baresip."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from recorder import real_home

CONTACTS_PATH = real_home() / ".local" / "share" / "siphone" / "contacts.json"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
STATUS_MAP = {"Unknown": "unknown", "Online": "online",
              "Offline": "offline", "Busy": "busy"}


def load_contacts(path: Path = CONTACTS_PATH) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [c for c in data if isinstance(c, dict)] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_contacts(items: list[dict], path: Path = CONTACTS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(items, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def parse_contacts_response(data: str) -> dict[str, str]:
    """Разбирает `--- Contacts (N) ---` → {uri: presence_status}.

    Формат строки: `>     \x1b[32mOnline\x1b[;m Name <sip:101@host>`
    """
    result: dict[str, str] = {}
    for line in ANSI.sub("", data or "").splitlines():
        m = re.search(r"\b(Unknown|Online|Offline|Busy)\s+(.*?)\s*<sips?:([^>]+)>", line)
        if m:
            result[f"sip:{m.group(3)}"] = STATUS_MAP[m.group(1)]
    return result
