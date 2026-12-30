"""Генерация config/accounts для baresip под задачи Siphon-фронтенда.

Проверено на baresip 1.1.0 (Debian 13):
 - SIP UA встроен в ядро (отдельный sip.so не нужен);
 - управление — модуль ctrl_tcp (netstring + JSON);
 - аудио — через ALSA, которую в PipeWire-системе предоставляет pipewire-alsa.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

MODULE_PATH = "/usr/lib/baresip/modules"
CONFIG_TEMPLATE_HINT = None
SOUNDS_DIR = Path(__file__).resolve().parent / "sounds"

# Модули, которые нам реально нужны. Остальное выключаем, чтобы не тянуть
# лишние потоки и устройства (evdev, vidloop и т.п.).
CONFIG_BASE = """\
# Siphon config (генерируется автоматически)
poll_method             epoll
sip_listen              {sip_listen}  # 5060 может быть занят локальным Asterisk
sip_cafile              /etc/ssl/certs/ca-certificates.crt
sip_tos                 160
sip_verify_server       yes
sip_trans_failover      yes

audio_path              {audio_path}
audio_player            {audio_player}
audio_source            {audio_source}
audio_alert             {audio_alert}
{ring_aufile}ausrc_format            s16
auplay_format           s16
audio_buffer            20-160

module_path             {module_path}

# --- транспорт управления (JSON поверх TCP, netstring) ---
module_app              ctrl_tcp.so

# --- медиа ---
module                  g711.so
module                  opus.so
module                  alsa.so
{pulse_module}

# --- NAT ---
module                  stun.so
module                  turn.so
module                  ice.so

# --- сервисы ---
module_tmp              uuid.so
module_tmp              account.so
# BLF/presence: подписка только на контакты с ;presence=p2p
module_app              contact.so
module_app              presence.so
# hold, resume, mute, sndcode (DTMF), transfer, accept
module_app              menu.so

ctrl_tcp_listen         {ctrl_listen}

opus_bitrate            28000
audio_level             no
"""

# SMP-совместимые имена параметров аккаунта (проверено через /uastat)
ACCOUNTS_HEADER = """\
# SIP accounts - one account per line
#
# Displayname <sip:user@domain;uri-params>;addr-params
#
# Пример для локального Asterisk: domain=127.0.0.1, outbound=sip:127.0.0.1:5060
"""


def _audio_value(value: str | None, fallback: str = "alsa,default") -> str:
    """Проверяет значение `driver,device` перед записью в config."""
    v = (value or "").strip()
    if not v or any(ch in v for ch in "\r\n"):
        return fallback
    if "," not in v:
        return fallback
    driver = v.split(",", 1)[0].strip()
    if driver not in ("alsa", "pulse"):
        return fallback
    return v


def _port(value, fallback: int) -> int:
    """Приводит порт к диапазону 1..65535, иначе fallback (не даём
    подставить произвольный текст в строку config)."""
    try:
        p = int(value)
    except (TypeError, ValueError):
        return fallback
    return p if 1 <= p <= 65535 else fallback


def _atomic_write(path: Path, data: str, mode: int = 0o600) -> None:
    """Атомарно пишет текст в path (уникальный tmp + os.replace), права mode."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def write_config(run_dir: Path, ctrl_port: int = 4444,
                 audio_source: str | None = None,
                 audio_player: str | None = None,
                 audio_alert: str | None = None,
                 sip_port: int = 5070,
                 audio_path: str | Path | None = None) -> Path:
    """Пишет baresip config в run_dir. Возвращает путь к файлу."""
    ctrl_port = _port(ctrl_port, 4444)
    sip_port = _port(sip_port, 5070)
    run_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(run_dir, 0o700)
    src = _audio_value(audio_source)
    play = _audio_value(audio_player)
    alert = _audio_value(audio_alert, play)
    pulse = ""
    if any(v.startswith("pulse,") for v in (src, play, alert)):
        pulse = "module                  pulse.so\n"
    if audio_path:
        sounds = Path(audio_path)
    elif (SOUNDS_DIR / "ringtone.wav").exists():
        # baresip читает audio_path до первого пробела, поэтому кладём
        # звуки в рабочий каталог без пробелов (run_dir/sounds).
        sounds = run_dir / "sounds"
        sounds.mkdir(parents=True, exist_ok=True)
        for src_file in SOUNDS_DIR.glob("*.wav"):
            dst = sounds / src_file.name
            if (not dst.exists()
                    or dst.stat().st_size != src_file.stat().st_size
                    or dst.stat().st_mtime_ns < src_file.stat().st_mtime_ns):
                shutil.copy2(src_file, dst)
    else:
        sounds = Path("/usr/share/baresip")
    ring_line = ""
    if (sounds / "ringtone.wav").exists():
        ring_line = "ring_aufile             ringtone.wav\n"
    cfg = CONFIG_BASE.format(
        module_path=MODULE_PATH,
        ctrl_listen=f"127.0.0.1:{ctrl_port}",
        sip_listen=f"0.0.0.0:{sip_port}",
        audio_source=src,
        audio_player=play,
        audio_alert=alert,
        audio_path=sounds,
        ring_aufile=ring_line,
        pulse_module=pulse,
    )
    path = run_dir / "config"
    _atomic_write(path, cfg, 0o600)
    return path


