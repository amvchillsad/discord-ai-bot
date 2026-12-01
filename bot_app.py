import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

# Значок в трее - необязательная часть: если библиотек
# нет, приложение продолжит работать без него.
try:
    import pystray
    from PIL import Image

    TRAY_AVAILABLE = True

except ImportError:
    pystray = None
    Image = None
    TRAY_AVAILABLE = False

# Подключаем логику из второго файла проекта.
# Файлы лежат рядом, поэтому импорт плоский - как и bot_core ниже.
from bot_config import (
    config_path,
    load_settings,
    save_settings,
)

from bot_core import (
    BASE_URL,
    VERSION,
    bot_worker,
    check_api,
    get_discord_ping,
    stop_bot,
)

from bot_text import (
    LANGUAGE_BY_NAME,
    LANGUAGE_NAMES,
    Translator,
    normalize_language,
)

ui_events = queue.Queue()

bot_thread = None
bot_runtime = None
diagnostics_running = False

# Состояние значка в трее.
tray_icon = None


def resource_path(filename):
    """Находит ресурс при обычном запуске и внутри exe."""
    base_path = getattr(
        sys,
        "_MEIPASS",
        os.path.dirname(os.path.abspath(__file__))
    )

    return os.path.join(base_path, filename)


def send_to_ui(event_type, text):
    """Передаёт событие от фонового потока графическому окну."""
    ui_events.put((event_type, text))


def bot_is_running():
    """Проверяет, жив ли поток Discord-бота."""
    return (
        bot_thread is not None
        and bot_thread.is_alive()
    )


# ---------- Создание окна ----------

root = tk.Tk()

icon_path = resource_path("app.ico")

if os.path.exists(icon_path):
    root.iconbitmap(icon_path)

root.title(f"Discord AI bot {VERSION}")
root.geometry("760x620")
root.minsize(660, 520)


# ---------- Тёмная тема ----------

BG = "#1E1E24"
FIELD = "#30303A"
TEXT = "#F0F0F0"
ACCENT = "#7C5CFC"
ACCENT_HOVER = "#9276FF"
DISABLED = "#50505A"

root.configure(bg=BG)

style = ttk.Style(root)
style.theme_use("clam")

style.configure(
    ".",
    background=BG,
    foreground=TEXT,
    font=("Segoe UI", 10)
)

style.configure(
    "TFrame",
    background=BG
)

style.configure(
    "TLabel",
    background=BG,
    foreground=TEXT
)

# Флажок: тема clam красит его фон отдельно от общей.
style.configure(
    "TCheckbutton",
    background=BG,
    foreground=TEXT
)

style.map(
    "TCheckbutton",
    background=[("active", BG)],
    foreground=[("active", ACCENT_HOVER)]
)

style.configure(
    "TButton",
    background=ACCENT,
    foreground="#FFFFFF",
    borderwidth=0,
    padding=(12, 7)
)

style.map(
    "TButton",
    background=[
        ("disabled", DISABLED),
        ("pressed", "#6548D8"),
        ("active", ACCENT_HOVER),
    ],
    foreground=[
        ("disabled", "#AAAAAA"),
    ]
)

style.configure(
    "TEntry",
    fieldbackground=FIELD,
    foreground=TEXT,
    insertcolor=TEXT,
    bordercolor=FIELD,
    lightcolor=FIELD,
    darkcolor=FIELD,
    padding=6
)

style.map(
    "TEntry",
    fieldbackground=[
        ("focus", "#383844"),
    ],
    bordercolor=[
        ("focus", ACCENT),
    ]
)

style.configure(
    "TCombobox",
    fieldbackground=FIELD,
    background=FIELD,
    foreground=TEXT,
    arrowcolor=TEXT,
    bordercolor=FIELD,
    lightcolor=FIELD,
    darkcolor=FIELD,
    padding=4
)

style.map(
    "TCombobox",
    fieldbackground=[("readonly", FIELD)],
    background=[("readonly", FIELD)],
    foreground=[("readonly", TEXT)],
    arrowcolor=[("readonly", TEXT)],
    selectbackground=[("readonly", FIELD)],
    selectforeground=[("readonly", TEXT)],
)

