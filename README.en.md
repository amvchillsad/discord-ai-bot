# Discord AI bot

**English** | [Русский](README.md)

Discord bot: replies to mentions through any OpenAI-compatible API, understands
images, remembers the conversation and stays within a configured hourly token
budget. Ships with a tkinter window and a tray icon, plus a headless console
mode for servers.

Current version: 1.1.0

## Features

- replies to mentions (`@Bot question`), up to 3 images of 10 MB each;
- per-channel conversation memory, saved to disk and pruned over time;
- hourly token budget with an honest "when the budget frees up" message;
- automatic request parameter fallback for picky providers (`reasoning_effort`,
  `max_completion_tokens`, `max_tokens`);
- special users with an extra instruction for the model;
- settings and tokens (DPAPI on Windows) persist between runs;
- interface and bot messages in Russian or English (selector in the window);
- one-file `.exe` build via PyInstaller.

## Quick start

1. Install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

2. Grab the bot token in the
   [Developer Portal](https://discord.com/developers/applications) and enable
   **MESSAGE CONTENT INTENT** (Bot -> Privileged Gateway Intents). Without it
   the bot cannot read message text.

3. Start the window and fill in the fields:

```powershell
python bot_app.py
```

4. Press "Запустить" (Start) and mention the bot on your server.

Console mode only? Set the environment variables and run `python bot_core.py` -
details in [configuration](docs/en/configuration.md).

## Documentation

| Page | Contents |
|---|---|
| [Usage](docs/en/usage.md) | bot permissions, mentions, ping, images, memory, window and tray, persona |
| [Configuration](docs/en/configuration.md) | `config.json`, every key and environment variable, defaults, `reasoning_effort`, history on disk |
| [Architecture](docs/en/architecture.md) | modules, message flow, token budget, parameter fallback, synchronization |
| [Troubleshooting](docs/en/troubleshooting.md) | what a log line means and what to do about it |

## Building the exe

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The result is `dist\discord_ai_bot.exe` (~30 MB, nothing else needed next to it).
Close the running bot before building, otherwise the file cannot be overwritten.

## Project layout

```
bot_app.py            window, tray icon, settings storage
bot_core.py           Discord client, API calls, budgets, conversation memory
bot_config.py         config, token encryption, history on disk
discord_ai_bot.spec   PyInstaller configuration
build.ps1             exe build script
docs/                 documentation (Russian in docs/, English in docs/en/)
app.ico               application and tray icon
```

## Things worth knowing

- The token budget is shared by the whole bot, not per user.
- API requests are serialized: while the model answers one person, the rest wait.
- Conversation memory makes every request bigger - depth 10 is roughly
  +300-600 tokens per message.
- The history assumes a single running bot instance.
- Character and reply style live in the system prompt inside `bot_core.py`.

## License

MIT, see [LICENSE.txt](LICENSE.txt).
