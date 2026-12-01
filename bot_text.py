"""Переводы интерфейса: русский и английский.

Русский текст остаётся в коде как есть и служит ключом перевода.
Translator умеет две вещи:

- ``texts("Вставить")`` — точный перевод строки или шаблона с полями
  ``{name}``, которые передаются аргументами;
- ``texts.apply(готовая_строка)`` — перевод уже собранного текста: сначала
  ищется точное совпадение, потом шаблоны с подстановками превращаются
  в регулярные выражения и переносят значения в английский вариант.

Второй способ нужен потому, что журнал и сообщения в Discord собираются
f-строками: переводить их на месте пришлось бы в сотне мест, а так весь
готовый текст проходит через один фильтр.
"""

import re

DEFAULT_LANGUAGE = "ru"

# Названия языков для списка в окне.
LANGUAGE_NAMES = {
    "ru": "Русский",
    "en": "English",
}

# Подпись в списке -> код языка.
LANGUAGE_BY_NAME = {
    name: code for code, name in LANGUAGE_NAMES.items()
}

# Поле шаблона вида {name}.
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def normalize_language(value):
    """Приводит значение из настроек к коду языка."""
    text = str(value or "").strip().lower()

    if text.startswith("en"):
        return "en"

    return DEFAULT_LANGUAGE