# Выпадающий список ComboBox - обычный Tk-Listbox,
# его цвета ttk-тема не перекрашивает.
root.option_add("*TCombobox*Listbox.background", FIELD)
root.option_add("*TCombobox*Listbox.foreground", TEXT)
root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

main = ttk.Frame(root, padding=12)
main.pack(fill="both", expand=True)

main.columnconfigure(1, weight=1)
main.rowconfigure(9, weight=1)


# ---------- Значения полей ----------

# Сохранённые настройки читаем один раз при старте.
saved_settings = load_settings()

# Язык интерфейса. Применяется при запуске: менять его на лету
# пришлось бы с пересборкой всех надписей в окне.
LANGUAGE = normalize_language(
    saved_settings.get("language")
)

TEXT = Translator(LANGUAGE)

discord_token_var = tk.StringVar(
    value=(
        saved_settings.get("discord_token")
        or os.environ.get("DISCORD_TOKEN", "")
    )
)

api_key_var = tk.StringVar(
    value=(
        saved_settings.get("api_key")
        or os.environ.get("API_KEY", "")
    )
)

model_var = tk.StringVar(
    value=(
        saved_settings.get("model")
        or os.environ.get(
            "API_MODEL",
            "deepseek-flash"
        )
    )
)

# Адрес API можно изменить прямо в окне приложения.
base_url_var = tk.StringVar(
    value=(
        saved_settings.get("base_url")
        or os.environ.get(
            "API_BASE_URL",
            BASE_URL
        )
    )
)

max_tokens_var = tk.StringVar(
    value=saved_settings.get("max_tokens") or "1000"
)

hourly_tokens_var = tk.StringVar(
    value=saved_settings.get("hourly_tokens") or "10000"
)

# Сколько последних реплик бот помнит в каждом канале.
# «0» полностью выключает память диалога.
context_depth_var = tk.StringVar(
    value=saved_settings.get("context_depth") or "10"
)

# Хранить ли историю на диске: иначе она живёт только до перезапуска.
persist_context_var = tk.BooleanVar(
    value=(
        str(saved_settings.get("context_persist") or "1")
        .strip()
        .lower()
        not in ("0", "false", "off", "no", "")
    )
)

# Язык интерфейса в списке окна.
language_var = tk.StringVar(
    value=LANGUAGE_NAMES[LANGUAGE]
)


def language_value():
    """Возвращает код выбранного языка."""
    return LANGUAGE_BY_NAME.get(language_var.get(), LANGUAGE)


def language_changed(event=None):
    """Сохраняет язык и напоминает про перезапуск."""
    persist_settings()

    messagebox.showinfo(
        TEXT.apply("Язык"),
        TEXT.apply(
            "Язык изменится после перезапуска приложения."
        )
    )

# reasoning_effort: что отправить в запрос.
# Подпись «не отправлять» превращается в пустую строку.
# Допустимые значения reasoning_effort. Провайдер принимает
# только none/low/high/max: на off, medium и minimal он отвечает
# 400 unsupported_parameter_value.
REASONING_CHOICES = (
    "none",
    "low",
    "high",
    "max",
    TEXT.apply("не отправлять"),
)

REASONING_LABELS = {
    "не отправлять": "",
    "do not send": "",
}

# Значения из прошлых версий: провайдер их не принимает,
# поэтому молча переводим на рабочий эквивалент.
REASONING_ALIASES = {
    "off": "none",
    "medium": "high",
}


def reasoning_label(value):
    """Превращает значение из файла настроек в подпись списка."""
    value = REASONING_ALIASES.get(value, value)

    if value in REASONING_CHOICES:
        return value

    return TEXT.apply("не отправлять")


reasoning_var = tk.StringVar(
    value=reasoning_label(
        saved_settings.get("reasoning_effort") or "low"
    )
)


def reasoning_value():
    """Возвращает значение reasoning_effort для запроса."""
    label = reasoning_var.get()

    return REASONING_LABELS.get(label, label)


status_var = tk.StringVar(value=TEXT.apply("Остановлен"))

discord_ping_var = tk.StringVar(
    value="Discord ping: -"
)

api_status_var = tk.StringVar(
    value=TEXT.apply("API: не проверен")
)


