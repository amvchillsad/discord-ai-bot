"""Сохранение настроек между запусками.

Файл лежит в %APPDATA%\\discord_ai_bot\\config.json
(на Linux и macOS - в ~/.config/discord_ai_bot/config.json).

Токены (Discord token и API-ключ) на Windows шифруются через
DPAPI: расшифровать их сможет только тот же пользователь
на том же компьютере. Остальные настройки хранятся как текст.
"""

import base64
import ctypes
import json
import os
import re
import sys
import time

try:
    from ctypes import wintypes

except (ImportError, ValueError):
    # На Linux и Termux ctypes.wintypes не импортируется:
    # ValueError: _type_ 'v' not supported (CPython issue 16396).
    # DPAPI там всё равно выключен, но DATA_BLOB объявляется всегда.
    class _WinTypes:
        DWORD = ctypes.c_ulong
        BOOL = ctypes.c_long
        LPCWSTR = ctypes.c_wchar_p
        LPWSTR = ctypes.c_wchar_p

    wintypes = _WinTypes


APP_DIR_NAME = "discord_ai_bot"
CONFIG_FILENAME = "config.json"

# Папки прошлых версий: сюда можно вписать имена, из которых
# настройки нужно перенести один раз.
LEGACY_APP_DIR_NAMES = ()

# Ключи прошлых версий, которым нужно новое имя.
LEGACY_KEYS = {}

# Что именно сохраняем между запусками.
PERSISTED_KEYS = (
    "discord_token",
    "api_key",
    "model",
    "base_url",
    "reasoning_effort",
    "max_tokens",
    "hourly_tokens",
    "context_depth",
    "context_persist",
    "language",
)

# Эти поля шифруются, остальные лежат открытым текстом.
SECRET_KEYS = ("discord_token", "api_key")

DPAPI_PREFIX = "dpapi:"
PLAIN_PREFIX = "plain:"

CRYPTPROTECT_UI_FORBIDDEN = 0x1


# ---------- Обёртка над DPAPI ----------

class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


DPAPI_AVAILABLE = sys.platform == "win32"

if DPAPI_AVAILABLE:
    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL

    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL

    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _make_blob(data):
    """Кладёт байты в DATA_BLOB и держит буфер живым."""
    buffer = ctypes.create_string_buffer(data, len(data))

    blob = DATA_BLOB(
        len(data),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)),
    )

    # Без этой ссылки Python может освободить буфер раньше времени.
    blob._buffer = buffer
    return blob


def _blob_to_bytes(blob):
    return ctypes.string_at(blob.pbData, blob.cbData)


def _run_dpapi(data, encrypt):
    """Шифрует или расшифровывает байты через DPAPI."""
    blob_in = _make_blob(data)
    blob_out = DATA_BLOB()

    if encrypt:
        ok = _crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            "discord_ai_bot",
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
    else:
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )

    if not ok:
        raise OSError(
            "DPAPI вернул ошибку "
            f"{ctypes.get_last_error() or 'без кода'}"
        )

    try:
        return _blob_to_bytes(blob_out)

    finally:
        if blob_out.pbData:
            _kernel32.LocalFree(blob_out.pbData)


def encode_secret(text):
    """Превращает токен в строку для JSON."""
    if not text:
        return ""

    if DPAPI_AVAILABLE:
        try:
            protected = _run_dpapi(text.encode("utf-8"), encrypt=True)
            encoded = base64.b64encode(protected).decode("ascii")
            return DPAPI_PREFIX + encoded

        except OSError:
            # Если DPAPI недоступен - сохраняем хотя бы открытым текстом.
            pass

    return PLAIN_PREFIX + text


def decode_secret(value):
    """Достаёт токен обратно из строки JSON."""
    if not value:
        return ""

    if value.startswith(DPAPI_PREFIX):
        if not DPAPI_AVAILABLE:
            return ""

        try:
            protected = base64.b64decode(
                value[len(DPAPI_PREFIX):]
            )
            return _run_dpapi(
                protected,
                encrypt=False
            ).decode("utf-8", "replace")

        except (OSError, ValueError):
            # Чужой пользователь, другой компьютер или битый файл.
            return ""

    if value.startswith(PLAIN_PREFIX):
        return value[len(PLAIN_PREFIX):]

    # Файл из старой версии без метки.
    return value


# ---------- Файл настроек ----------

def _config_path_for(dir_name):
    """Собирает путь к файлу настроек в папке с указанным именем."""
    base = os.environ.get("APPDATA")

    if not base:
        base = os.path.join(
            os.path.expanduser("~"),
            ".config"
        )

    return os.path.join(
        base,
        dir_name,
        CONFIG_FILENAME
    )


def config_path():
    """Полный путь к файлу настроек."""
    return _config_path_for(APP_DIR_NAME)


def legacy_config_paths():
    """Пути к файлам настроек прошлых названий приложения."""
    return [
        _config_path_for(name)
        for name in LEGACY_APP_DIR_NAMES
    ]


def read_settings_file(path):
    """Читает один файл настроек. При ошибке вернёт пустой словарь."""
    try:
        # utf-8-sig заодно съедает BOM, если файл правили
        # блокнотом или PowerShell.
        with open(path, "r", encoding="utf-8-sig") as handle:
            raw = json.load(handle)

    except (OSError, ValueError):
        return {}

    if not isinstance(raw, dict):
        return {}

    settings = {}

    for key, value in raw.items():
        if not isinstance(value, str):
            continue

        # Поля прошлых версий переезжают на новые имена.
        key = LEGACY_KEYS.get(key, key)

        if key not in PERSISTED_KEYS:
            continue

        if key in SECRET_KEYS:
            settings[key] = decode_secret(value)

        else:
            settings[key] = value

    return settings