TRANSLATIONS = {
    "ru": {},
    "en": {
        # ---------- Окно ----------
        "Вставить": "Paste",
        "Модель:": "Model:",
        "Лимит ответа:": "Answer limit:",
        "Общий лимит/час:": "Hourly limit:",
        "Усилия рассуждение:": "Reasoning effort:",
        "Глубина контекста:": "Context depth:",
        "последних реплик на канал (0 - не помнить)":
            "last turns per channel (0 - do not remember)",
        "хранить на диске": "keep on disk",
        "Язык:": "Language:",
        "Журнал:": "Log:",
        "Запустить": "Start",
        "Остановить": "Stop",
        "Проверить связь": "Check connection",
        "Показать окно": "Show window",
        "Выход": "Exit",
        "не отправлять": "do not send",
        "Остановлен": "Stopped",
        "Запуск...": "Starting...",
        "Остановка...": "Stopping...",
        "Запускаем Discord-бота...": "Starting the Discord bot...",
        "Останавливаем бота...": "Stopping the bot...",
        "Бот ещё инициализируется. "
        "Остановка будет выполнена после инициализации.":
            "The bot is still initializing. It will stop after initialization.",

        # ---------- Диалоги ----------
        "Буфер обмена": "Clipboard",
        "Сначала скопируйте токен или API-ключ.":
            "Copy a token or an API key first.",
        "Нет URL": "No URL",
        "Укажите адрес API перед проверкой.":
            "Set the API address before checking.",
        "Нет API-ключа": "No API key",
        "Вставьте API-ключ перед проверкой.":
            "Paste an API key before checking.",
        "Не хватает настроек": "Missing settings",
        "Заполните Discord token, API-ключ и модель.":
            "Fill in the Discord token, the API key and the model.",
        "Неверный API URL": "Invalid API URL",
        "Адрес должен начинаться с https:// или http://.\n"
        "Пример: https://api.example.com/v1":
            "The address must start with https:// or http://.\n"
            "Example: https://api.example.com/v1",
        "Неверный лимит": "Invalid limit",
        "Лимит ответа должен быть целым числом.":
            "The answer limit must be a whole number.",
        "Укажите лимит ответа от 1 до 131072.":
            "Set the answer limit from 1 to 131072.",
        "Неверный часовой лимит": "Invalid hourly limit",
        "Часовой лимит должен быть целым числом.":
            "The hourly limit must be a whole number.",
        "Укажите часовой лимит от 1 до 100000000.":
            "Set the hourly limit from 1 to 100000000.",
        "Несовместимые лимиты": "Incompatible limits",
        "Лимит ответа не может быть больше общего часового лимита.":
            "The answer limit cannot exceed the hourly limit.",
        "Неверная глубина контекста": "Invalid context depth",
        "Глубина контекста должна быть целым числом.":
            "The context depth must be a whole number.",
        "Укажите от 0 до 100 реплик. "
        "0 полностью выключает память диалога.":
            "Set a value from 0 to 100 turns. "
            "0 turns the conversation memory off.",
        "Закрыть приложение?": "Close the application?",
        "Да - свернуть окно в трей, бот продолжит работу.\n"
        "Нет - {action}\nОтмена - оставить всё как есть.":
            "Yes - minimize to tray, the bot keeps running.\n"
            "No - {action}\nCancel - leave everything as is.",
        "остановить бота и выйти.": "stop the bot and exit.",
        "закрыть приложение.": "close the application.",
        "Сначала остановить бота, а затем закрыть приложение?":
            "Stop the bot first, then close the application?",
        "Остановить бота и закрыть приложение?":
            "Stop the bot and close the application?",
        "Язык": "Language",
        "Язык изменится после перезапуска приложения.":
            "The language will change after the application restarts.",

        # ---------- Диагностика ----------
        "Discord ping: бот не запущен": "Discord ping: the bot is not running",
        "Discord ping: подключение ещё не готово":
            "Discord ping: the connection is not ready yet",
        "Discord ping: ошибка": "Discord ping: error",
        "Discord ping: проверка...": "Discord ping: checking...",
        "API: проверка...": "API: checking...",
        "API: не проверен": "API: not checked",
        "API: ошибка - см. журнал": "API: error - see the log",
        "Discord ping: {ms} мс": "Discord ping: {ms} ms",
        "Проверка Discord: {ms} мс.": "Discord check: {ms} ms.",
        "API: ping ({ms} мс)": "API: ping ({ms} ms)",
        "API ответил успешно за {ms} мс.": "The API responded in {ms} ms.",
        "Ошибка проверки Discord: {err}": "Discord check failed: {err}",
        "Ошибка проверки API: {err}": "API check failed: {err}",
        "Не удалось создать значок в трее: {err}":
            "Could not create the tray icon: {err}",
        "Трей недоступен - сворачиваю как обычно.":
            "The tray is unavailable - minimizing as usual.",
        "Окно свёрнуто в трей. Бот продолжает работу.":
            "The window is minimized to tray. The bot keeps running.",
        "Не удалось сохранить настройки: {err}":
            "Could not save the settings: {err}",
        "Настройки загружены из {path}": "Settings loaded from {path}",

        # ---------- Ядро: картинки ----------
        "можно прикрепить не более {n} изображений за один запрос.":
            "you can attach at most {n} images per request.",
        "одно из изображений больше 10 МБ. "
        "Уменьшите его и попробуйте снова.":
            "one of the images is bigger than 10 MB. "
            "Shrink it and try again.",
        "одно из изображений больше 10 МБ.":
            "one of the images is bigger than 10 MB.",
        "Опиши, что изображено. Если на изображении есть текст, прочитай его.":
            "Describe what is shown. If there is text in the image, read it.",
        "[изображение]": "[image]",

        # ---------- Ядро: журнал ----------
        "API не принял часть параметров, перешёл на вариант {index} из "
        "{total}: {params}. Причина: {reason}":
            "The API rejected some parameters, switched to variant {index} "
            "of {total}: {params}. Reason: {reason}",
        "Не удалось сохранить контекст на диск: {err}. "
        "Продолжаю без сохранения.":
            "Could not save the context to disk: {err}. "
            "Continuing without saving.",
        "Старая история диалогов: удалено {removed} файлов{suffix}.":
            "Old conversation history: removed {removed} files{suffix}.",
        ", не удалось удалить {failed}": ", failed to remove {failed}",
        "Не удалось почистить старую историю: {err}":
            "Could not prune the old history: {err}",
        "Внимание: часовой лимит превышен на {n} токенов. "
        "Входной запрос мог занять больше резерва.":
            "Warning: the hourly limit is exceeded by {n} tokens. "
            "The prompt may have taken more than the reserve.",
        "Подключён: {user}": "Connected: {user}",
        "Бот успешно подключился. Модель: {model}":
            "The bot connected successfully. Model: {model}",
        "Память диалога: {depth} последних реплик на канал.":
            "Conversation memory: the last {depth} turns per channel.",
        "Память диалога: {depth} последних реплик на канал, "
        "сохраняется на диске.":
            "Conversation memory: the last {depth} turns per channel, "
            "saved to disk.",
        "Память диалога: {n} реплик на канал":
            "Conversation memory: {n} turns per channel",
        "Память диалога: {n} реплик на канал, на диске":
            "Conversation memory: {n} turns per channel, on disk",
        "Память диалога: выключена": "Conversation memory: off",
        ", сохраняется на диске": ", saved to disk",
        "Память диалога выключена.": "The conversation memory is off.",
        "{mention}, Команда 'ping' временно недоступна. "
        "Попробуйте через {sec} сек.":
            "{mention}, the 'ping' command is temporarily unavailable. "
            "Try again in {sec} sec.",
        "{ms} мс": "{ms} ms",
        "пока не измерен": "not measured yet",
        "доступен ({ms} мс)": "available ({ms} ms)",
        "ошибка - подробности в журнале приложения":
            "error - see the application log",
        "Ошибка проверки API из Discord: {err}":
            "API check from Discord failed: {err}",
        "Не удалось отправить результат ping: {err}":
            "Could not send the ping result: {err}",
        "Ошибка загрузки изображения: {err}": "Image download failed: {err}",
        "{mention}, не удалось загрузить изображение.":
            "{mention}, could not download the image.",
        "{mention}, напишите вопрос после упоминания "
        "или прикрепите изображение.":
            "{mention}, write a question after the mention "
            "or attach an image.",
        "Получен вопрос от {author}": "Question from {author}",
        "{mention}, часовой лимит токенов исчерпан. "
        "Попробуйте примерно через {minutes} мин.":
            "{mention}, the hourly token limit is exhausted. "
            "Try again in about {minutes} min.",
        "Запрос отклонён: часовой лимит исчерпан.":
            "Request rejected: the hourly token limit is exhausted.",
        "Извините, произошла ошибка": "Sorry, something went wrong",
        "Общий расход за последние 60 минут "
        "(запрос + ответ + изображения): {used}/{limit} токенов.":
            "Total usage over the last 60 minutes "
            "(prompt + completion + images): {used}/{limit} tokens.",
        "Токены: запрос - {prompt}, ответ - {completion}, всего - {total}":
            "Tokens: prompt - {prompt}, completion - {completion}, "
            "total - {total}",
        "Ошибка Api: {err}": "API error: {err}",
        "Не удалось отправить ошибку в Discord: {err}":
            "Could not send the error to Discord: {err}",
        "Ответ успешно отправлен в Discord.": "The answer was sent to Discord.",
        "Ошибка отправки в Discord: {err}": "Discord send failed: {err}",
        "Discord отклонил токен. Проверьте Discord token.":
            "Discord rejected the token. Check the Discord token.",
        "Discord требует включить привилегированный интент. "
        "Откройте https://discord.com/developers/applications, "
        "выберите своё приложение -> Bot -> Privileged Gateway Intents "
        "и включите MESSAGE CONTENT INTENT, затем сохраните и "
        "перезапустите бота.":
            "Discord requires a privileged intent. Open "
            "https://discord.com/developers/applications, pick your "
            "application -> Bot -> Privileged Gateway Intents, enable "
            "MESSAGE CONTENT INTENT, save and restart the bot.",
        "Ошибка Discord: {err}": "Discord error: {err}",
        "Работа Discord-бота завершена.": "The Discord bot has stopped.",
        "Критическая ошибка: {err}": "Critical error: {err}",

        # ---------- Персона ----------
        "Ты отвечаешь понятно, кратко и на языке пользователя. ":
            "You answer clearly, briefly and in the user's language. ",

        # ---------- Консольный режим ----------
        "Версия: {v}": "Version: {v}",
        "Не задана переменная окружения DISCORD_TOKEN":
            "The DISCORD_TOKEN environment variable is not set",
        "Не задана переменная окружения API_KEY":
            "The API_KEY environment variable is not set",
        "Переменная API_MODEL не должна быть пустой":
            "The API_MODEL variable must not be empty",
        "Переменная API_BASE_URL не должна быть пустой":
            "The API_BASE_URL variable must not be empty",
        "MAX_OUTPUT_TOKENS, HOURLY_TOKEN_LIMIT и CONTEXT_DEPTH "
        "должны быть целыми числами":
            "MAX_OUTPUT_TOKENS, HOURLY_TOKEN_LIMIT and CONTEXT_DEPTH "
            "must be whole numbers",
        "MAX_OUTPUT_TOKENS должен быть от 1 до 131072":
            "MAX_OUTPUT_TOKENS must be from 1 to 131072",
        "HOURLY_TOKEN_LIMIT должен быть от 1 до 100000000":
            "HOURLY_TOKEN_LIMIT must be from 1 to 100000000",
        "MAX_OUTPUT_TOKENS не может быть больше HOURLY_TOKEN_LIMIT":
            "MAX_OUTPUT_TOKENS cannot exceed HOURLY_TOKEN_LIMIT",
        "CONTEXT_DEPTH должен быть от 0 до {max}":
            "CONTEXT_DEPTH must be from 0 to {max}",
        "Модель: {model}": "Model: {model}",
        "Лимит ответа: {n}": "Answer limit: {n}",
        "Общий лимит в час: {n}": "Hourly limit: {n}",
        "выключена": "off",
        ", на диске": ", on disk",
        "Для остановки нажмите Ctrl+C.": "Press Ctrl+C to stop.",
        "\nРабота бота остановлена пользователем.":
            "\nThe bot was stopped by the user.",
    },
}


