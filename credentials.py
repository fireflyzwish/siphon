"""Безопасное хранение пароля SIP-аккаунта.

Приоритет:
  1. Secret Service (gnome-keyring / KWallet через Secret Service API), но
     только если коллекция уже разблокирована;
  2. fallback — файл настроек с правами 0600, если keyring недоступен или
     заблокирован.

Важно: при заблокированной коллекции Secret Service не пытаемся читать или
писать пароль — иначе secretstorage показывает графический запрос пароля
(gcr-prompter) и запуск приложения зависает.
"""
from __future__ import annotations

SERVICE = "Siphon"

_backend = None


def _secret_service_unlocked() -> bool:
    """Проверяет, что коллекция Secret Service существует и не заблокирована.

    Никаких операций, способных вызвать окно разблокировки, здесь нет:
    только чтение свойства is_locked().
    """
    try:
        import secretstorage
    except Exception:
        return False
    bus = None
    try:
        import secretstorage
        bus = secretstorage.dbus_init()
        # Collection(bus) читает только ярлык default-коллекции и не
        # создаёт её (в отличие от get_default_collection).
        collection = secretstorage.Collection(bus)
        return not collection.is_locked()
    except Exception:
        return False
    finally:
        if bus is not None:
            try:
                bus.close()
            except Exception:
                pass


def _get_backend():
    """Возвращает backend Secret Service или None.

    Неудачу не кэшируем: коллекция может быть разблокирована позже, и
    приложение должно переключиться на keyring, а не сидеть вечно на
    plaintext-файле. Кэшируется только успешно выбранный backend.
    """
    global _backend
    if _backend is not None:
        return _backend
    try:
        import keyring
        from keyring.backends.SecretService import Keyring as SecretKeyring
    except Exception:
        return None
    # Заблокированную коллекцию считаем недоступной: работаем через файл 0600,
    # не показывая запрос пароля keyring. Другие backend'ы (KWallet и т.п.)
    # тоже могут показывать GUI-запрос, поэтому их не перебираем.
    if not _secret_service_unlocked():
        return None
    try:
        kr = SecretKeyring()
        if not kr.viable:
            return None
        keyring.set_keyring(kr)
        _backend = kr
        return kr
    except Exception:
        _backend = None
        return None


def reset_cache() -> None:
    """Сбрасывает кэш выбранного backend'а (используется в тестах)."""
    global _backend
    _backend = None


def available() -> bool:
    return _get_backend() is not None


def load_password(account: str) -> str | None:
    kr = _get_backend()
    if kr is None or not _secret_service_unlocked():
        return None
    try:
        return kr.get_password(SERVICE, account) or None
    except Exception:
        return None


def save_password(account: str, password: str) -> bool:
    kr = _get_backend()
    if kr is None or not _secret_service_unlocked():
        return False
    try:
        if password:
            kr.set_password(SERVICE, account, password)
        else:
            try:
                kr.delete_password(SERVICE, account)
            except Exception as exc:
                # Записи нет — цель (пароля нет) уже достигнута.
                # Любой другой сбой удаления — честный False.
                try:
                    from keyring.errors import PasswordDeleteError
                except Exception:
                    PasswordDeleteError = ()  # type: ignore
                if not isinstance(exc, PasswordDeleteError):
                    return False
        return True
    except Exception:
        return False


def delete_password(account: str) -> None:
    kr = _get_backend()
    if kr is None or not _secret_service_unlocked():
        return
    try:
        kr.delete_password(SERVICE, account)
    except Exception:
        pass
