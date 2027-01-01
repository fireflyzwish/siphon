"""Локализация Siphon: русский, английский, итальянский."""
from __future__ import annotations

import os

LANGUAGES = {
    "ru": "Русский",
    "en": "English",
    "it": "Italiano",
}

_current = "ru"

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        # statuses / general
        "Online": "В сети",
        "Offline": "Отключён",
        "Busy": "Занят",
        "Unknown": "Неизвестно",
        "Calls": "Звонки",
        "Contacts": "Контакты",
        "History": "История",
        "Event log": "Журнал событий",
        "Log": "Журнал",
        "Settings": "Настройки",
        "Menu": "Меню",
        "About": "О программе",
        "Exit": "Выход",
        "Contact": "Контакт",
        "Name": "Имя",
        "Number": "Номер",
        "Status": "Статус",
        "Time": "Время",
        "Duration": "Длит.",
        "Cancel": "Отмена",
        "Save": "Сохранить",
        "Yes": "Да",
        "No": "Нет",
        "Delete": "Удалить",
        "Edit…": "Редактировать…",
        "Delete contact": "Удаление контакта",
        "Delete contact {num}?": "Удалить контакт {num}?",
        "Delete account": "Удаление аккаунта",
        "Delete account {user}?": "Удалить аккаунт {user}?",
        "About Siphon": "О программе",
        "about_html": (
            "<h3>Siphon 1.0</h3>"
            "<p>SIP-софтфон на базе baresip для Debian.</p>"
        ),
        "Close window": "Закрытие окна",
        "What should happen when the window is closed?": (
            "Что сделать при закрытии окна?"
        ),
        "Next time the window will behave this way.": (
            "При следующем закрытии окно будет вести себя выбранным образом."
        ),
        "Quit application": "Выйти из программы",
        "Minimize to tray": "Свернуть в трей",
        # calls page
        "Dial number or sip:user@host": "Номер или sip:user@host",
        "Call": "Позвонить",
        "Answer (F2)": "Ответить (F2)",
        "Hang up (F4)": "Завершить (F4)",
        "Transfer call": "Перевести вызов",
        "Choose a contact from the address book": (
            "Выбрать контакт из справочника"
        ),
        "number to transfer": "номер для перевода",
        "Transfer": "Перевести",
        "Hold (during a call)": "Удержать (во время разговора)",
        "Unhold": "Снять удержание",
        "Mute microphone (during a call)": (
            "Выключить микрофон (во время разговора)"
        ),
        "Unmute microphone": "Включить микрофон",
        "Do not disturb": "Не беспокоить",
        "Do not disturb: on": "Не беспокоить: включено",
        "Record call": "Записать разговор",
        "Stop recording": "Остановить запись",
        "Connection status": "Статус подключения",
        "Active account": "Активный аккаунт",
        "No accounts": "Нет аккаунтов",
        "Contacts…": "Контакты…",
        "Incoming call: {peer}": "Входящий вызов: {peer}",
        "Outgoing call: {peer}": "Исходящий вызов: {peer}",
        "In call: {peer}": "Разговор: {peer}",
        "Transferring call: {peer}": "Перевод вызова: {peer}",
        # settings
        "Settings — Account": "Настройки — Аккаунт",
        "Server (Asterisk)": "Сервер (Asterisk)",
        "Login / number": "Логин / номер",
        "Password": "Пароль",
        "Outbound proxy": "Outbound proxy",
        "Registration interval, s": "Интервал регистрации, с",
        "Transport": "Транспорт",
        "Answer mode": "Ответ на звонки",
        "Manual": "Вручную",
        "Automatic": "Автоматически",
        "Microphone": "Микрофон",
        "Microphone for calls": "Микрофон для звонков",
        "Output device": "Вывод звука",
        "Speakers or headphones for calls": (
            "Динамики или наушники для звонков"
        ),
        "Language": "Язык",
        "Run at login": "Запускать при входе в систему",
        "Record calls automatically": "Автоматически записывать звонки",
        "Ask on first close": "Спрашивать при первом закрытии",
        "Save and connect": "Сохранить и подключиться",
        "Remove this account from the list; the password in keyring is kept": (
            "Убрать этот аккаунт из списка; пароль из хранилища не стирается"
        ),
        "Not connected": "не подключено",
        "System default (ALSA)": "Системный по умолчанию (ALSA)",
        "System default (PipeWire/Pulse)": (
            "Системный по умолчанию (PipeWire/Pulse)"
        ),
        "{value} (unavailable)": "{value} (недоступно)",
        # contacts page / dialog
        "Search by name or number": "Поиск по имени или номеру",
        "Number or SIP address": "Номер или SIP-адрес",
        "Show status (BLF)": "Показывать статус (BLF)",
        "Statuses (BLF)": "Статусы (BLF)",
        "blf_help": (
            "BLF (Busy Lamp Field) — показывать присутствие абонента: "
            "на связи / недоступен / занят. Работает через SIP-подписку "
            "(presence), требует поддержки на сервере."
        ),
        "Add contact": "Добавить контакт",
        "Edit selected contact": "Редактировать выбранный контакт",
        "Delete selected contact": "Удалить выбранный контакт",
        "New contact": "Новый контакт",
        "Edit contact": "Редактировать контакт",
        "Call again": "Позвонить повторно",
        "Open recording": "Открыть запись",
        "Call recording": "Запись разговора",
        # history
        "answered": "отвечен",
        "missed": "пропущен",
        "outgoing": "исходящий",
        "failed": "не отвечает",
        "history_tooltip": (
            "{timestamp} — {peer}\nДлительность: {duration}\n"
            "Запись: {recording}"
        ),
        "none": "нет",
        # registration / account status
        "registered ({mode}, {code} {reason})": (
            "зарегистрирован ({mode}, {code} {reason})"
        ),
        "registration error: {code} {reason}": (
            "ошибка регистрации: {code} {reason}"
        ),
        "registered": "зарегистрирован",
        "registration error": "ошибка регистрации",
        "registration error: {param}": "ошибка регистрации: {param}",
        "connecting…": "подключение…",
        "restarting…": "перезапуск…",
        "baresip not found or failed to start": (
            "baresip не найден или не запускается"
        ),
        "starting, waiting for registration…": (
            "запущен, ждём регистрации…"
        ),
        "baresip failed to start": "ошибка запуска baresip",
        "waiting for baresip…": "ожидание baresip…",
        "enter login and domain": "введите логин и домен",
        "no contacts yet — add one with +": (
            "контактов пока нет — добавьте кнопкой +"
        ),
        "nothing found": "ничего не найдено",
        "call history is empty": "история звонков пуста",
        "Number or address": "Номер или адрес",
        "Unsaved changes": "Несохранённые изменения",
        "Close settings without saving?": (
            "Закрыть настройки без сохранения?"
        ),
        "error writing call history: {exc}": (
            "ошибка записи истории звонков: {exc}"
        ),
        "nothing to delete": "нечего удалять",
        "already not in list": "уже не в списке",
        "account removed": "аккаунт удалён",
        # tray
        "Show window": "Показать окно",
        "Answer call": "Ответить на звонок",
        "Hang up calls": "Завершить звонки",
        "incoming call": "входящий вызов",
        "outgoing call": "исходящий вызов",
        "do not disturb": "не беспокоить",
        "in a call": "разговор",
        "ready for calls": "готов к звонкам",
        # logs
        "event {etype}": "событие {etype}",
        "incoming call: {peer}": "входящий вызов: {peer}",
        "outgoing call: {peer}": "исходящий вызов: {peer}",
        "call ended": "звонок завершён",
        "transfer call: {peer}": "перевод вызова: {peer}",
        "transfer failed: {param}": "ошибка перевода вызова: {param}",
        "status: {status}": "статус: {status}",
        "presence not sent: no connection to baresip": (
            "presence не отправлен: нет соединения с baresip"
        ),
        "account: {name} ({user})": "аккаунт: {name} ({user})",
        "account removed from list: {user}": (
            "аккаунт удалён из списка: {user}"
        ),
        "contact status {number}: {status}": (
            "статус контакта {number}: {status}"
        ),
        "BLF enabled (applies after reconnect)": (
            "BLF включён (применится при переподключении)"
        ),
        "BLF disabled (applies after reconnect)": (
            "BLF выключен (применится при переподключении)"
        ),
        "contact added: {num}": "контакт добавлен: {num}",
        "contact updated: {num}": "контакт обновлён: {num}",
        "contact deleted: {number}": "контакт удалён: {number}",
        "select a contact in the list first, then edit it": (
            "сначала выберите контакт в списке, затем правьте его"
        ),
        "recording for this call not found": (
            "запись за этот вызов не найдена"
        ),
        "Settings → Call recording": "Настройки → Запись звонков",
        "Settings → Interface": "Настройки → Интерфейс",
        "hold is available only during a call": (
            "удержание доступно только во время разговора"
        ),
        "hold enabled": "удержание включено",
        "hold released": "удержание снято",
        "mute is available only during a call": (
            "mute доступен только во время разговора"
        ),
        "microphone muted": "микрофон выключен",
        "microphone unmuted": "микрофон включён",
        "transfer is available only during an active call": (
            "перевод доступен только во время активного вызова"
        ),
        "transfer call to {target}": "перевод вызова на {target}",
        "DTMF: {seq}": "DTMF: {seq}",
        "recording: {name}": "запись: {name}",
        "saved: {path}": "сохранено: {path}",
        "recording empty": "запись пуста",
        "PipeWire/recording source unavailable": (
            "PipeWire/источник записи недоступен"
        ),
        "failed to start recording: {exc}": (
            "не удалось запустить запись: {exc}"
        ),
        "recording failed": "ошибка запуска записи",
        "error sending {command}: {exc}": "ошибка отправки {command}: {exc}",
        "error: {data}": "ошибка: {data}",
        "baresip started, pid={pid}": "baresip запущен, pid={pid}",
        "baresip exited immediately after start: port busy or config error (see baresip.log)": (
            "baresip завершился сразу после запуска: порт занят "
            "или ошибка в конфиге (подробности в baresip.log)"
        ),
        "baresip config error: {exc}": (
            "ошибка записи конфигурации baresip: {exc}"
        ),
        "contacts save error: {exc}": "ошибка сохранения контактов: {exc}",
        "baresip start error: {exc}": "ошибка запуска baresip: {exc}",
        "registration: {status}": "регистрация: {status}",
        "DND saved, but baresip is not connected": (
            "DND сохранён, но baresip не подключён"
        ),
        "DND: on": "DND: включён",
        "DND: off": "DND: выключен",
        "autostart: on": "автозапуск: включён",
        "autostart: off": "автозапуск: выключен",
        "Siphon is already running": "Siphon уже запущен",
    },
    "en": {
        # English is the source language; only non-phrase keys needed.
        "Delete contact": "Delete contact",
        "about_html": (
            "<h3>Siphon 1.0</h3>"
            "<p>SIP softphone based on baresip for Debian.</p>"
        ),
        "blf_help": (
            "BLF (Busy Lamp Field) — show contact presence: "
            "online / offline / busy. Works via SIP subscription "
            "(presence) and requires server support."
        ),
        "history_tooltip": (
            "{timestamp} — {peer}\nDuration: {duration}\n"
            "Recording: {recording}"
        ),
    },
    "it": {
        "Online": "In linea",
        "Offline": "Non in linea",
        "Busy": "Occupato",
        "Unknown": "Sconosciuto",
        "Calls": "Chiamate",
        "Contacts": "Contatti",
        "History": "Cronologia",
        "Event log": "Registro eventi",
        "Log": "Registro",
        "Settings": "Impostazioni",
        "Menu": "Menu",
        "About": "Informazioni",
        "Exit": "Esci",
        "Contact": "Contatto",
        "Name": "Nome",
        "Number": "Numero",
        "Status": "Stato",
        "Time": "Ora",
        "Duration": "Durata",
        "Cancel": "Annulla",
        "Save": "Salva",
        "Yes": "Sì",
        "No": "No",
        "Delete": "Elimina",
        "Edit…": "Modifica…",
        "Delete contact": "Elimina contatto",
        "Delete contact {num}?": "Eliminare il contatto {num}?",
        "Delete account": "Elimina account",
        "Delete account {user}?": "Eliminare l'account {user}?",
        "About Siphon": "Informazioni su Siphon",
        "about_html": (
            "<h3>Siphon 1.0</h3>"
            "<p>Softphone SIP basato su baresip per Debian.</p>"
        ),
        "Close window": "Chiusura finestra",
        "What should happen when the window is closed?": (
            "Cosa fare alla chiusura della finestra?"
        ),
        "Next time the window will behave this way.": (
            "La prossima volta la finestra si comporterà in questo modo."
        ),
        "Quit application": "Esci dall'applicazione",
        "Minimize to tray": "Riduci a icona nel vassoio",
        "Dial number or sip:user@host": "Numero o sip:user@host",
        "Call": "Chiama",
        "Answer (F2)": "Rispondi (F2)",
        "Hang up (F4)": "Riaggancia (F4)",
        "Transfer call": "Trasferisci chiamata",
        "Choose a contact from the address book": (
            "Scegli un contatto dalla rubrica"
        ),
        "number to transfer": "numero a cui trasferire",
        "Transfer": "Trasferisci",
        "Hold (during a call)": "Metti in attesa (durante una chiamata)",
        "Unhold": "Riprendi",
        "Mute microphone (during a call)": (
            "Disattiva microfono (durante una chiamata)"
        ),
        "Unmute microphone": "Attiva microfono",
        "Do not disturb": "Non disturbare",
        "Do not disturb: on": "Non disturbare: attivo",
        "Record call": "Registra chiamata",
        "Stop recording": "Ferma registrazione",
        "Connection status": "Stato connessione",
        "Active account": "Account attivo",
        "No accounts": "Nessun account",
        "Contacts…": "Contatti…",
        "Incoming call: {peer}": "Chiamata in arrivo: {peer}",
        "Outgoing call: {peer}": "Chiamata in uscita: {peer}",
        "In call: {peer}": "In chiamata: {peer}",
        "Transferring call: {peer}": "Trasferimento chiamata: {peer}",
        "Settings — Account": "Impostazioni — Account",
        "Server (Asterisk)": "Server (Asterisk)",
        "Login / number": "Login / numero",
        "Password": "Password",
        "Outbound proxy": "Outbound proxy",
        "Registration interval, s": "Intervallo registrazione, s",
        "Transport": "Trasporto",
        "Answer mode": "Risposta chiamate",
        "Manual": "Manuale",
        "Automatic": "Automatico",
        "Microphone": "Microfono",
        "Microphone for calls": "Microfono per le chiamate",
        "Output device": "Uscita audio",
        "Speakers or headphones for calls": (
            "Altoparlanti o cuffie per le chiamate"
        ),
        "Language": "Lingua",
        "Run at login": "Avvia all'accesso",
        "Record calls automatically": "Registra automaticamente le chiamate",
        "Ask on first close": "Chiedi alla prima chiusura",
        "Save and connect": "Salva e connetti",
        "Remove this account from the list; the password in keyring is kept": (
            "Rimuovi questo account dall'elenco; la password nel "
            "portachiavi non viene eliminata"
        ),
        "Not connected": "non connesso",
        "System default (ALSA)": "Predefinito di sistema (ALSA)",
        "System default (PipeWire/Pulse)": (
            "Predefinito di sistema (PipeWire/Pulse)"
        ),
        "{value} (unavailable)": "{value} (non disponibile)",
        "Search by name or number": "Cerca per nome o numero",
        "Number or SIP address": "Numero o indirizzo SIP",
        "Show status (BLF)": "Mostra stato (BLF)",
        "Statuses (BLF)": "Stati (BLF)",
        "blf_help": (
            "BLF (Busy Lamp Field) — mostra la presenza dell'interlocutore: "
            "in linea / non disponibile / occupato. Funziona tramite "
            "sottoscrizione SIP (presence), richiede il supporto del server."
        ),
        "Add contact": "Aggiungi contatto",
        "Edit selected contact": "Modifica contatto selezionato",
        "Delete selected contact": "Elimina contatto selezionato",
        "New contact": "Nuovo contatto",
        "Edit contact": "Modifica contatto",
        "Call again": "Richiama",
        "Open recording": "Apri registrazione",
        "Call recording": "Registrazione chiamata",
        "answered": "risposta",
        "missed": "persa",
        "outgoing": "in uscita",
        "failed": "nessuna risposta",
        "history_tooltip": (
            "{timestamp} — {peer}\nDurata: {duration}\n"
            "Registrazione: {recording}"
        ),
        "none": "nessuna",
        "registered ({mode}, {code} {reason})": (
            "registrato ({mode}, {code} {reason})"
        ),
        "registration error: {code} {reason}": (
            "errore di registrazione: {code} {reason}"
        ),
        "registered": "registrato",
        "registration error": "errore di registrazione",
        "registration error: {param}": (
            "errore di registrazione: {param}"
        ),
        "connecting…": "connessione…",
        "restarting…": "riavvio…",
        "baresip not found or failed to start": (
            "baresip non trovato o impossibile avviarlo"
        ),
        "starting, waiting for registration…": (
            "avviato, in attesa di registrazione…"
        ),
        "baresip failed to start": "errore di avvio di baresip",
        "waiting for baresip…": "in attesa di baresip…",
        "enter login and domain": "inserisci login e dominio",
        "no contacts yet — add one with +": (
            "nessun contatto — aggiungine uno con +"
        ),
        "nothing found": "nessun risultato",
        "call history is empty": "cronologia chiamate vuota",
        "Number or address": "Numero o indirizzo",
        "Unsaved changes": "Modifiche non salvate",
        "Close settings without saving?": (
            "Chiudere le impostazioni senza salvare?"
        ),
        "error writing call history: {exc}": (
            "errore di scrittura della cronologia chiamate: {exc}"
        ),
        "nothing to delete": "niente da eliminare",
        "already not in list": "già assente dall'elenco",
        "account removed": "account eliminato",
        "Show window": "Mostra finestra",
        "Answer call": "Rispondi alla chiamata",
        "Hang up calls": "Termina chiamate",
        "incoming call": "chiamata in arrivo",
        "outgoing call": "chiamata in uscita",
        "do not disturb": "non disturbare",
        "in a call": "in chiamata",
        "ready for calls": "pronto per le chiamate",
        "event {etype}": "evento {etype}",
        "incoming call: {peer}": "chiamata in arrivo: {peer}",
        "outgoing call: {peer}": "chiamata in uscita: {peer}",
        "call ended": "chiamata terminata",
        "transfer call: {peer}": "trasferimento chiamata: {peer}",
        "transfer failed: {param}": "trasferimento non riuscito: {param}",
        "status: {status}": "stato: {status}",
        "presence not sent: no connection to baresip": (
            "presence non inviato: nessuna connessione a baresip"
        ),
        "account: {name} ({user})": "account: {name} ({user})",
        "account removed from list: {user}": (
            "account rimosso dall'elenco: {user}"
        ),
        "contact status {number}: {status}": (
            "stato contatto {number}: {status}"
        ),
        "BLF enabled (applies after reconnect)": (
            "BLF attivo (verrà applicato alla riconnessione)"
        ),
        "BLF disabled (applies after reconnect)": (
            "BLF disattivato (verrà applicato alla riconnessione)"
        ),
        "contact added: {num}": "contatto aggiunto: {num}",
        "contact updated: {num}": "contatto aggiornato: {num}",
        "contact deleted: {number}": "contatto eliminato: {number}",
        "select a contact in the list first, then edit it": (
            "seleziona prima un contatto nell'elenco, poi modificalo"
        ),
        "recording for this call not found": (
            "registrazione di questa chiamata non trovata"
        ),
        "Settings → Call recording": "Impostazioni → Registrazione chiamate",
        "Settings → Interface": "Impostazioni → Interfaccia",
        "hold is available only during a call": (
            "l'attesa è disponibile solo durante una chiamata"
        ),
        "hold enabled": "attesa attiva",
        "hold released": "attesa disattivata",
        "mute is available only during a call": (
            "il mute è disponibile solo durante una chiamata"
        ),
        "microphone muted": "microfono disattivato",
        "microphone unmuted": "microfono attivato",
        "transfer is available only during an active call": (
            "il trasferimento è disponibile solo durante una chiamata attiva"
        ),
        "transfer call to {target}": "trasferimento chiamata a {target}",
        "DTMF: {seq}": "DTMF: {seq}",
        "recording: {name}": "registrazione: {name}",
        "saved: {path}": "salvato: {path}",
        "recording empty": "registrazione vuota",
        "PipeWire/recording source unavailable": (
            "PipeWire/sorgente di registrazione non disponibile"
        ),
        "failed to start recording: {exc}": (
            "impossibile avviare la registrazione: {exc}"
        ),
        "recording failed": "avvio registrazione non riuscito",
        "error sending {command}: {exc}": "errore invio {command}: {exc}",
        "error: {data}": "errore: {data}",
        "baresip started, pid={pid}": "baresip avviato, pid={pid}",
        "baresip exited immediately after start: port busy or config error (see baresip.log)": (
            "baresip terminato subito dopo l'avvio: porta occupata "
            "o errore di configurazione (vedi baresip.log)"
        ),
        "baresip config error: {exc}": (
            "errore scrittura configurazione baresip: {exc}"
        ),
        "contacts save error: {exc}": (
            "errore salvataggio contatti: {exc}"
        ),
        "baresip start error: {exc}": "errore avvio baresip: {exc}",
        "registration: {status}": "registrazione: {status}",
        "DND saved, but baresip is not connected": (
            "DND salvato, ma baresip non è connesso"
        ),
        "DND: on": "DND: attivo",
        "DND: off": "DND: disattivo",
        "autostart: on": "avvio automatico: attivo",
        "autostart: off": "avvio automatico: disattivo",
        "Siphon is already running": "Siphon è già avviato",
    },
}


def detect_language() -> str:
    """Определяет язык по локали системы."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = (os.environ.get(var) or "").lower()
        for code in ("ru", "it", "en"):
            if value.startswith(code):
                return code
    return "en"


def set_language(lang: str) -> None:
    global _current
    _current = lang if lang in LANGUAGES else "en"


def get_language() -> str:
    return _current


def normalize(lang: str | None) -> str:
    if lang in LANGUAGES:
        return str(lang)
    return detect_language()


def tr(key: str, **kwargs) -> str:
    """Переводит строку key на текущий язык."""
    table = TRANSLATIONS.get(_current, {})
    text = table.get(key)
    if text is None:
        text = TRANSLATIONS.get("en", {}).get(key, key)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, ValueError):
            pass
    return text
