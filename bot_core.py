import asyncio
import base64
import math
import os
import time
from collections import deque

import discord
from openai import AsyncOpenAI, BadRequestError

# Настройки и хранилище истории диалогов.
import bot_config
import bot_text
from bot_text import Translator


BASE_URL = "https://api.deepseek.com/anthropic"

# Версия приложения: показывается в заголовке окна и в консоли.
VERSION = "1.1.0"

SUPPORTED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/bmp",
    "image/heic",
    "image/heif",
}

IMAGE_TYPES_BY_EXTENSION = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGES_PER_REQUEST = 3

# Сколько каналов помним одновременно. Когда лимит превышен,
# самый старый канал забывается целиком.
MAX_HISTORY_CHANNELS = 200

# Сколько символов одной реплики попадает в историю.
HISTORY_ENTRY_CHARS = 600

# Предел глубины памяти, который можно задать в настройках.
MAX_CONTEXT_DEPTH = 100


def estimate_tokens(text):
    """Грубая оценка токенов по длине текста.

    Для русского текста это примерно три символа на токен -
    точности хватает, чтобы зарезервировать место под запрос.
    """
    if not text:
        return 0

    return max(1, len(text) // 3)

# Особые пользователи: Discord user ID -> инструкция для модели.
# ID не меняется при смене ника, поэтому это надёжнее имени.
#
# Как узнать ID:
#   1. Discord -> Настройки -> Advanced -> включить Developer Mode.
#   2. ПКМ по нику -> «Копировать ID».
#   3. Вставить число сюда.
# Пример:
#   123456789012345678: (
#       "Это мой друг, отвечай ему проще."
#   ),
SPECIAL_USERS = {}

async def build_user_content(message, user_text):
    """Создаёт текстовый или мультимодальный запрос для api."""
    image_attachments = []

    for attachment in message.attachments:
        mime_type = attachment.content_type

        if mime_type not in SUPPORTED_IMAGE_TYPES:
            extension = os.path.splitext(
                attachment.filename
            )[1].lower()

            mime_type = IMAGE_TYPES_BY_EXTENSION.get(extension)

        if mime_type in SUPPORTED_IMAGE_TYPES:
            image_attachments.append((attachment, mime_type))

    # Если изображений нет, возвращаем обычный текст.
    if not image_attachments:
        return user_text or None

    if len(image_attachments) > MAX_IMAGES_PER_REQUEST:
        raise ValueError(
            TEXT.apply(
                "можно прикрепить не более "
                f"{MAX_IMAGES_PER_REQUEST} изображений за один запрос."
            )
        )

    for attachment, mime_type in image_attachments:
        if attachment.size > MAX_IMAGE_BYTES:
            raise ValueError(
                TEXT.apply(
                    "одно из изображений больше 10 МБ. "
                    "Уменьшите его и попробуйте снова."
                )
            )

    content = [
        {
            "type": "text",
            "text": (
                user_text
                or TEXT.apply(
                    "Опиши, что изображено. "
                    "Если на изображении есть текст, прочитай его."
                )
            ),
        }
    ]

    for attachment, mime_type in image_attachments:
        image_bytes = await attachment.read()

        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise ValueError(
                TEXT.apply("одно из изображений больше 10 МБ.")
            )

        encoded_image = base64.b64encode(
            image_bytes
        ).decode("ascii")

        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": (
                        f"data:{mime_type};base64,{encoded_image}"
                    ),
                },
            }
        )

    return content


def label_with_author(user_content, display_name):
    """Подписывает текущее сообщение именем автора в общем канале.

    История диалога хранится с именами, поэтому текущая реплика
    должна быть подписана так же - иначе модель не понимает,
    кто именно к ней обращается.
    """
    if not display_name:
        return user_content

    prefix = f"{display_name}: "

    if isinstance(user_content, str):
        return prefix + user_content

    if not isinstance(user_content, list):
        return user_content

    # Мультимодальный запрос: подписываем текстовую часть,
    # картинки оставляем как есть.
    labelled = []

    for part in user_content:
        if (
            isinstance(part, dict)
            and part.get("type") == "text"
        ):
            labelled.append(
                {
                    "type": "text",
                    "text": prefix + str(part.get("text", "")),
                }
            )

        else:
            labelled.append(part)

    return labelled


