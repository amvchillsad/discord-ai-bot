# Architecture

[Русская версия](../architecture.md)

## Modules

| File | Responsibility |
|---|---|
| `bot_app.py` | tkinter window, tray icon, settings input and storage, starting and stopping the bot in a separate thread, local connectivity diagnostics. |
| `bot_core.py` | Everything Discord and API related: message handling, images, token budget, conversation memory, request parameter fallback, console mode. |
| `bot_config.py` | Reading and writing `config.json`, token encryption via DPAPI, conversation history on disk. |

There are no reverse dependencies: `bot_config` knows nothing about Discord and
`bot_core` knows nothing about the window. The window talks to the core through
three functions (`bot_worker`, `stop_bot`, `get_discord_ping`) and receives
events through the `emit(kind, text)` callback.

## Message flow

1. `on_message` drops bot messages and everything where the bot is not mentioned.
2. The mention is stripped from the text, the edges are trimmed.
3. If what remains is `ping`/`пинг`, a connectivity check runs with a global
   10 second cooldown and the message stops there.
4. `build_user_content` builds the request: plain text or a "text + images" list
   with base64 data URLs. More than 3 images or more than 10 MB is refused with
   a text message.
5. The context key is computed: `channel:<id>` in a guild channel (with the
   author name in the history) or `user:<id>` in direct messages.
6. `generate_with_hourly_limit`, under a single lock:
   - drops usage entries older than an hour;
   - checks the budget, computes the input reserve and the answer limit;
   - assembles `messages`: system prompt, channel history, current message;
   - calls `create_completion` (with the parameter fallback);
   - accounts for the actual `usage`;
   - appends the exchange to the history and flushes it to disk.
7. The answer is sent to Discord in chunks of 2000 characters; the first chunk
   carries the author mention.

## Token budget

The window is a sliding hour. `hourly_usage` stores "time, tokens" pairs:

- entries older than 3600 seconds are dropped;
- `used` is the sum of what is left;
- `remaining = hourly_tokens - used`; if `remaining <= 0` the bot replies with
  how many minutes until the budget frees up;
- input reserve: `min(remaining // 2, max(1000, input_estimate))`, where the
  estimate is roughly `text_length / 3` plus 800 tokens per image;
- `request_limit = min(max_tokens, remaining - reserve)`.

If the provider sends no `usage`, the spend is assumed to equal `request_limit`.
If the budget is still exceeded after the answer, the log gets a warning with
the overshoot - it means the request was bigger than the estimate.

## Automatic request parameter fallback

OpenAI-compatible providers disagree on supported parameters, so the request is
assembled in several variants:

1. `max_completion_tokens` + `reasoning_effort` (when one is selected);
2. `max_completion_tokens` only;
3. `max_tokens` only.

On a `400` response the bot inspects the error text: if it names one of the sent
parameters, or contains words like `parameter`, `unsupported`, `unknown`, the
request is repeated with the next variant. If the error is about something else
(the key, the model, the request size), it is raised immediately - there is
nothing to simplify.

The number of the working variant is remembered in `request_state` for the
current run: the following requests go straight to it, with no extra failures.
The log gets a line like:

```
API не принял часть параметров, перешёл на вариант 2 из 3: max_completion_tokens.
Причина: Error code: 400 - Request parameters do not satisfy the contract ...
```

("The API rejected some parameters, switched to variant 2 of 3: ... Reason: ...")

## Conversation memory

- The key is a channel or a person (see above). The value is a
  `deque(maxlen=context_depth)` of `{"role": ..., "content": ...}` entries.
- In guild channels user text is prefixed with the author name both in the
  history and in the current request - otherwise the model attributes one
  person's words to another.
- Up to 200 channels are kept at once; on overflow the least recently used one
  is forgotten.
- A single turn is truncated to 600 characters so a huge message cannot eat the
  whole budget.
- Only text and the `[изображение]` placeholder go into the history; base64
  images are never stored.
- The exchange is written after a successful answer: a failed request does not
  pollute the history.
- With `context_persist = 1` the history is flushed once per exchange
  (`asyncio.to_thread`, atomic write) and loaded lazily on the first access to a
  channel after start.
- Pruning runs at start: files older than 30 days and anything beyond 500 files.
- If the write fails, the bot logs it once and keeps working from RAM -
  `context_save_failed` disables further attempts.

## Threads and synchronization

- The Discord client lives in its own thread: `bot_worker` calls `asyncio.run`.
- Shutdown is `stop_bot`: it sets a flag and closes the client through
  `run_coroutine_threadsafe`. If the loop is not running yet, `on_ready` checks
  the flag and the bot never starts working.
- Diagnostics (`ping`, API check) run in a separate thread through
  `run_coroutine_threadsafe` with a timeout.
- The UI receives events through `queue.Queue` and `root.after(100)` - tkinter
  must not be touched from other threads.
- `hourly_usage_lock` serializes whole requests: budget, history and sending are
  processed one at a time. `history_lock` guards the channel dictionary.

## Security and privacy

- Tokens in `config.json` are encrypted with DPAPI on Windows; on other systems
  they stay in clear text with the `plain:` prefix.
- The `context/` folder gets mode `700` and its files `600` (on Linux/macOS).
- The log never contains tokens or full message text - only the author.
- The history contains exactly what was sent to the model; with memory disabled
  (`0`) nothing is written to disk.

## Limitations

- One instance per history folder: two processes overwrite each other's files.
- No streaming: the answer arrives in one piece and the "typing" indicator stays
  up the whole time.
- No history from the Discord API: the bot only remembers what passed through it.
- No per-user quota: the budget is shared.
- 5xx retries are up to the SDK (`openai` retries a couple of times by default);
  the bot adds no retries of its own.