def paste_from_clipboard(target_var):
    """Вставляет скопированный текст в указанное поле."""
    try:
        copied_text = root.clipboard_get()

    except tk.TclError:
        messagebox.showwarning(
            TEXT.apply("Буфер обмена"),
            TEXT.apply("Сначала скопируйте токен или API-ключ.")
        )
        return

    target_var.set(copied_text.strip())


# ---------- Поля ключей ----------

ttk.Label(
    main,
    text="Discord token:"
).grid(row=0, column=0, sticky="w", pady=5)

ttk.Entry(
    main,
    textvariable=discord_token_var,
    show="*"
).grid(
    row=0,
    column=1,
    sticky="ew",
    padx=(10, 0),
    pady=5
)

ttk.Button(
    main,
    text=TEXT.apply("Вставить"),
    command=lambda: paste_from_clipboard(
        discord_token_var
    )
).grid(
    row=0,
    column=2,
    padx=(6, 0),
    pady=5
)

ttk.Label(
    main,
    text="API key:"
).grid(row=1, column=0, sticky="w", pady=5)

ttk.Entry(
    main,
    textvariable=api_key_var,
    show="*"
).grid(
    row=1,
    column=1,
    sticky="ew",
    padx=(10, 0),
    pady=5
)

ttk.Button(
    main,
    text=TEXT.apply("Вставить"),
    command=lambda: paste_from_clipboard(
        api_key_var
    )
).grid(
    row=1,
    column=2,
    padx=(6, 0),
    pady=5
)

# Адрес OpenAI-совместимого API.
ttk.Label(
    main,
    text="API URL:"
).grid(row=3, column=0, sticky="w", pady=5)

ttk.Entry(
    main,
    textvariable=base_url_var
).grid(
    row=3,
    column=1,
    sticky="ew",
    padx=(10, 0),
    pady=5
)

ttk.Button(
    main,
    text=TEXT.apply("Вставить"),
    command=lambda: paste_from_clipboard(
        base_url_var
    )
).grid(
    row=3,
    column=2,
    padx=(6, 0),
    pady=5
)

# ---------- Модель и лимиты ----------

ttk.Label(
    main,
    text=TEXT.apply("Модель:")
).grid(row=2, column=0, sticky="w", pady=5)

ttk.Entry(
    main,
    textvariable=model_var
).grid(
    row=2,
    column=1,
    sticky="ew",
    padx=(10, 0),
    pady=5
)

ttk.Button(
    main,
    text=TEXT.apply("Вставить"),
    command=lambda: paste_from_clipboard(
        model_var
    )
).grid(
    row=2,
    column=2,
    padx=(6, 0),
    pady=5
)

limits_frame = ttk.Frame(main)
limits_frame.grid(
    row=4,
    column=0,
    columnspan=3,
    sticky="w",
    pady=5
)

ttk.Label(
    limits_frame,
    text=TEXT.apply("Лимит ответа:")
).pack(side="left")

ttk.Entry(
    limits_frame,
    textvariable=max_tokens_var,
    width=10
).pack(side="left", padx=(8, 20))

ttk.Label(
    limits_frame,
    text=TEXT.apply("Общий лимит/час:")
).pack(side="left")

ttk.Entry(
    limits_frame,
    textvariable=hourly_tokens_var,
    width=12
).pack(side="left", padx=(8, 0))

ttk.Label(
    limits_frame,
    text=TEXT.apply("Усилия рассуждение:")
).pack(side="left", padx=(24, 0))

ttk.Combobox(
    limits_frame,
    textvariable=reasoning_var,
    values=REASONING_CHOICES,
    state="readonly",
    width=14
).pack(side="left", padx=(8, 0))


# ---------- Память диалога ----------

context_frame = ttk.Frame(main)
context_frame.grid(
    row=5,
    column=0,
    columnspan=3,
    sticky="w",
    pady=5
)

ttk.Label(
    context_frame,
    text=TEXT.apply("Глубина контекста:")
).pack(side="left")

ttk.Entry(
    context_frame,
    textvariable=context_depth_var,
    width=6
).pack(side="left", padx=(8, 0))

ttk.Label(
    context_frame,
    text=TEXT.apply(
        "последних реплик на канал (0 - не помнить)"
    )
).pack(side="left", padx=(8, 0))

ttk.Checkbutton(
    context_frame,
    text=TEXT.apply("хранить на диске"),
    variable=persist_context_var
).pack(side="left", padx=(16, 0))


