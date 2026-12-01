# Configuration

[Русская версия](../configuration.md)

## Where the settings live

Settings are stored in a single JSON file:

| System | Path |
|---|---|
| Windows | `%APPDATA%\discord_ai_bot\config.json` |
| Linux, macOS | `~/.config/discord_ai_bot/config.json` |

The file is created on the first launch of the GUI or on the first settings
save. The `context/` folder sits next to it - that is the conversation history
(see [Conversation memory](#conversation-memory)).

## Format

```json
{
  "discord_token": "dpapi:AQAAANCMnd8BFd...",
  "api_key": "dpapi:AQAAANCMnd8BFd...",
  "model": "deepseek-flash",
  "base_url": "https://api.deepseek.com/anthropic",
  "reasoning_effort": "none",
  "max_tokens": "2000",
  "hourly_tokens": "20000",
  "context_depth": "10",
  "context_persist": "1"
}
```

Every value is stored as a string, so any version reads the file the same way.

## Keys

| Key | Default | Purpose |
|---|---|---|
| `discord_token` | - | Bot token from the Discord Developer Portal. Required. |
| `api_key` | - | Key for the OpenAI-compatible API. Required. |
| `model` | `deepseek-flash` | Model name your provider understands. |
| `base_url` | `https://api.deepseek.com/anthropic` | API address. Must start with `https://` or `http://`. |
| `reasoning_effort` | `low` | `none`, `low`, `high`, `max`, or an empty string meaning "do not send the parameter at all". |
| `max_tokens` | `1000` | Maximum answer length, from 1 to 131072. |
| `hourly_tokens` | `10000` | Shared budget per sliding hour, from 1 to 100000000. |
| `context_depth` | `10` | How many recent turns to remember per channel, from 0 to 100. `0` disables memory. |
| `context_persist` | `1` | `1` saves the history to disk, `0` keeps it in memory only. |
| `language` | `ru` | Interface and message language: `ru` or `en`. Applied on start. |

`max_tokens` cannot be greater than `hourly_tokens`.

## Secrets

`discord_token` and `api_key` are the only encrypted fields.

- `dpapi:` - encrypted with Windows DPAPI. Only the same user on the same
  computer can decrypt it, so moving the file to another machine means entering
  the tokens again.
- `plain:` - clear text. This happens on Linux and macOS where DPAPI does not
  exist, or when encryption failed.

On a server with `plain:` keep the file private: `chmod 600` on the file and
`chmod 700` on the folder. The app already sets those rights on `context/`.

## Window fields

| Field | What it does | Validation on start |
|---|---|---|
| Discord token | bot token, hidden behind asterisks | not empty |
| API key | API key, hidden behind asterisks | not empty |
| Модель (Model) | model name | not empty |
| API URL | API address | starts with `https://` or `http://` |
| Лимит ответа (Answer limit) | `max_tokens` | 1 ... 131072 |
| Общий лимит/час (Hourly limit) | `hourly_tokens` | 1 ... 100000000, not below the answer limit |
| Усилия рассуждение (Reasoning effort) | `reasoning_effort` | value from the list |
| Глубина контекста (Context depth) | `context_depth` | 0 ... 100 |
| хранить на диске (Keep on disk) | `context_persist` | checkbox |
| Язык (Language) | interface and message language | `ru` or `en` |

The "Вставить" (Paste) button next to a field takes text from the clipboard.
Settings are saved when the bot starts and when the window closes.

## Environment variables (console mode)

For a headless run (`python bot_core.py`):

| Variable | Default | Purpose |
|---|---|---|
| `DISCORD_TOKEN` | - | Discord token, required |
| `API_KEY` | - | API key, required |
| `API_MODEL` | `deepseek-flash` | model name |
| `API_BASE_URL` | `https://api.deepseek.com/anthropic` | API address |
| `REASONING_EFFORT` | `low` | `none`/`low`/`high`/`max` or empty |
| `MAX_OUTPUT_TOKENS` | `1000` | answer limit |
| `HOURLY_TOKEN_LIMIT` | `10000` | hourly token limit |
| `CONTEXT_DEPTH` | `10` | conversation memory depth, `0` disables it |
| `CONTEXT_PERSIST` | `1` | `0` stops writing history to disk |
| `LANGUAGE` | `ru` | log and message language: `ru` or `en` |

Console mode does not read or modify the settings file - every value comes from
the environment.

## reasoning_effort

The list in the window: `none`, `low`, `high`, `max`, "не отправлять"
(do not send).

- "не отправлять" - the parameter is not sent at all, the provider decides;
- `none` - reasoning is turned off;
- `off`, `medium` and `minimal` are not used: some providers answer them with
  `400 unsupported_parameter_value`. Old saved values `off` and `medium` are
  displayed as `none` and `high` when the window opens.

If a provider still rejects the parameter, the bot does not crash: it repeats the
request without `reasoning_effort` (and with `max_tokens` instead of
`max_completion_tokens` when needed) and writes what the API disliked into the
log. Details: [architecture](architecture.md#automatic-request-parameter-fallback).

## Language

The language comes from the "Язык" field in the window or from the `language`
key in the settings file; console mode reads the `LANGUAGE` variable. Available
values are `ru` and `en`, `ru` by default.

- changing the language in the window takes effect after the application
  restarts (the window is built once at startup);
- the window labels, the log, the bot messages in Discord (limits, errors,
  images) and the system prompt are translated;
- model replies do not depend on the interface language: the bot answers in the
  user's language;
- `SPECIAL_USERS` notes are inserted as written and are not translated.

## Conversation memory

`context_depth` counts **turns from both sides**: depth 10 is roughly five
question-and-answer exchanges.

- In guild channels the history belongs to the channel and user lines are
  prefixed with the author name: `Вася: привет`. In direct messages every person
  has a private history without prefixes.
- Up to 200 channels live in memory at the same time; the oldest one is
  forgotten.
- A single turn is truncated to 600 characters.

With `context_persist = 1` the history is written to disk:

```
%APPDATA%\discord_ai_bot\context\channel_1234567890.json
```

```json
{
  "version": 1,
  "saved_at": 1774512345.25,
  "entries": [
    {"role": "user", "content": "Привет"},
    {"role": "assistant", "content": "Привет! Как дела?"}
  ]
}
```

- writes are atomic: `.tmp` first, then the file is replaced;
- a broken or foreign JSON file is treated as an empty history, the bot survives;
- files older than 30 days and everything beyond 500 files are removed at start;
- if the disk is unavailable (read-only, full, no permissions) the bot keeps
  working with memory in RAM and logs it once;
- lowering the depth trims the old file to the new size on the next reply.

Everything stored is exactly what goes into the model. There is no separate
archive: the file and the prompt always have the same size.
