# Usage

[Русская версия](../usage.md)

## What you need in Discord

1. Create an application in the
   [Developer Portal](https://discord.com/developers/applications) and get the
   bot token.
2. In **Bot -> Privileged Gateway Intents** enable **MESSAGE CONTENT INTENT**.
   Without it the bot sees messages but not their text, and Discord refuses to
   connect it on a server.
3. Invite the bot with the permissions to read messages, send messages and
   attach files (attaching is optional for image replies but useful).

A ready-made invite link:

```
https://discord.com/oauth2/authorize?client_id=<APP_ID>&scope=bot&permissions=68608
```

`68608` is "View Channels", "Send Messages" and "Read Message History".

## How to talk to the bot

The bot reacts only to messages where it is **mentioned**:

```
@Bot explain what recursion is
```

- without a mention the message is ignored, even in direct messages;
- after the mention you can write anything, the mention itself is stripped;
- a mention with no text and no image gets a request to write a question.

## ping command

```
@Bot ping
```

Answers with the Discord gateway latency and the API response time. The command
is global: after it is used it is unavailable for 10 seconds, and the bot says
how many seconds are left. This protects the API from someone hammering it with
checks.

Both `ping` and `пинг` work, in any case.

## Images

A message may carry up to **3 images**, each up to **10 MB**:

`jpeg`, `png`, `gif`, `webp`, `bmp`, `heic`, `heif`.

The type comes from the attachment metadata, or from the file extension when
Discord does not provide it. With no images the request is plain text. With no
text, the model receives an instruction to describe the image and read any text
visible in it.

Images never enter the conversation history - a `[изображение]` placeholder
takes their place.

## Replies and limits

- The reply addresses the author: it starts with a mention.
- Long replies are split into messages of 2000 characters, the Discord limit.
- The hourly token budget is shared by the whole bot, not per person. When the
  budget runs out the bot replies:
  "часовой лимит токенов исчерпан, попробуйте примерно через N мин".
  Tokens are counted from the actual API usage (prompt + completion + images).
- While the model is thinking about one message, other requests wait in a queue:
  this is how the budget is counted exactly, without races.

## Conversation memory

With a context depth above zero the bot remembers recent turns:

- in a guild channel the history is shared by the channel and every user line is
  prefixed with the author name;
- in direct messages each person has a private history.

In practice the bot can refer to what was said earlier, but every remembered turn
is sent to the API again, so it costs tokens. Depth 10 is roughly +300-600
tokens per message.

There are two ways to wipe a channel's memory:

1. delete the file `%APPDATA%\discord_ai_bot\context\channel_<id>.json`
   (on Linux: `~/.config/discord_ai_bot/context/`);
2. set "Глубина контекста" (context depth) to `0` for one run - new requests go
   without history and the file is overwritten as empty on the next reply.

## Application window

- **Запустить** (Start) - validates the fields and starts the bot in a separate
  thread.
- **Остановить** (Stop) - closes the connection politely; the buttons switch back
  only when the thread has actually finished.
- **Проверить связь** (Check connection) - probes Discord (ping) and the API; the
  result goes to the bottom of the window and to the log. The bot may be stopped.
- **Журнал** (Log) - everything the bot does: connection, token usage, errors.
- **Close button** - asks: "Да" (Yes) minimizes to tray and keeps working,
  "Нет" (No) stops the bot and exits, "Отмена" (Cancel) does nothing.
- Tray icon: "Показать окно" (Show window) and "Выход" (Exit). If `pystray` or
  `Pillow` are missing, the app runs without a tray and minimizes like a normal
  window.
- The minimize button also hides the window into the tray, and the bot keeps
  running.
- **Language** - the list in the buttons row: Russian or English. It switches the
  window labels, the log and the bot messages in Discord; the change takes
  effect after the application restarts. Model replies do not depend on it - the
  bot answers in the user's language.

## Persona and special users

The bot's character is set by the system prompt in `bot_core.py` (inside
`generate_with_hourly_limit`, the `system_content` variable). Version, style and
behavior rules live there too.

`SPECIAL_USERS` in `bot_core.py` is a "Discord ID -> extra instruction"
dictionary. For those people the note is appended to the system prompt:

```python
SPECIAL_USERS = {
    123456789012345678: "This is my friend, keep it simple with him.",
}
```

The ID does not change when the nickname changes, so it is more reliable than a
name. To get an ID: Discord -> Settings -> Advanced -> Developer Mode, then
right-click the nickname -> "Copy ID".

The dictionary is empty by default - the project ships no personal data.

## If something does not work

See [Troubleshooting](troubleshooting.md).