# ---------- Статус и журнал ----------

ttk.Label(
    main,
    textvariable=status_var,
    font=("Segoe UI", 10, "bold")
).grid(
    row=7,
    column=0,
    columnspan=3,
    sticky="w",
    pady=(0, 10)
)

ttk.Label(
    main,
    text=TEXT.apply("Журнал:")
).grid(row=8, column=0, sticky="w")

log_text = scrolledtext.ScrolledText(
    main,
    wrap="word",
    state="disabled",
    font=("Consolas", 10),
    bg="#15151A",
    fg="#E8E8E8",
    insertbackground="#FFFFFF",
    selectbackground=ACCENT,
    selectforeground="#FFFFFF",
    relief="flat",
    borderwidth=0,
    highlightthickness=0,
    padx=8,
    pady=8
)

log_text.grid(
    row=9,
    column=0,
    columnspan=3,
    sticky="nsew",
    pady=(5, 0)
)

diagnostics_frame = ttk.Frame(main)
diagnostics_frame.grid(
    row=10,
    column=0,
    columnspan=3,
    sticky="ew",
    pady=(10, 0)
)

ttk.Label(
    diagnostics_frame,
    textvariable=discord_ping_var
).pack(side="left")

ttk.Label(
    diagnostics_frame,
    textvariable=api_status_var
).pack(side="left", padx=(20, 0))


def append_log(text):
    """Добавляет строку в журнал."""
    log_text.configure(state="normal")
    log_text.insert("end", text + "\n")
    log_text.see("end")
    log_text.configure(state="disabled")


# ---------- Значок в системном трее ----------

def tray_image():
    """Готовит картинку для трея из app.ico."""
    if not TRAY_AVAILABLE:
        return None

    try:
        return Image.open(resource_path("app.ico"))

    except (OSError, ValueError):
        return None


def tray_show_requested(icon=None, item=None):
    """Вызывается из потока трея: только ставит событие в очередь.

    Tkinter нельзя трогать из чужого потока, поэтому
    работу делает главный цикл окна.
    """
    ui_events.put(("tray_show", ""))


def tray_quit_requested(icon=None, item=None):
    """Пункт «Выход» из меню трея."""
    ui_events.put(("tray_quit", ""))


def start_tray():
    """Запускает значок в трее. Возвращает True при успехе."""
    global tray_icon

    if tray_icon is not None:
        return True

    if not TRAY_AVAILABLE:
        return False

    image = tray_image()

    if image is None:
        return False

    menu = pystray.Menu(
        pystray.MenuItem(
            TEXT.apply("Показать окно"),
            tray_show_requested,
            default=True
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            TEXT.apply("Выход"),
            tray_quit_requested
        ),
    )

    try:
        icon = pystray.Icon(
            "discord_ai_bot",
            image,
            "Discord AI bot",
            menu
        )

        # icon.run() блокирует поток, поэтому уводим
        # его в отдельный daemon-поток.
        threading.Thread(
            target=icon.run,
            daemon=True,
            name="tray-icon"
        ).start()

    except Exception as error:
        append_log(
            TEXT.apply(
                "Не удалось создать значок в трее: "
                f"{type(error).__name__}: {error}"
            )
        )
        return False

    tray_icon = icon
    return True


def stop_tray():
    """Убирает значок из трея."""
    global tray_icon

    if tray_icon is None:
        return

    try:
        tray_icon.stop()

    except Exception:
        # Значок уже умер - ничего страшного.
        pass

    tray_icon = None


def hide_to_tray():
    """Скрывает окно и оставляет значок в трее."""
    if not start_tray():
        append_log(
            TEXT.apply(
                "Трей недоступен - сворачиваю как обычно."
            )
        )
        root.iconify()
        return

    root.withdraw()

    append_log(
        TEXT.apply(
            "Окно свёрнуто в трей. Бот продолжает работу."
        )
    )


def show_from_tray():
    """Возвращает окно на экран."""
    stop_tray()

    root.deiconify()
    root.lift()
    root.focus_force()


