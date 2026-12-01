# Troubleshooting

[Русская версия](../troubleshooting.md)

Start with the log in the application window - almost every problem leaves a line
there with the error type and the text from the API or Discord. The log follows
the selected interface language; the lines below are quoted in their Russian
form, which is what you see with `language = ru`.

## The bot does not answer

| What to check | How |
|---|---|
| Is MESSAGE CONTENT INTENT enabled | Developer Portal -> Bot -> Privileged Gateway Intents. Without it the log shows `Discord требует включить привилегированный интент.` ("Discord requires a privileged intent") |
| Is there a mention | The bot reacts only to messages with `@mention`, even in direct messages |
| Is the bot running | The bottom of the window must show "Подключён: name", not "Остановлен" |
| Channel permissions | The bot needs permission to read and send messages in that channel |
| Is the budget exhausted | The log shows `Запрос отклонён: часовой лимит исчерпан.` |

## Discord rejected the token

```
Discord отклонил токен. Проверьте Discord token.
```

The token was revoked, regenerated, or copied with garbage. Get the current one
in Developer Portal -> Bot -> Reset Token and paste it again (the "Вставить"
button next to the field).

## The API rejected some parameters

```
API не принял часть параметров, перешёл на вариант 2 из 3: max_completion_tokens.
Причина: Error code: 400 - ...
```

This is not a bot failure: the provider refused one of the parameters, the bot
repeated the request in a more compatible form and got an answer. Everything
works, but the parameter was not applied.

Most often the culprit is `reasoning_effort`. Check the values your provider
accepts and set a suitable one in the "Усилия рассуждение" field (or
"не отправлять"). For example, `api.deepseek` accepts `none`, `low`, `high`,
`max`, and answers `400 unsupported_parameter_value` to `off` and `medium`.

If the reason is something else, the log will also contain the real error after
every variant has been refused.

## Hourly budget

```
Внимание: часовой лимит превышен на 350 токенов.
```

The request was bigger than the estimate: long history, images, a large system
prompt. The bot answered, but the budget went negative. Fix it by lowering the
context depth, lowering the answer limit, or raising "Общий лимит/час".

```
часовой лимит токенов исчерпан, попробуйте примерно через N мин
```

That is the answer sent to the user. Wait until the window frees up or raise the
limit.

## Context is not saved to disk

```
Не удалось сохранить контекст на диск: PermissionError: ...
```

The folder is unavailable: permissions, read-only disk, no space, missing
directory. The bot keeps working with history in memory and makes no further
attempts until restart. Check `%APPDATA%\discord_ai_bot\context\` (or
`~/.config/discord_ai_bot/context/`).

If there is no such line and memory still does not work, check "Глубина
контекста": with `0` the history is not written at all.

## Images

| Message | Cause |
|---|---|
| `можно прикрепить не более 3 изображений за один запрос` | Too many images |
| `одно из изображений больше 10 МБ` | The file is too large |
| `не удалось загрузить изображение` | Discord did not serve the file, or the attachment is broken - see the log |

Unsupported file types are ignored: if nothing remains after dropping the images -
neither text nor images - the bot asks for a question.

## "Извините, произошла ошибка" in Discord

The bot hides details from the chat; they are in the log:

```
Ошибка Api: AuthenticationError: ...
Ошибка Api: NotFoundError: ...
Ошибка Api: RateLimitError: ...
```

- `AuthenticationError` - wrong API key;
- `NotFoundError` - the provider has no such model, or `API URL` is wrong;
- `RateLimitError` - the provider's own limits were hit;
- `APIConnectionError` - no network, or the address is unreachable.

## The tray icon does not appear

```
Не удалось создать значок в трее: ...
Трей недоступен - сворачиваю как обычно.
```

`pystray`/`Pillow` are not installed, or the system tray is unavailable. The app
works without a tray, minimizing like a normal window. Install the dependencies:
`python -m pip install -r requirements.txt`.

## Building the exe

```
Ошибка сборки: PyInstaller завершился с кодом ...
```

- close the running `discord_ai_bot.exe` - PyInstaller cannot overwrite a busy
  file;
- `ERROR: Unable to find ... app.ico` - run the build from the project folder;
- delete `build\` if the build behaves strangely, then try again.

When launching the exe a dialog may appear:

```
Could not create temporary directory!
```

PyInstaller could not unpack itself into the Windows temporary folder. The causes
are usually external: `%TEMP%` is unavailable or full, an antivirus blocks
unpacking, security policies forbid creating folders. Cleaning `%TEMP%`, adding
an antivirus exclusion and running from an ordinary folder on a local disk usually
help.

## Settings were reset

`config.json` is read as empty when it is corrupted, unavailable, or the tokens
were encrypted for another user or computer (DPAPI). In that case the app opens
with empty fields - just enter the tokens again.