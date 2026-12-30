"""TCP-клиент управляющего интерфейса baresip (модуль ctrl_tcp).

Протокол: netstring-фреймы, внутри — JSON.
  запрос:  {"command": "...", "params": "...", "token": "..."}
  ответ:   {"response": true, "ok": true/false, "data": "..."}
  событие: {"event": true, "type": "...", ...}
"""
from __future__ import annotations

import json
import logging
import socket
import threading
from typing import Any, Callable

log = logging.getLogger(__name__)

# Разумные пределы: netstring-фрейм и весь буфер приёма.
MAX_FRAME = 4 * 1024 * 1024
MAX_BUF = 8 * 1024 * 1024


class CtrlError(Exception):
    """Ошибка транспортного уровня или протокола."""


def encode_netstring(payload: bytes) -> bytes:
    return str(len(payload)).encode() + b":" + payload + b","


def encode_command(command: str, params: str | None = None) -> bytes:
    obj: dict[str, Any] = {"command": command}
    if params is not None:
        obj["params"] = params
    return encode_netstring(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


class CtrlClient:
    """Соединение с baresip ctrl_tcp. Потокобезопасен."""

    def __init__(self, host: str = "127.0.0.1", port: int = 4444,
                 on_event: Callable[[dict], None] | None = None,
                 on_response: Callable[[dict], None] | None = None) -> None:
        self.host = host
        self.port = port
        self.on_event = on_event
        self.on_response = on_response

        self._sock: socket.socket | None = None
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._connected = False

    # ---------- жизненный цикл ----------

    def start(self) -> None:
        """Поднимает фоновый поток чтения. Соединение устанавливается в нём."""
        if self._thread is not None and self._thread.is_alive():
            return
        # Старый поток мог остаться после таймаута join в stop() — если
        # он уже мёртв, обнуляем ссылку и стартуем новый; если жив,
        # не плодим второй поток поверх того же сокета/буфера.
        self._thread = None
        self._buf.clear()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="ctrl-client", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            sock, self._sock = self._sock, None
            self._connected = False
        if sock is not None:
            # Закрываем сокет сразу, иначе recv читателя висит до таймаута
            try:
                sock.close()
            except OSError:
                pass
        if self._thread is not None:
            # create_connection может ждать до 3 с — даём потоку время
            # завершиться, чтобы не оставлять старый поток живым.
            self._thread.join(timeout=3.5)
            if not self._thread.is_alive():
                self._thread = None

    @property
    def connected(self) -> bool:
        return self._connected

    # ---------- отправка ----------

    def send(self, command: str, params: str | None = None) -> None:
        """Отправляет команду. Бросает CtrlError, если не подключены."""
        frame = encode_command(command, params)
        with self._lock:
            sock = self._sock
            if sock is None:
                raise CtrlError("not connected")
            try:
                sock.sendall(frame)
            except OSError as exc:
                self._connected = False
                raise CtrlError(f"send failed: {exc}") from exc

    # ---------- приём ----------

    def _run(self) -> None:
        while not self._stop.is_set():
            sock: socket.socket | None = None
            try:
                sock = socket.create_connection((self.host, self.port), timeout=3.0)
                sock.settimeout(0.5)
                with self._lock:
                    self._sock = sock
                    self._connected = True
                self._loop(sock)
            except OSError:
                self._connected = False
            finally:
                # Под блокировкой: send() читает _sock из других потоков,
                # гонка дала бы запись в уже закрытый сокет.
                with self._lock:
                    self._connected = False
                    old, self._sock = self._sock, None
                if old is not None:
                    try:
                        old.close()
                    except OSError:
                        pass
            self._stop.wait(2.0)  # пауза перед переподключением

    def _loop(self, sock: socket.socket) -> None:
        while not self._stop.is_set():
            try:
                data = sock.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                return
            if not data:
                return
            self._buf.extend(data)
            if len(self._buf) > MAX_BUF:
                # Мусорный/бесконечный поток без валидных фреймов —
                # не даём буферу расти без предела.
                self._buf.clear()
            for payload in self._drain_frames():
                self._dispatch(payload)

    def _drain_frames(self):
        """Извлекает все полные netstring-фреймы из буфера."""
        while True:
            colon = self._buf.find(b":")
            if colon == -1:
                return
            try:
                length = int(self._buf[:colon])
            except ValueError:
                del self._buf[:colon + 1]
                continue
            if length < 0 or length > MAX_FRAME:
                # битая длина — ресинхронизируемся
                del self._buf[:colon + 1]
                continue
            start = colon + 1
            end = start + length
            if len(self._buf) < end + 1:
                return
            if self._buf[end:end + 1] != b",":
                # Запятая-терминатор netstring отсутствует — фрейм
                # битый, иначе разберём мусор как валидный payload.
                del self._buf[:colon + 1]
                continue
            payload = bytes(self._buf[start:end])
            del self._buf[:end + 1]
            yield payload

    def _dispatch(self, payload: bytes) -> None:
        try:
            msg = json.loads(payload.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return
        if msg.get("event"):
            cb = self.on_event
            if cb:
                try:
                    cb(msg)
                except Exception:
                    log.exception("event callback failed")
        elif msg.get("response"):
            cb = self.on_response
            if cb:
                try:
                    cb(msg)
                except Exception:
                    log.exception("response callback failed")