def on_window_unmap(event):
    """Ловит нажатие «-» и уводит окно в трей."""
    if not TRAY_AVAILABLE:
        return

    # root.withdraw() тоже рождает <Unmap>, но там
    # состояние будет "withdrawn", поэтому рекурсии нет.
    if root.state() == "iconic":
        hide_to_tray()


def exit_app():
    """Убирает значок и закрывает окно окончательно."""
    stop_tray()
    root.destroy()


# ---------- Сохранение настроек ----------

def collect_settings():
    """Собирает текущие значения полей в словарь."""
    return {
        "discord_token": discord_token_var.get().strip(),
        "api_key": api_key_var.get().strip(),
        "model": model_var.get().strip(),
        "base_url": (
            base_url_var.get().strip().rstrip("/")
        ),
        "reasoning_effort": reasoning_value(),
        "max_tokens": max_tokens_var.get().strip(),
        "hourly_tokens": (
            hourly_tokens_var.get().strip()
        ),
        "context_depth": context_depth_var.get().strip(),
        "context_persist": (
            "1" if persist_context_var.get() else "0"
        ),
        "language": language_value(),
    }


def persist_settings():
    """Сохраняет настройки на диск, не мешая пользователю."""
    try:
        save_settings(collect_settings())
        return True

    except OSError as error:
        append_log(
            TEXT.apply(
                "Не удалось сохранить настройки: "
                f"{type(error).__name__}: {error}"
            )
        )
        return False


# ---------- Локальная диагностика ----------

def diagnostics_worker(runtime, api_key, base_url):
    """Проверяет Discord и api в фоновом потоке."""
    if not bot_is_running():
        send_to_ui(
            "discord_ping",
            TEXT.apply("Discord ping: бот не запущен")
        )
    else:
        try:
            ping_ms = get_discord_ping(runtime)

            if ping_ms is None:
                send_to_ui(
                    "discord_ping",
                    TEXT.apply("Discord ping: подключение ещё не готово")
                )
            else:
                send_to_ui(
                    "discord_ping",
                    TEXT.apply(f"Discord ping: {ping_ms} мс")
                )
                send_to_ui(
                    "log",
                    TEXT.apply(f"Проверка Discord: {ping_ms} мс.")
                )

        except Exception as error:
            send_to_ui(
                "discord_ping",
                TEXT.apply("Discord ping: ошибка")
            )
            send_to_ui(
                "log",
                TEXT.apply(
                    "Ошибка проверки Discord: "
                    f"{type(error).__name__}: {error}"
                )
            )

    try:
        elapsed_ms = check_api(
            api_key,
            base_url
        )

        send_to_ui(
            "api_status",
            TEXT.apply(f"API: ping ({elapsed_ms} мс)")
        )
        send_to_ui(
            "log",
            TEXT.apply(f"API ответил успешно за {elapsed_ms} мс.")
        )

    except Exception as error:
        send_to_ui(
            "api_status",
            TEXT.apply("API: ошибка - см. журнал")
        )
        send_to_ui(
            "log",
            TEXT.apply(
                "Ошибка проверки API: "
                f"{type(error).__name__}: {error}"
            )
        )

    finally:
        send_to_ui("diagnostics_finished", "")


def diagnostics_clicked():
    """Запускает локальную проверку связи."""
    global diagnostics_running

    if diagnostics_running:
        return

    api_key = api_key_var.get().strip()
    base_url = base_url_var.get().strip().rstrip("/")

    if not base_url:
        messagebox.showwarning(
            TEXT.apply("Нет URL"),
            TEXT.apply("Укажите адрес API перед проверкой.")
        )
        return

    if not api_key:
        messagebox.showwarning(
            TEXT.apply("Нет API-ключа"),
            TEXT.apply("Вставьте API-ключ перед проверкой.")
        )
        return

    diagnostics_running = True
    check_button.configure(state="disabled")

    discord_ping_var.set(TEXT.apply("Discord ping: проверка..."))
    api_status_var.set(TEXT.apply("API: проверка..."))

    threading.Thread(
        target=diagnostics_worker,
        args=(
            bot_runtime or {},
            api_key,
            base_url,
        ),
        daemon=True
    ).start()

# ---------- Запуск и остановка бота ----------