def stop_bot(runtime):
    """Просит Discord-бота завершить работу."""
    runtime["stop_requested"] = True

    loop = runtime.get("loop")
    client = runtime.get("client")

    if (
        loop is None
        or client is None
        or not loop.is_running()
    ):
        return False

    try:
        asyncio.run_coroutine_threadsafe(
            client.close(),
            loop
        )
        return True

    except RuntimeError:
        return False


def get_discord_ping(runtime, timeout=3):
    """Возвращает Discord ping в миллисекундах или None."""
    loop = runtime.get("loop")
    client = runtime.get("client")

    if (
        loop is None
        or client is None
        or client.is_closed()
        or not loop.is_running()
    ):
        return None

    async def read_latency():
        if not client.is_ready():
            return None

        latency = client.latency

        if not math.isfinite(latency):
            return None

        return max(0, round(latency * 1000))

    future = asyncio.run_coroutine_threadsafe(
        read_latency(),
        loop
    )

    return future.result(timeout=timeout)

def check_api(api_key, base_url=BASE_URL):
    """Проверяет API без генерации и возвращает время ответа."""
    async def check():
        api_client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=10.0,
            max_retries=0,
        )

        try:
            await api_client.models.list()
        finally:
            await api_client.close()

    started_at = time.perf_counter()
    asyncio.run(check())

    return round(
        (time.perf_counter() - started_at) * 1000
    )


# Признаки того, что 400 вызван именно неизвестным параметром.
PARAMETER_HINTS = (
    "parameter",
    "argument",
    "param",
    "unknown",
    "unsupported",
    "unrecognized",
    "not supported",
    "extra input",
    "параметр",
    "неизвестн",
)


def error_mentions_parameters(error, extra):
    """Отличает отказ из-за параметров от остальных ошибок запроса.

    Так мы не перебираем варианты трижды, когда провайдер
    ругается на ключ, модель или размер запроса.
    """
    text = str(error).lower()

    if any(name.lower() in text for name in extra):
        return True

    return any(hint in text for hint in PARAMETER_HINTS)


def build_request_variants(request_limit, reasoning_effort):
    """Собирает наборы параметров: от самого богатого к самому совместимому.

    Порядок важен: сначала пробуем всё, что выбрал пользователь,
    и только при отказе провайдера упрощаем запрос.
    """
    variants = []

    if reasoning_effort:
        variants.append(
            {
                "max_completion_tokens": request_limit,
                "reasoning_effort": reasoning_effort,
            }
        )

    variants.append({"max_completion_tokens": request_limit})
    variants.append({"max_tokens": request_limit})

    unique_variants = []

    for variant in variants:
        if variant not in unique_variants:
            unique_variants.append(variant)

    return unique_variants


async def create_completion(
    client,
    model,
    messages,
    request_limit,
    reasoning_effort="",
    state=None,
    emit=None,
):
    """Запрашивает ответ, отступая от параметров, которых нет у провайдера.

    Часть OpenAI-совместимых серверов отвечает 400 на reasoning_effort
    или на max_completion_tokens. Поэтому перебираем варианты
    build_request_variants, а номер рабочего запоминаем в state,
    чтобы не перебирать его заново на каждом запросе.
    """
    variants = build_request_variants(
        request_limit,
        reasoning_effort
    )

    if state is None:
        state = {}

    start_index = state.get("variant_index", 0)

    if not 0 <= start_index < len(variants):
        start_index = 0

    last_error = None

    for index in range(start_index, len(variants)):
        extra = variants[index]

        try:
            completion = await client.chat.completions.create(
                model=model,
                messages=messages,
                **extra,
            )

        except BadRequestError as error:
            if not error_mentions_parameters(error, extra):
                # 400 не про параметры: ключ, модель или размер
                # запроса - упрощать набор бессмысленно.
                raise

            # Этот набор параметров провайдер не понял -
            # пробуем более совместимый.
            last_error = error
            continue

        if (
            index > 0
            and state.get("variant_index") != index
            and emit is not None
        ):
            # Причина отказа: без неё непонятно, что именно
            # не понравилось провайдеру.
            reason = " ".join(
                str(last_error).split()
            )

            if len(reason) > 220:
                reason = reason[:220] + "…"

            emit(
                "log",
                "API не принял часть параметров, "
                f"перешёл на вариант {index + 1} "
                f"из {len(variants)}: "
                f"{', '.join(extra)}. "
                f"Причина: {reason}"
            )

        state["variant_index"] = index
        return completion

    raise last_error


