# Siphon

Лёгкий SIP-софтфон для Debian на базе [baresip](https://github.com/baresip/baresip) и PyQt6.

## Возможности

- звонки, приём и перевод вызовов, удержание, mute, DTMF, DND;
- несколько SIP-аккаунтов и переключение между ними;
- история звонков (CSV) и журнал событий;
- контакты с поиском, редактированием и BLF-статусами;
- запись разговоров через PipeWire;
- выбор микрофона и устройства вывода звука (PipeWire/PulseAudio);
- свой бесплатный рингтон;
- локализация: русский, английский, итальянский;
- тёмная тема, трей, автозапуск.

## Запуск

```bash
uv venv .venv --python python3
uv pip install --python .venv/bin/python -r requirements.txt
./run.sh
```

Требуются установленные `baresip` (>= 1.1.0) и `pipewire`/`pw-record` для записи.

Тесты:

```bash
.venv/bin/python -m pytest -q
```

Настройки хранятся в `~/.config/siphone/siphone.json_lite`, пароль — в keyring
(или в файле с правами `0600`, если keyring заблокирован).