def load_settings():
    """Читает сохранённые настройки, перенося файл из старой папки.

    Если нового файла ещё нет, а прежний остался - настройки
    берутся из него и сразу переписываются на новое место.
    """
    settings = read_settings_file(config_path())

    if settings:
        return settings

    for legacy_path in legacy_config_paths():
        legacy_settings = read_settings_file(legacy_path)

        if not legacy_settings:
            continue

        try:
            save_settings(legacy_settings)

        except OSError:
            # Перенести не удалось - но найденное всё равно вернём.
            pass

        return legacy_settings

    return {}


def save_settings(settings):
    """Записывает настройки на диск и возвращает путь к файлу."""
    path = config_path()
    folder = os.path.dirname(path)

    if folder:
        os.makedirs(folder, exist_ok=True)

    payload = {}

    for key in PERSISTED_KEYS:
        value = str(settings.get(key, "") or "")

        if key in SECRET_KEYS:
            payload[key] = encode_secret(value)

        else:
            payload[key] = value

    # Пишем во временный файл и подменяем целиком,
    # чтобы не потерять настройки при сбое посередине записи.
    tmp_path = path + ".tmp"

    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(
            payload,
            handle,
            ensure_ascii=False,
            indent=2
        )

    os.replace(tmp_path, path)
    return path


# ---------- История диалогов на диске ----------

CONTEXT_DIR_NAME = "context"
CONTEXT_FILE_VERSION = 1

# Сколько файлов истории держим и как долго.
MAX_CONTEXT_FILES = 500
CONTEXT_MAX_AGE_DAYS = 30


def context_dir():
    """Папка с историей диалогов (рядом с файлом настроек)."""
    return os.path.join(
        os.path.dirname(config_path()),
        CONTEXT_DIR_NAME
    )


def _safe_context_name(context_key):
    """Имя файла из ключа канала: channel:123 -> channel_123.json."""
    safe = re.sub(r"[^0-9A-Za-z_-]", "_", str(context_key))
    return safe + ".json"


def context_path(context_key):
    """Полный путь к файлу истории одного канала."""
    return os.path.join(
        context_dir(),
        _safe_context_name(context_key)
    )


def _make_private(folder):
    """Прячет папку от других пользователей на Linux.

    На Windows chmod меняет только признак «только чтение»,
    поэтому вызов безвреден и просто игнорируется.
    """
    try:
        os.chmod(folder, 0o700)

    except OSError:
        pass


def read_context(context_key):
    """Читает историю канала. При любой проблеме вернёт пустой список."""
    try:
        with open(
            context_path(context_key),
            "r",
            encoding="utf-8-sig"
        ) as handle:
            raw = json.load(handle)

    except (OSError, ValueError):
        return []

    if not isinstance(raw, dict):
        return []

    entries = raw.get("entries")

    if not isinstance(entries, list):
        return []

    result = []

    for item in entries:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content")

        if role not in ("user", "assistant"):
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        result.append(
            {
                "role": role,
                "content": content,
            }
        )

    return result


def save_context(context_key, entries):
    """Пишет историю канала на диск и возвращает путь к файлу."""
    folder = context_dir()
    os.makedirs(folder, exist_ok=True)
    _make_private(folder)

    path = os.path.join(
        folder,
        _safe_context_name(context_key)
    )

    payload = {
        "version": CONTEXT_FILE_VERSION,
        "saved_at": time.time(),
        "entries": list(entries),
    }

    # Как и настройки: сначала временный файл, потом подмена,
    # чтобы обрыв записи не оставил битый JSON.
    tmp_path = path + ".tmp"

    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(
            payload,
            handle,
            ensure_ascii=False
        )

    os.replace(tmp_path, path)

    try:
        os.chmod(path, 0o600)

    except OSError:
        pass

    return path


def prune_context(
    max_files=MAX_CONTEXT_FILES,
    max_age_days=CONTEXT_MAX_AGE_DAYS
):
    """Удаляет старую историю: по возрасту и по количеству файлов.

    Возвращает (удалено, ошибок) - пригодится для журнала.
    """
    folder = context_dir()

    if not os.path.isdir(folder):
        return 0, 0

    try:
        names = os.listdir(folder)

    except OSError:
        return 0, 1

    now = time.time()
    fresh = []
    removed = 0
    errors = 0

    for name in names:
        if not name.endswith(".json"):
            continue

        path = os.path.join(folder, name)

        try:
            modified_at = os.stat(path).st_mtime

        except OSError:
            continue

        if (
            max_age_days
            and now - modified_at > max_age_days * 86400
        ):
            try:
                os.remove(path)
                removed += 1

            except OSError:
                errors += 1

            continue

        fresh.append((modified_at, path))

    # Файлов больше лимита - оставляем самые свежие.
    if max_files and len(fresh) > max_files:
        fresh.sort(key=lambda item: item[0])

        for _, path in fresh[:len(fresh) - max_files]:
            try:
                os.remove(path)
                removed += 1

            except OSError:
                errors += 1

    return removed, errors