def bot_worker(settings, runtime, emit):
    """Запускает бота. Выполняется в отдельном потоке приложения."""

    # Язык журнала и сообщений в Discord. Готовый текст проходит
    # через переводчик, поэтому отдельные строки править не нужно.
    texts = Translator(settings.get("language"))

    raw_emit = emit

    def emit(event_type, text):
        raw_emit(
            event_type,
            texts.apply(text) if text else text
        )

    async def run_bot():
        loop = asyncio.get_running_loop()
        runtime["loop"] = loop

        intents = discord.Intents.default()
        intents.message_content = True

        client = discord.Client(intents=intents)
        runtime["client"] = client

        api_client = AsyncOpenAI(
            api_key=settings["api_key"],

            # Если приложение передало адрес - используем его.
            # Иначе оставляем стандартный BASE_URL.
            base_url=settings.get("base_url", BASE_URL),
        )

        # Пустая строка означает «не отправлять reasoning_effort вообще».
        reasoning_effort = str(
            settings.get("reasoning_effort") or ""
        ).strip()

        # Здесь create_completion запоминает, какой набор
        # параметров принимает провайдер.
        request_state = {}

        # Записи: время запроса и его полный расход токенов.
        hourly_usage = deque()
        hourly_usage_lock = asyncio.Lock()

        # История диалога: ключ (канал или ЛС) -> последние реплики.
        # По умолчанию хранится в памяти, но может переживать
        # перезапуск - тогда она лежит в папке context рядом
        # с файлом настроек.
        try:
            context_depth = int(settings.get("context_depth") or 0)

        except (TypeError, ValueError):
            context_depth = 0

        context_depth = max(
            0,
            min(context_depth, MAX_CONTEXT_DEPTH)
        )

        persist_context_on_disk = str(
            settings.get("context_persist", "1")
        ).strip().lower() not in ("0", "false", "off", "no", "")

        history = {}
        history_lock = asyncio.Lock()
        context_save_failed = False

        async def load_context(context_key):
            """Достаёт историю канала с диска при первом обращении."""
            entries = []

            if persist_context_on_disk:
                try:
                    entries = await asyncio.to_thread(
                        bot_config.read_context,
                        context_key
                    )

                except Exception:
                    # Диск недоступен - начинаем с пустой истории.
                    entries = []

            # deque сам отрежет лишнее, если глубина уменьшилась.
            return deque(
                entries[-context_depth:],
                maxlen=context_depth
            )

        async def remember(context_key, role, text):
            """Дописывает реплику в историю диалога."""
            if context_depth <= 0 or context_key is None:
                return

            text = (text or "").strip()

            if not text:
                return

            # Одна реплика не должна съедать весь запрос.
            if len(text) > HISTORY_ENTRY_CHARS:
                text = text[:HISTORY_ENTRY_CHARS].rstrip() + "…"

            async with history_lock:
                buffer = history.get(context_key)

                if buffer is None:
                    # Забываем самый старый канал, чтобы словарь не рос.
                    if len(history) >= MAX_HISTORY_CHANNELS:
                        history.pop(next(iter(history)), None)

                    buffer = deque(maxlen=context_depth)
                    history[context_key] = buffer

                buffer.append(
                    {
                        "role": role,
                        "content": text,
                    }
                )

        async def history_snapshot(context_key):
            """Копия последних реплик канала для очередного запроса."""
            if context_depth <= 0 or context_key is None:
                return []

            async with history_lock:
                buffer = history.get(context_key)

                if buffer is None:
                    buffer = await load_context(context_key)

                    if len(history) >= MAX_HISTORY_CHANNELS:
                        history.pop(next(iter(history)), None)

                    history[context_key] = buffer

                return list(buffer)

        async def persist_context(context_key):
            """Сбрасывает историю канала на диск после ответа."""
            nonlocal context_save_failed

            if (
                not persist_context_on_disk
                or context_save_failed
                or context_depth <= 0
                or context_key is None
            ):
                return

            async with history_lock:
                buffer = history.get(context_key)

                if not buffer:
                    return

                entries = list(buffer)

            try:
                await asyncio.to_thread(
                    bot_config.save_context,
                    context_key,
                    entries
                )

            except Exception as error:
                # Диск только для чтения, кончилось место и т.п. -
                # бот продолжает работать, история остаётся в памяти.
                context_save_failed = True

                emit(
                    "log",
                    "Не удалось сохранить контекст на диск: "
                    f"{type(error).__name__}: {error}. "
                    "Продолжаю без сохранения."
                )

        if persist_context_on_disk:
            try:
                removed_files, failed_files = (
                    await asyncio.to_thread(
                        bot_config.prune_context
                    )
                )

                if removed_files or failed_files:
                    emit(
                        "log",
                        "Старая история диалогов: "
                        f"удалено {removed_files} файлов"
                        + (
                            f", не удалось удалить {failed_files}"
                            if failed_files
                            else ""
                        )
                        + "."
                    )

            except Exception as error:
                emit(
                    "log",
                    "Не удалось почистить старую историю: "
                    f"{type(error).__name__}: {error}"
                )

        last_global_ping_at = None
        global_ping_cooldown = 10

        async def generate_with_hourly_limit(
            user_content,
            user_id,
            display_name="",
            context_key=None,
            history_text="",
        ):
            """Проверяет часовой лимит и обращается к Api."""
            async with hourly_usage_lock:
                now = time.monotonic()

                while (
                    hourly_usage
                    and now - hourly_usage[0][0] >= 3600
                ):
                    hourly_usage.popleft()

                used_tokens = sum(
                    tokens
                    for timestamp, tokens in hourly_usage
                )

                remaining_tokens = (
                    settings["hourly_tokens"] - used_tokens
                )

                if remaining_tokens <= 0:
                    retry_after = max(
                        1,
                        math.ceil(
                            3600 - (now - hourly_usage[0][0])
                        )
                    )

                    return None, retry_after, used_tokens

                # Ищем спец-инструкцию для этого пользователя.
                # Если его нет в словаре - будет пустая строка.
                special_note = SPECIAL_USERS.get(user_id, "")

                system_content = (
                    "Ты отвечаешь понятно, кратко и на языке пользователя. "
                )

                # Персона переводится вместе с остальным текстом.
                system_content = texts.apply(system_content)

                # Если пользователь особый - дописываем инструкцию.
                if special_note:
                    system_content += " " + special_note

                messages = [
                    {
                        "role": "system",
                        "content": system_content,
                    },
                ]

                # Прошлые реплики этого канала идут между системной
                # инструкцией и текущим вопросом.
                messages.extend(
                    await history_snapshot(context_key)
                )

                messages.append(
                    {
                        "role": "user",
                        "content": user_content,
                    }
                )

                # Оставляем часть бюджета для входного запроса.
                # История диалога и картинки заметно увеличивают
                # запрос, поэтому резерв считается от его размера,
                # а не берётся фиксированным.
                estimated_input = 0

                for item in messages:
                    content = item["content"]

                    if isinstance(content, str):
                        estimated_input += estimate_tokens(content)
                        continue

                    # Мультимодальный запрос: текст считаем как обычно,
                    # каждую картинку - примерно как 800 токенов.
                    for part in content:
                        if not isinstance(part, dict):
                            continue

                        if part.get("type") == "text":
                            estimated_input += estimate_tokens(
                                part.get("text", "")
                            )

                        else:
                            estimated_input += 800

                input_reserve = min(
                    remaining_tokens // 2,
                    max(1000, estimated_input)
                )

                output_budget = max(
                    1,
                    remaining_tokens - input_reserve
                )

                request_limit = min(
                    settings["max_tokens"],
                    output_budget
                )

                completion = await create_completion(
                    api_client,
                    settings["model"],
                    messages,
                    request_limit,
                    reasoning_effort=reasoning_effort,
                    state=request_state,
                    emit=emit,
                )

                # Некоторые провайдеры присылают usage с пустыми полями
                # (None вместо числа), поэтому приводим их к нулю,
                # иначе арифметика ниже падает с TypeError.
                if completion.usage is not None:
                    request_tokens = (
                        completion.usage.prompt_tokens or 0
                    )
                    generated_tokens = (
                        completion.usage.completion_tokens or 0
                    )

                    total_tokens = (
                        getattr(
                            completion.usage,
                            "total_tokens",
                            None
                        )
                        or request_tokens + generated_tokens
                    )
                else:
                    total_tokens = request_limit

                if (
                    used_tokens + total_tokens
                    > settings["hourly_tokens"]
                ):
                    exceeded = (
                        used_tokens
                        + total_tokens
                        - settings["hourly_tokens"]
                    )

                    emit(
                        "log",
                        "Внимание: часовой лимит превышен на "
                        f"{exceeded} токенов. Входной запрос "
                        "мог занять больше резерва."
                    )

                hourly_usage.append(
                    (time.monotonic(), total_tokens)
                )

                # Запоминаем обмен только после успешного ответа:
                # сорвавшийся запрос не должен засорять историю.
                answer_text = ""

                if completion.choices:
                    answer_text = (
                        completion.choices[0].message.content or ""
                    )

                await remember(
                    context_key,
                    "user",
                    history_text
                )

                await remember(
                    context_key,
                    "assistant",
                    answer_text
                )

                await persist_context(context_key)

                return (
                    completion,
                    0,
                    used_tokens + total_tokens
                )

        @client.event
        async def on_ready():
            # Если остановку запросили во время подключения,
            # не начинаем обычную работу.
            if runtime["stop_requested"]:
                await client.close()
                return

            emit(
                "status",
                f"Подключён: {client.user}"
            )
            emit(
                "log",
                "Бот успешно подключился. "
                f"Модель: {settings['model']}"
            )

            if context_depth > 0:
                emit(
                    "log",
                    "Память диалога: "
                    f"{context_depth} последних реплик "
                    "на канал"
                    + (
                        ", сохраняется на диске."
                        if persist_context_on_disk
                        else "."
                    )
                )
            else:
                emit("log", "Память диалога выключена.")

        @client.event
        async def on_message(message):
            if message.author.bot or client.user is None:
                return

            if client.user not in message.mentions:
                return

            user_text = message.content

            for mention in (
                f"<@{client.user.id}>",
                f"<@!{client.user.id}>",
            ):
                user_text = user_text.replace(mention, "")

            user_text = user_text.strip()

            # ---------- Команда ping ----------

            if user_text.casefold() in ("ping", "пинг"):
                nonlocal last_global_ping_at

                now = time.monotonic()

                if last_global_ping_at is not None:
                    elapsed = now - last_global_ping_at

                    if elapsed < global_ping_cooldown:
                        wait_time = math.ceil(
                            global_ping_cooldown - elapsed
                        )

                        await message.channel.send(
                            f"{message.author.mention}, "
                            "Команда 'ping' временно недоступна. "
                            f"Попробуйте через {wait_time} сек."
                        )
                        return

                last_global_ping_at = now
                latency = client.latency

                if math.isfinite(latency):
                    discord_ping = max(
                        0,
                        round(latency * 1000)
                    )
                    discord_status = texts.apply(
                        f"{discord_ping} мс"
                    )
                else:
                    discord_status = texts.apply(
                        "пока не измерен"
                    )

                api_started_at = time.perf_counter()

                try:
                    # Проверяем API без генерации текста.
                    await api_client.models.list()

                    api_elapsed_ms = round(
                        (
                            time.perf_counter()
                            - api_started_at
                        ) * 1000
                    )

                    api_status = texts.apply(
                        f"доступен ({api_elapsed_ms} мс)"
                    )

                except Exception as error:
                    api_status = texts.apply(
                        "ошибка - подробности "
                        "в журнале приложения"
                    )

                    emit(
                        "log",
                        "Ошибка проверки API из Discord: "
                        f"{type(error).__name__}: {error}"
                    )

                try:
                    await message.channel.send(
                        f"{message.author.mention}\n"
                        f"Discord ping: **{discord_status}**\n"
                        f"API ping: **{api_status}**"
                    )

                except discord.HTTPException as error:
                    emit(
                        "log",
                        f"Не удалось отправить результат ping: {error}"
                    )

                return

            # ---------- Подготовка текста и изображений ----------

            try:
                user_content = await build_user_content(
                    message,
                    user_text
                )

            except ValueError as error:
                await message.channel.send(
                    texts.apply(
                        f"{message.author.mention}, {error}"
                    )
                )
                return

            except Exception as error:
                emit(
                    "log",
                    "Ошибка загрузки изображения: "
                    f"{type(error).__name__}: {error}"
                )

                await message.channel.send(
                    texts.apply(
                        f"{message.author.mention}, "
                        "не удалось загрузить изображение."
                    )
                )
                return

            if user_content is None:
                await message.channel.send(
                    texts.apply(
                        f"{message.author.mention}, "
                        "напишите вопрос после упоминания "
                        "или прикрепите изображение."
                    )
                )
                return

            emit(
                "log",
                f"Получен вопрос от {message.author}"
            )

            # ---------- Ключ контекста ----------

            # В личных сообщениях история своя у каждого человека,
            # в каналах - общая на канал: иначе бот приписывает
            # одному человеку слова другого.
            if message.guild is None:
                context_key = f"user:{message.author.id}"
                history_text = user_text or "[изображение]"

            else:
                context_key = f"channel:{message.channel.id}"
                history_text = (
                    f"{message.author.display_name}: "
                    f"{user_text or '[изображение]'}"
                )

                # История подписана именами - текущую реплику
                # подписываем так же, иначе модель путает авторов.
                user_content = label_with_author(
                    user_content,
                    message.author.display_name
                )

            # ---------- Получение ответа от Api ----------

            try:
                async with message.channel.typing():
                    (
                        completion,
                        retry_after,
                        hourly_used,
                    ) = await generate_with_hourly_limit(
                        user_content,
                        user_id=message.author.id,
                        display_name=message.author.display_name,
                        context_key=context_key,
                        history_text=history_text,
                    )

                if completion is None:
                    wait_minutes = max(
                        1,
                        math.ceil(retry_after / 60)
                    )

                    await message.channel.send(
                        texts.apply(
                            f"{message.author.mention}, "
                            "часовой лимит токенов исчерпан. "
                            f"Попробуйте примерно через "
                            f"{wait_minutes} мин."
                        )
                    )

                    emit(
                        "log",
                        "Запрос отклонён: часовой лимит исчерпан."
                    )
                    return

                if not completion.choices:
                    answer = texts.apply("Извините, произошла ошибка")
                else:
                    answer = (
                        completion.choices[0].message.content
                        or texts.apply("Извините, произошла ошибка")
                    )

                emit(
                    "log",
                    "Общий расход за последние 60 минут "
                    "(запрос + ответ + изображения): "
                    f"{hourly_used}/"
                    f"{settings['hourly_tokens']} токенов."
                )

                if completion.usage is not None:
                    emit(
                        "log",
                        "Токены: "
                        f"запрос - {completion.usage.prompt_tokens or 0}, "
                        f"ответ - {completion.usage.completion_tokens or 0}, "
                        "всего - "
                        f"{getattr(completion.usage, 'total_tokens', None) or '-'}"
                    )

            except Exception as error:
                emit(
                    "log",
                    f"Ошибка Api: {type(error).__name__}: {error}"
                )

                try:
                    await message.channel.send(
                        texts.apply("Извините, произошла ошибка")
                    )

                except discord.HTTPException as send_error:
                    emit(
                        "log",
                        "Не удалось отправить ошибку в Discord: "
                        f"{send_error}"
                    )
                return

            # ---------- Отправка ответа в Discord ----------

            try:
                author_tag = f"{message.author.mention}, "
                max_length = 2000

                first_part_length = max(
                    1,
                    max_length - len(author_tag)
                )

                first_part = (
                    author_tag + answer[:first_part_length]
                )
                await message.channel.send(first_part)

                for start in range(
                    first_part_length,
                    len(answer),
                    max_length
                ):
                    part = answer[start:start + max_length]
                    await message.channel.send(part)

                emit(
                    "log",
                    "Ответ успешно отправлен в Discord."
                )

            except discord.HTTPException as error:
                emit(
                    "log",
                    f"Ошибка отправки в Discord: {error}"
                )

        # ---------- Подключение и завершение ----------

        try:
            if not runtime["stop_requested"]:
                await client.start(
                    settings["discord_token"]
                )

        except discord.LoginFailure:
            emit(
                "log",
                "Discord отклонил токен. "
                "Проверьте Discord token."
            )

        except discord.PrivilegedIntentsRequired:
            # Без этого интента Discord не пустит бота на сервер,
            # а сообщение об ошибке у него невнятное.
            emit(
                "log",
                "Discord требует включить привилегированный интент. "
                "Откройте https://discord.com/developers/applications, "
                "выберите своё приложение -> Bot -> "
                "Privileged Gateway Intents и включите "
                "MESSAGE CONTENT INTENT, затем сохраните и "
                "перезапустите бота."
            )

        except Exception as error:
            emit(
                "log",
                f"Ошибка Discord: {type(error).__name__}: {error}"
            )

        finally:
            try:
                if not client.is_closed():
                    await client.close()
            finally:
                await api_client.close()

                emit(
                    "log",
                    "Работа Discord-бота завершена."
                )

    try:
        asyncio.run(run_bot())

    except Exception as error:
        emit(
            "log",
            f"Критическая ошибка: "
            f"{type(error).__name__}: {error}"
        )

    finally:
        runtime["loop"] = None
        runtime["client"] = None
        emit("finished", "")

     # Запуск без UI.