def _build_pattern(template):
    """Превращает шаблон с полями в регулярное выражение."""
    parts = []
    names = []
    position = 0

    for match in PLACEHOLDER.finditer(template):
        parts.append(re.escape(template[position:match.start()]))

        name = match.group(1)
        parts.append(f"(?P<{name}>.+?)")
        names.append(name)

        position = match.end()

    if not names:
        return None

    parts.append(re.escape(template[position:]))

    return re.compile("^" + "".join(parts) + "$", re.S)


class Translator:
    """Переводит русский текст на выбранный язык."""

    def __init__(self, language=DEFAULT_LANGUAGE):
        self.language = normalize_language(language)
        self.table = TRANSLATIONS.get(self.language, {})

        # Шаблоны с полями: список (регулярка, английский шаблон).
        self.patterns = []

        for russian, english in self.table.items():
            if "{" not in russian:
                continue

            pattern = _build_pattern(russian)

            if pattern is not None:
                self.patterns.append((pattern, english))

    def __call__(self, russian, **values):
        """Переводит строку или шаблон с подстановками."""
        template = self.table.get(russian, russian)

        if not values:
            return template

        try:
            return template.format(**values)

        except (KeyError, IndexError):
            # Не хватает полей: лучше показать как есть, чем упасть.
            return template

    def apply(self, text):
        """Переводит уже собранный текст, если он есть в словаре."""
        if not text or self.language == DEFAULT_LANGUAGE:
            return text

        exact = self.table.get(text)

        if exact is not None:
            return exact

        for pattern, english in self.patterns:
            match = pattern.match(text)

            if match is None:
                continue

            try:
                return english.format(**match.groupdict())

            except (KeyError, IndexError):
                return text

        return text