def start_clicked():
    """Считывает настройки и запускает бота."""
    global bot_thread, bot_runtime

    if bot_is_running():
        return

    discord_token = discord_token_var.get().strip()
    api_key = api_key_var.get().strip()
    model = model_var.get().strip()

    # Убираем пробелы по краям и возможный слеш в конце.
    base_url = base_url_var.get().strip().rstrip("/")

    if not discord_token or not api_key or not model:
        messagebox.showerror(
            TEXT.apply("Не хватает настроек"),
            TEXT.apply(
                "Заполните Discord token, API-ключ и модель."
            )
        )
        return
    
    if not base_url.startswith(("https://", "http://")):
        messagebox.showerror(
            TEXT.apply("Неверный API URL"),
            TEXT.apply(
                "Адрес должен начинаться с https:// или http://.\n"
                "Пример: https://api.example.com/v1"
            )
        )
        return
    
    try:
        max_tokens = int(max_tokens_var.get())
    except ValueError:
        messagebox.showerror(
            TEXT.apply("Неверный лимит"),
            TEXT.apply("Лимит ответа должен быть целым числом.")
        )
        return

    if not 1 <= max_tokens <= 131072:
        messagebox.showerror(
            TEXT.apply("Неверный лимит"),
            TEXT.apply("Укажите лимит ответа от 1 до 131072.")
        )
        return

    try:
        hourly_tokens = int(hourly_tokens_var.get())
    except ValueError:
        messagebox.showerror(
            TEXT.apply("Неверный часовой лимит"),
            TEXT.apply("Часовой лимит должен быть целым числом.")
        )
        return

    if not 1 <= hourly_tokens <= 100_000_000:
        messagebox.showerror(
            TEXT.apply("Неверный часовой лимит"),
            TEXT.apply("Укажите часовой лимит от 1 до 100000000.")
        )
        return

    if max_tokens > hourly_tokens:
        messagebox.showerror(
            TEXT.apply("Несовместимые лимиты"),
            TEXT.apply(
                "Лимит ответа не может быть больше общего часового лимита."
            )
        )
        return

    try:
        context_depth = int(context_depth_var.get())
    except ValueError:
        messagebox.showerror(
            TEXT.apply("Неверная глубина контекста"),
            TEXT.apply("Глубина контекста должна быть целым числом.")
        )
        return

    if not 0 <= context_depth <= 100:
        messagebox.showerror(
            TEXT.apply("Неверная глубина контекста"),
            TEXT.apply(
                "Укажите от 0 до 100 реплик. "
                "0 полностью выключает память диалога."
            )
        )
        return

    settings = {
        "discord_token": discord_token,
        "api_key": api_key,
        "model": model,
        "base_url": base_url,
        "reasoning_effort": reasoning_value(),
        "max_tokens": max_tokens,
        "hourly_tokens": hourly_tokens,
        "context_depth": context_depth,
        "context_persist": (
            "1" if persist_context_var.get() else "0"
        ),
        "language": language_value(),
    }

    # Настройки прошли проверку - фиксируем их на диске.
    persist_settings()

    # Для каждого нового запуска создаём чистое состояние.
    bot_runtime = {
        "loop": None,
        "client": None,
        "stop_requested": False,
    }

    start_button.configure(state="disabled")
    stop_button.configure(state="normal")

    status_var.set(TEXT.apply("Запуск..."))
    append_log(TEXT.apply("Запускаем Discord-бота..."))

    bot_thread = threading.Thread(
        target=bot_worker,
        args=(
            settings,
            bot_runtime,
            send_to_ui,
        ),
        daemon=True
    )
    bot_thread.start()


def stop_clicked():
    """Останавливает бота через функцию из bot_core.py."""
    if bot_runtime is None:
        return

    stop_sent = stop_bot(bot_runtime)

    status_var.set(TEXT.apply("Остановка..."))
    stop_button.configure(state="disabled")

    if stop_sent:
        append_log(TEXT.apply("Останавливаем бота..."))
    else:
        append_log(
            TEXT.apply(
                "Бот ещё инициализируется. "
                "Остановка будет выполнена после инициализации."
            )
        )


# ---------- Обработка событий интерфейса ----------

