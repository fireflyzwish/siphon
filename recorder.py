"""Запись звонков через PipeWire (pw-record).

В baresip 1.1.0 нативной записи нет (aufile.so только читает WAV и пишет
speaker.wav), поэтому запись реализована на уровне приложения:
  pw-record --target <source> --format s16 --rate 8000 --channels 1 <file>.wav

Источника по умолчанию:
  * "mix"    — виртуальный source-микшер из микрофона и вывода baresip
               (создаётся через pw-loopback; см. ensure_mix_source),
  * "input"  — запись только микрофона,
  * "monitor"— запись только удалённого аудио (монитор вывода).
"""
from __future__ import annotations

import os
import pwd
import subprocess
import time
from pathlib import Path
from typing import Callable

from i18n import tr


def real_home() -> Path:
    """Домашний каталог пользователя (не песочница Unsloth Studio)."""
    override = os.environ.get("SIPHON_HOME")
    if override:
        return Path(override)
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return Path.home()


RECORD_DIR = real_home() / "Records" / "Siphon"


class Recorder:
    def __init__(self, out_dir: Path | None = None,
                 on_state: Callable[[bool, str], None] | None = None) -> None:
        self.out_dir = out_dir or RECORD_DIR
        self.on_state = on_state
        self._proc: subprocess.Popen | None = None
        self._path: Path | None = None
        self._loopbacks: list[subprocess.Popen] = []
        self._mix_created = False
        self.mode = "mix"
        self.source_override: str | None = None
        self.sink_override: str | None = None

    @staticmethod
    def _pulse_device(value: str | None) -> str | None:
        v = (value or "").strip()
        if v.startswith("pulse,"):
            return v.split(",", 1)[1].strip() or None
        return None

    def set_audio_devices(self, audio_source: str | None = None,
                          audio_player: str | None = None) -> None:
        """Учитывает выбранные в настройках Pulse/PipeWire устройства.

        Для ALSA-значений (`alsa,default`) оставляем системные
        устройства по умолчанию из pactl.
        """
        self.source_override = self._pulse_device(audio_source)
        self.sink_override = self._pulse_device(audio_player)

    @property
    def active(self) -> bool:
        return bool(self._proc and self._proc.poll() is None)

    @property
    def current_path(self) -> Path | None:
        return self._path

    def _notify(self, active: bool, text: str) -> None:
        if self.on_state:
            self.on_state(active, text)

    # ----------_pipe wire helpers ----------

    @staticmethod
    def _run(cmd: list[str], timeout: float = 3.0) -> str:
        """Запускает команду; возвращает только stdout при успехе (rc == 0).

        Раньше возвращалось stdout + stderr без проверки кода возврата —
        текст ошибки pactl мог попасть в «имя» sink. При ошибке/таймауте
        возвращаем пустую строку.
        """
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if p.returncode != 0:
            return ""
        return p.stdout

    @staticmethod
    def _short_name(line: str) -> str:
        """Имя из строки `pactl list short ...` (2-е поле по табуляции/пробелам)."""
        parts = line.split("\t")
        if len(parts) > 1:
            return parts[1].strip()
        fields = line.split()
        return fields[1] if len(fields) > 1 else ""

    def available(self) -> bool:
        return bool(self._run(["which", "pw-record"]).strip())

    def _default_sink(self) -> str:
        if self.sink_override:
            return self.sink_override
        out = self._run(["pactl", "get-default-sink"])
        return out.strip()

    def _input_source(self) -> str:
        if self.source_override:
            return self.source_override
        out = self._run(["pactl", "get-default-source"])
        return out.strip()

    def _stop_loopbacks(self) -> None:
        procs = self._loopbacks
        self._loopbacks = []
        for p in procs:
            if p.poll() is None:
                p.terminate()
        deadline = time.time() + 1.5
        for p in procs:
            if p.poll() is None:
                try:
                    p.wait(timeout=max(0.05, deadline - time.time()))
                except subprocess.TimeoutExpired:
                    p.kill()
                    try:
                        p.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        pass

    def ensure_mix_source(self) -> str | None:
        """Создаёт виртуальный source 'SiphonRecording', миксующий микрофон и вывод.

        Схема:
          <default-sink>.monitor --[pw-loopback]--> SiphonRecSink
          <default-source>       --[pw-loopback]--> SiphonRecSink
          pw-record --target SiphonRecSink.monitor
        """
        sinks = self._run(["pactl", "list", "short", "sinks"])
        sink_exists = any(self._short_name(line) == "SiphonRecSink"
                          for line in sinks.splitlines())
        if not sink_exists:
            # Создаём null-sink, в который сводим оба потока
            self._run(["pactl", "load-module", "module-null-sink",
                       "sink_name=SiphonRecSink",
                       "sink_properties=device.description=Siphon_Recording_Mix"])
            sinks = self._run(["pactl", "list", "short", "sinks"])
            sink_exists = any(self._short_name(line) == "SiphonRecSink"
                              for line in sinks.splitlines())
            if not sink_exists:
                return None

        sink = self._default_sink()
        src = self._input_source()
        if not sink:
            return None
        # null-sink переиспользуется между записями, но loopback-потоки
        # после stop() завершаются — их нужно пересоздавать на каждую запись.
        self._stop_loopbacks()
        try:
            p = subprocess.Popen(
                ["pw-loopback", "--capture", f"{sink}.monitor",
                 "--playback", "SiphonRecSink", "--latency", "100ms"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._loopbacks.append(p)
            if src and src != "SiphonRecSink.monitor":
                p = subprocess.Popen(
                    ["pw-loopback", "--capture", src,
                     "--playback", "SiphonRecSink", "--latency", "100ms"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._loopbacks.append(p)
        except OSError:
            self._stop_loopbacks()
            return None
        time.sleep(0.6)
        if (not self._loopbacks
                or any(p.poll() is not None for p in self._loopbacks)):
            self._stop_loopbacks()
            return None
        return "SiphonRecSink.monitor"

    def _pick_target(self) -> str | None:
        if not self.available():
            return None
        if self.mode == "input":
            return self._input_source() or None
        if self.mode == "monitor":
            s = self._default_sink()
            return f"{s}.monitor" if s else None
        return self.ensure_mix_source()

    # ---------- запись ----------

    def start(self, label: str = "call") -> Path | None:
        if self.active:
            return self._path
        if self._proc is not None and self._proc.poll() is not None:
            # процесс прошлой записи завершился сам (ошибка pw-record)
            old = self._path
            self._proc = None
            self._path = None
            self._stop_loopbacks()
            if old and old.exists():
                try:
                    if old.stat().st_size <= 44:
                        old.unlink()
                except OSError:
                    pass
        target = self._pick_target()
        if not target:
            self._stop_loopbacks()
            self._notify(False, tr("PipeWire/recording source unavailable"))
            return None

        try:
            self.out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            self._stop_loopbacks()
            self._notify(False, tr("failed to start recording: {exc}",
                                   exc=exc))
            return None
        stamp = time.strftime("%Y%m%d-%H%M%S")
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)[:40]
        base = f"{stamp}-{safe}"
        path = self.out_dir / f"{base}.wav"
        n = 2
        while path.exists():
            path = self.out_dir / f"{base}-{n}.wav"
            n += 1
        # Создаём файл заранее с правами 0600: pw-record откроет его
        # поверх, сохранив права, и запись не будет доступна другим
        # пользователям во время разговора.
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        except OSError as exc:
            self._stop_loopbacks()
            self._notify(False, tr("failed to start recording: {exc}",
                                   exc=exc))
            return None

        cmd = ["pw-record", "--target", target, "--format", "s16",
               "--rate", "16000", "--channels", "1", str(path)]
        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            self._stop_loopbacks()
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            self._notify(False, tr("failed to start recording: {exc}",
                                   exc=exc))
            return None
        # Даём pw-record мгновение на инициализацию и проверяем, что он
        # не завершился сразу с ошибкой (например, неверный target).
        time.sleep(0.05)
        if self._proc.poll() is not None:
            self._proc = None
            self._path = None
            self._stop_loopbacks()
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            self._notify(False, tr("recording failed"))
            return None
        self._path = path
        self._notify(True, tr("recording: {name}", name=path.name))
        return path

    def stop(self) -> Path | None:
        proc = self._proc
        self._proc = None
        path = self._path
        self._path = None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass
        self._stop_loopbacks()
        if path and path.exists():
            try:
                path.chmod(0o600)
            except OSError:
                pass
        try:
            size = path.stat().st_size if path and path.exists() else 0
        except OSError:
            # Гонка: файл удалён между exists() и stat() — не роняем stop().
            size = 0
        if path and size > 44:
            self._notify(False, tr("saved: {path}", path=path))
            return path
        if path and path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        if path:
            self._notify(False, tr("recording empty"))
        return None

    def cleanup(self) -> None:
        self.stop()
        # выгружаем наш null-sink
        out = self._run(["pactl", "list", "short", "modules"])
        for line in out.splitlines():
            if "module-null-sink" in line and "SiphonRecSink" in line:
                idx = line.split()[0]
                self._run(["pactl", "unload-module", idx])