def _escape(value: str) -> str:
    """Экранирование значения для строки accounts.

    В формате baresip `;` разделяет параметры, а перевод строки рвёт
    запись — без экранирования display_name с точкой с запятой ломал
    бы разбор аккаунта.
    """
    out = (value or "").replace("\\", "\\\\")
    out = out.replace('"', '\\"')
    out = out.replace(";", "\\;")
    out = out.replace("\n", " ").replace("\r", " ")
    return out


def write_accounts(run_dir: Path, accounts: list[dict]) -> Path:
    """Пишет файл accounts.

    Поля dict: enabled, user, domain, password, display_name, regint, outbound,
               transport, answermode.
    """
    lines = [ACCOUNTS_HEADER]
    for a in accounts:
        if not a.get("enabled", True):
            continue
        user = _escape(a.get("user", ""))
        domain = _escape(a.get("domain", ""))
        if not user or not domain:
            continue

        uri_params = []
        transport = a.get("transport") or "udp"
        if transport not in ("udp", "tcp", "tls"):
            transport = "udp"
        uri_params.append(f"transport={transport}")
        uri = f"sip:{user}@{domain}"
        if uri_params:
            uri += ";" + ";".join(uri_params)

        disp = _escape(a.get("display_name", "") or "")
        prefix = f'"{disp}" ' if disp else ""

        addr = []
        if a.get("password"):
            addr.append(f"auth_pass={_escape(a['password'])}")
        if a.get("regint"):
            try:
                regint = int(a["regint"])
            except (TypeError, ValueError):
                regint = 120
            addr.append(f"regint={regint}")
        if a.get("outbound"):
            addr.append(f'outbound="{_escape(a["outbound"])}"')
        answermode = a.get("answermode")
        if answermode not in ("manual", "auto", "early"):
            answermode = "manual"
        addr.append(f"answermode={answermode}")

        line = f"<{uri}>"
        if addr:
            line += ";" + ";".join(addr)
        lines.append(f"{prefix}{line}\n")

    path = run_dir / "accounts"
    # Файл содержит пароли в открытом виде — доступ только владельцу
    _atomic_write(path, "".join(lines), 0o600)
    return path


def write_contacts(run_dir: Path, contacts: list[dict], domain: str = "",
                   blf: bool = True) -> Path:
    """Пишет файл contacts. Каждый контакт: number, name, presence(bool)."""
    lines = [
        "# SIP contacts (Siphon)\n",
        "# Displayname <sip:user@domain>;presence=p2p\n\n",
    ]
    for c in contacts:
        number = str(c.get("number", "")).strip()
        if not number:
            continue
        scheme = "sip"
        raw_number = str(c.get("number", "")).strip()
        m = re.match(r"^(sips?):(.*)$", raw_number, flags=re.IGNORECASE)
        if m:
            scheme = m.group(1).lower()
            aor = m.group(2)
        else:
            aor = raw_number
        if "@" not in aor:
            if not domain:
                continue
            aor = f"{aor}@{domain}"
        # Внутри <sip:...> не должно быть переводов строк, пробелов и
        # угловых скобок, иначе сломается весь файл contacts.
        aor = re.sub(r"[\s<>\"\\]", "", aor)
        if not aor:
            continue
        name = _escape(c.get("name", "") or number)
        prm = ";presence=p2p" if (blf and c.get("presence")) else ""
        lines.append(f'"{name}" <{scheme}:{aor}>{prm}\n')
    path = run_dir / "contacts"
    _atomic_write(path, "".join(lines), 0o600)
    return path


def clean_runtime_state(run_dir: Path) -> None:
    """Удаляет временное состояние baresip (uuid и т.п.)."""
    for name in ("uuid",):
        p = run_dir / name
        if p.exists():
            p.unlink()


def copy_sounds(src: str = "/usr/share/baresip", dst_dir: Path | None = None) -> None:
    """Копирует системные WAV-файлы baresip в рабочий каталог (необязательно)."""
    if dst_dir is None:
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    for wav in Path(src).glob("*.wav"):
        target = dst_dir / wav.name
        if not target.exists():
            shutil.copy2(wav, target)
