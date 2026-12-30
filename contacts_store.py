"""Хранение контактов и разбор вывода команды `contacts` от baresip."""
from __future__ import annotations

import json
import os
import re
import tempfile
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


def _preserve_corrupt(path: Path) -> None:
    """Уводит невалидный JSON-файл в `<name>.corrupt`, чтобы не затереть данные.

    `load_contacts` при битом JSON возвращает [], и следующее
    `save_contacts()` иначе перезаписало бы исходный файл пустым списком.
    """
    if not path.exists():
        return
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return
    except ValueError:
        backup = path.with_name(path.name + ".corrupt")
        try:
            os.replace(path, backup)
        except OSError:
            pass


def save_contacts(items: list[dict], path: Path = CONTACTS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _preserve_corrupt(path)
    # Уникальный tmp с O_EXCL (mkstemp) — два параллельных сохранения
    # не будут писать в один и тот же файл.
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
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
    r"""Разбирает `--- Contacts (N) ---` → {uri: presence_status}.

    Формат строки: `>     \x1b[32mOnline\x1b[;m Name <sip:101@host>`

    Статус — первый токен после маркера списка, поэтому якоримся на
    начало строки: прежний `re.search(r"\b(Unknown|Online|...)\s+...")`
    находил слово и внутри display-имени, из-за чего
    `> Anna Offline <sip:101@pbx>` давало ложный статус «offline».
    """
    result: dict[str, str] = {}
    for line in ANSI.sub("", data or "").splitlines():
        text = line.strip()
        m = re.match(r"(?:>\s*)?(Unknown|Online|Offline|Busy)\b(.*)$", text)
        if not m:
            continue
        uri = re.search(r"<sips?:([^>]+)>", m.group(2))
        if uri:
            result[f"sip:{uri.group(1)}"] = STATUS_MAP[m.group(1)]
    return result
