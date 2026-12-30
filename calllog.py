"""Журнал звонков Siphon (CSV, UTF-8).

Строка: timestamp,direction,peer,status,recording,duration
  direction: outgoing / incoming
  status:    answered / missed / outgoing / failed
  duration:  секунды разговора (0 для неотвеченных)
"""
from __future__ import annotations

import csv
import os
import re
import time
from pathlib import Path

from recorder import real_home

LOG_PATH = real_home() / ".local" / "share" / "siphone" / "calllog.csv"


def format_peer(uri: str) -> str:
    s = re.sub(r"^sips?:", "", uri or "", flags=re.IGNORECASE)
    s = s.split(";", 1)[0].split("?", 1)[0]
    return s.split("@", 1)[0] if "@" in s else s


class CallLog:
    def __init__(self, path: Path = LOG_PATH) -> None:
        self.path = path
        self._active: dict[str, dict] = {}

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            with self.path.open("r", encoding="utf-8", newline="") as fh:
                return [r for r in csv.DictReader(fh) if r.get("peer")]
        except (OSError, csv.Error, UnicodeDecodeError):
            return []

    @staticmethod
    def format_duration(seconds) -> str:
        """Секунды → `M:SS` или `H:MM:SS`; пусто для 0."""
        try:
            sec = int(float(seconds or 0))
        except (TypeError, ValueError):
            return ""
        if sec <= 0:
            return ""
        h, rem = divmod(sec, 3600)
        m, s = divmod(rem, 60)
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

    def _append(self, row: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        new = not self.path.exists() or self.path.stat().st_size == 0
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "a", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=(
                "timestamp", "direction", "peer", "status", "recording", "duration"))
            if new:
                w.writeheader()
            w.writerow(row)

    def reset_active(self) -> None:
        """Сбрасывает незавершённые звонки (например, при перезапуске baresip)."""
        self._active.clear()

    def close_active(self, recording: str | None = None) -> None:
        """Закрывает все открытые звонки, дописав их в журнал.

        В отличие от `reset_active` не отбрасывает бесследно: каждый
        неотвеченный/активный звонок получает строку с длительностью
        и путём записи. Используется при перезапуске/остановке baresip,
        когда CALL_CLOSED уже не придёт, и звонок иначе терял и запись,
        и длительность.
        """
        now = time.monotonic()
        pending = list(self._active.items())
        self._active.clear()
        for _cid, rec in pending:
            started = rec.get("established_mono")
            duration = int(max(0, now - started)) if started else 0
            self._append({
                "timestamp": time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.localtime(rec["ts"])),
                "direction": rec.get("direction", "outgoing"),
                "peer": rec.get("peer", ""),
                "status": rec.get("status", "failed"),
                "recording": recording or "",
                "duration": duration,
            })

    def on_event(self, event: dict, recording: str | None = None) -> None:
        """Обновляет журнал по событию baresip."""
        etype = event.get("type", "")
        cid = event.get("id")
        direction = event.get("direction", "")
        peer = format_peer(event.get("peeruri", ""))

        # Направление определяем строго по типу события: CALL_INCOMING —
        # входящее, всё остальное — исходящее. Раньше direction брался
        # из события, и исходящий звонок мог попасть в журнал как
        # входящий. В самих событиях baresip поля direction нет, так
        # что в фолбэках (когда CALL_INCOMING не дошло) оно может
        # прийти только от внешнего вызывающего кода — если передано.
        if etype == "CALL_INCOMING" and cid:
            self._active[cid] = {"direction": "incoming", "peer": peer,
                                 "status": "missed", "ts": time.time()}
        elif etype in ("CALL_OUTGOING", "CALL_RINGING", "CALL_PROGRESS") and cid:
            if cid not in self._active:
                self._active[cid] = {"direction": "outgoing", "peer": peer,
                                     "status": "outgoing", "ts": time.time()}
        elif etype in ("CALL_ESTABLISHED", "CALL_ANSWERED") and cid:
            rec = self._active.get(cid)
            if rec is None:
                rec = {"direction": direction or "outgoing",
                       "peer": peer, "status": "outgoing", "ts": time.time()}
                self._active[cid] = rec
            # Исходящий, который сняли трубку, остаётся «исходящим» —
            # он не может быть «входящим отвеченным».
            rec["status"] = "answered" if rec["direction"] == "incoming" else "outgoing"
            rec["peer"] = rec.get("peer") or peer
            rec["established_mono"] = time.monotonic()
        elif etype == "CALL_CLOSED" and cid:
            rec = self._active.pop(cid, None)
            if rec is None:
                # Предыдущих событий нет: звонок не отслеживался
                # (пропущены ранние события или перезапуск приложения).
                # «Отвеченным» без CALL_ESTABLISHED не назовём — так
                # мгновенно оборвавшиеся вызовы раньше попадали в
                # журнал как «отвечен».
                # Направление берём из события (оно же приходит и в
                # CALL_INCOMING-фолбэке); без явного direction это
                # исходящий/failed — единственное значение по умолчанию,
                # т.к. в событии Closing направления baresip не несёт.
                dir = direction or "outgoing"
                rec = {"direction": dir,
                       "peer": peer,
                       "status": "missed" if dir == "incoming" else "failed",
                       "ts": time.time()}
            reason = str(event.get("param", ""))
            if rec["status"] == "missed" and "Connection reset by user" in reason:
                # входящий, который мы отклонили, остаётся missed
                pass
            started = rec.get("established_mono")
            duration = int(max(0, time.monotonic() - started)) if started else 0
            self._append({
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["ts"])),
                "direction": rec["direction"],
                "peer": rec["peer"],
                "status": rec["status"],
                "recording": recording or "",
                "duration": duration,
            })