def process_ui_events():
    """Переносит сообщения фоновых потоков в элементы окна."""
    global diagnostics_running

    try:
        while True:
            event_type, text = ui_events.get_nowait()

            if event_type == "log":
                append_log(text)

            elif event_type == "status":
                status_var.set(text)

            elif event_type == "finished":
                status_var.set(TEXT.apply("Остановлен"))
                start_button.configure(state="normal")
                stop_button.configure(state="disabled")

            elif event_type == "discord_ping":
                discord_ping_var.set(text)

            elif event_type == "api_status":
                api_status_var.set(text)

            elif event_type == "diagnostics_finished":
                diagnostics_running = False
                check_button.configure(state="normal")

            elif event_type == "tray_show":
                show_from_tray()

            elif event_type == "tray_quit":
                quit_from_tray()

    except queue.Empty:
        pass

    root.after(100, process_ui_events)


# ---------- Закрытие приложения ----------

def close_window():
    """Крестик: спросить, свернуть в трей или выйти."""
    # Сохраняем поля даже если бот не запускался.
    persist_settings()

    running = bot_is_running()

    if TRAY_AVAILABLE:
        choice = messagebox.askyesnocancel(
            TEXT.apply("Закрыть приложение?"),
            TEXT.apply(
                "Да - свернуть окно в трей, бот продолжит работу.\n"
                "Нет - "
                + (
                    TEXT.apply("остановить бота и выйти.")
                    if running
                    else TEXT.apply("закрыть приложение.")
                )
                + "\nОтмена - оставить всё как есть."
            ),
            parent=root
        )

        if choice is None:
            return

        if choice:
            hide_to_tray()
            return

        # Решили выйти - значок в трее больше не нужен.
        stop_tray()
        root.deiconify()

    elif running:
        should_close = messagebox.askyesno(
            TEXT.apply("Закрыть приложение?"),
            TEXT.apply(
                "Сначала остановить бота, а затем закрыть приложение?"
            )
        )

        if not should_close:
            return

    if running:
        stop_clicked()
        root.after(500, close_window_when_stopped)
        return

    exit_app()


def quit_from_tray():
    """Пункт «Выход» в трее - без вопроса про трей."""
    # Путь выхода мимо close_window, поэтому сохраняем сами.
    persist_settings()

    stop_tray()
    root.deiconify()
    root.lift()

    if bot_is_running():
        should_quit = messagebox.askyesno(
            TEXT.apply("Выход"),
            TEXT.apply("Остановить бота и закрыть приложение?")
        )

        if not should_quit:
            # Пользователь передумал - вернём значок в трей.
            hide_to_tray()
            return

        stop_clicked()
        root.after(500, close_window_when_stopped)
        return

    exit_app()


def close_window_when_stopped(attempt=0):
    """Ждёт завершения потока бота, но не дольше 10 секунд."""
    if bot_is_running():
        if attempt >= 50:
            exit_app()
            return

        root.after(
            200,
            lambda: close_window_when_stopped(
                attempt + 1
            )
        )
        return

    exit_app()


# ---------- Кнопки управления ----------

buttons = ttk.Frame(main)
buttons.grid(
    row=6,
    column=0,
    columnspan=3,
    sticky="w",
    pady=12
)

start_button = ttk.Button(
    buttons,
    text=TEXT.apply("Запустить"),
    command=start_clicked
)
start_button.pack(side="left", padx=(0, 8))

stop_button = ttk.Button(
    buttons,
    text=TEXT.apply("Остановить"),
    command=stop_clicked,
    state="disabled"
)
stop_button.pack(side="left")

check_button = ttk.Button(
    buttons,
    text=TEXT.apply("Проверить связь"),
    command=diagnostics_clicked
)
check_button.pack(side="left", padx=(8, 0))

ttk.Label(
    buttons,
    text=TEXT.apply("Язык:")
).pack(side="left", padx=(24, 0))

language_box = ttk.Combobox(
    buttons,
    textvariable=language_var,
    values=list(LANGUAGE_NAMES.values()),
    state="readonly",
    width=10
)
language_box.pack(side="left", padx=(8, 0))
language_box.bind("<<ComboboxSelected>>", language_changed)

root.protocol(
    "WM_DELETE_WINDOW",
    close_window
)

root.bind("<Unmap>", on_window_unmap)

process_ui_events()

if saved_settings:
    append_log(
        TEXT.apply(
            f"Настройки загружены из {config_path()}"
        )
    )

root.mainloop()

# v1.1.0