def console_emit(event_type, text):
    """Выводит события бота в обычную консоль."""

    # Служебное событие finished нужно только графическому приложению.
    if event_type == "finished":
        return

    # Статусы и записи журнала просто печатаем в терминал.
    if text:
        # flush=True заставляет вывести текст сразу,
        # не дожидаясь заполнения внутреннего буфера.
        print(text, flush=True)


def run_console():
    """Запускает бота без графического интерфейса."""

    texts = Translator(os.environ.get("LANGUAGE"))

    # Читаем обязательные настройки из переменных окружения.
    discord_token = os.environ.get(
        "DISCORD_TOKEN",
        ""
    ).strip()

    api_key = os.environ.get(
        "API_KEY",
        ""
    ).strip()

    model = os.environ.get(
        "API_MODEL",
        "deepseek-flash"
    ).strip()

    # Адрес API: без него бот молча уйдёт на жёсткий BASE_URL.
    base_url = os.environ.get(
        "API_BASE_URL",
        BASE_URL
    ).strip().rstrip("/")

    # Пустая строка - не отправлять reasoning_effort вообще.
    reasoning_effort = os.environ.get(
        "REASONING_EFFORT",
        "low"
    ).strip()

    if not discord_token:
        raise RuntimeError(
            texts.apply(
                "Не задана переменная окружения DISCORD_TOKEN"
            )
        )

    if not api_key:
        raise RuntimeError(
            texts.apply("Не задана переменная окружения API_KEY")
        )

    if not model:
        raise RuntimeError(
            texts.apply("Переменная API_MODEL не должна быть пустой")
        )

    if not base_url:
        raise RuntimeError(
            texts.apply("Переменная API_BASE_URL не должна быть пустой")
        )

    try:
        # Эти настройки необязательны.
        # Если переменные не заданы, получим 1000 и 10000.
        max_tokens = int(
            os.environ.get("MAX_OUTPUT_TOKENS", "1000")
        )

        hourly_tokens = int(
            os.environ.get("HOURLY_TOKEN_LIMIT", "10000")
        )

        # Сколько последних реплик помнить в каждом канале.
        context_depth = int(
            os.environ.get("CONTEXT_DEPTH", "10")
        )

        # Хранить историю на диске: 1 - да, 0 - только в памяти.
        context_persist = (
            "0"
            if os.environ.get(
                "CONTEXT_PERSIST",
                "1"
            ).strip().lower() in ("0", "false", "off", "no", "")
            else "1"
        )

    except ValueError:
        raise RuntimeError(
            texts.apply(
                "MAX_OUTPUT_TOKENS, HOURLY_TOKEN_LIMIT и CONTEXT_DEPTH "
                "должны быть целыми числами"
            )
        ) from None

    # Используем те же ограничения, что и в графическом приложении.
    if not 1 <= max_tokens <= 131072:
        raise RuntimeError(
            texts.apply("MAX_OUTPUT_TOKENS должен быть от 1 до 131072")
        )

    if not 1 <= hourly_tokens <= 100_000_000:
        raise RuntimeError(
            texts.apply(
                "HOURLY_TOKEN_LIMIT должен быть от 1 до 100000000"
            )
        )

    if max_tokens > hourly_tokens:
        raise RuntimeError(
            texts.apply(
                "MAX_OUTPUT_TOKENS не может быть больше HOURLY_TOKEN_LIMIT"
            )
        )

    if not 0 <= context_depth <= MAX_CONTEXT_DEPTH:
        raise RuntimeError(
            texts.apply(
                "CONTEXT_DEPTH должен быть "
                f"от 0 до {MAX_CONTEXT_DEPTH}"
            )
        )

    settings = {
        "discord_token": discord_token,
        "api_key": api_key,
        "model": model,
        "base_url": base_url,
        "reasoning_effort": reasoning_effort,
        "max_tokens": max_tokens,
        "hourly_tokens": hourly_tokens,
        "context_depth": context_depth,
        "context_persist": context_persist,
    }

    # В консольной версии храним состояние в таком же словаре,
    # как это делает графическое приложение.
    runtime = {
        "loop": None,
        "client": None,
        "stop_requested": False,
    }

    print(
        texts.apply("Запускаем Discord-бота..."),
        flush=True
    )
    print(texts.apply(f"Версия: {VERSION}"), flush=True)
    print(texts.apply(f"Модель: {model}"), flush=True)
    print(f"API URL: {base_url}", flush=True)
    print(
        "Reasoning effort: "
        + (reasoning_effort or texts.apply("не отправлять")),
        flush=True
    )
    print(texts.apply(f"Лимит ответа: {max_tokens}"), flush=True)
    print(
        texts.apply(f"Общий лимит в час: {hourly_tokens}"),
        flush=True
    )
    print(
        "Память диалога: "
        + (
            f"{context_depth} реплик на канал"
            if context_depth > 0
            else "выключена"
        )
        + (
            ", на диске"
            if context_depth > 0 and context_persist == "1"
            else ""
        ),
        flush=True
    )
    print(
        texts.apply("Для остановки нажмите Ctrl+C."),
        flush=True
    )

    try:
        # В консольной версии отдельный поток не нужен:
        # bot_worker сам создаст асинхронный цикл через asyncio.run().
        bot_worker(
            settings,
            runtime,
            console_emit
        )

    except KeyboardInterrupt:
        # Ctrl+C прерывает работу asyncio.run().
        # Финальные блоки ядра закроют соединения перед выходом.
        print(
            texts.apply("\nРабота бота остановлена пользователем."),
            flush=True
        )


# Этот блок выполнится только при команде: py bot_core.py
# При импортировании ядра из bot_app.py он будет пропущен.
if __name__ == "__main__":
    run_console()

# Примеры переменных окружения для запуска из консоли (py bot_core.py):
# $env:API_MODEL = 'deepseek-flash'
# $env:API_BASE_URL = 'https://api.deepseek.com/anthropic'
# $env:REASONING_EFFORT = 'low'   # или '' чтобы не отправлять
# $env:MAX_OUTPUT_TOKENS = '1000'
# $env:HOURLY_TOKEN_LIMIT = '10000'
# $env:CONTEXT_DEPTH = '10'   # 0 - не помнить диалог
# $env:CONTEXT_PERSIST = '1'  # 0 - хранить историю только в памяти
# $env:API_KEY = 'ваш-api-ключ'
# $env:DISCORD_TOKEN = 'ваш-discord-токен'

# v1.1.0