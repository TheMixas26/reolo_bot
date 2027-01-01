# Launch and Setup

## Requirements

- Python `3.11+` (for the built-in `tomllib` module)
- Telegram bot tokens for the needed bots
- Yandex Cloud keys, if `#ai` is used
- VK token, if VK publishing is needed

Installing dependencies:

```bash
pip install -r requirements.txt
```

## Where `config.toml` Should Be Located

The current loader reads `dev/config.toml`. Create it with the interactive wizard:

```bash
python dev/setup_config.py
```

This is important because:

- `dev/config.py` loads the TOML file;
- several paths in the code are resolved relative to the repository root.

Therefore, run the project this way:

```bash
python dev/main.py
```

Running from the `dev/` directory may lead to incorrect relative paths.

## Where to Change Public Parameters

For public project settings, there is a separate file:

```text
dev/settings.py
```

It includes:

- project and bot names;
- username of the card game bot;
- display names of currencies;
- commission for bank transfers;
- calendar names;
- other branding parameters that should not be considered secrets.

## Main `dev/config.toml` Sections

```toml
config_version = "1.0.0"

[app]
debug_mode = false
hibernation = false
private_channel = "IN_DEV"

[database]
host = "localhost"
port = 5432
user = "reolo_bot"
password = "change-me"
name = "reolo_database"

[tokens.normal]
predlojka = "bot-token"
rpg = "bot-token"
bank = "bot-token"

[ids.normal]
channel = 0
admin = 0
channel_red = 0
chat_mishas_den = 0
backup_chat = 0

[locations]
stavropol = [45.0428, 41.9734]

[ai]
catalog_id = ""
key_id = ""
secret_key = ""

[vk]
enabled = false
token = ""
group_id = 0
owner_id = 0
api_version = "5.199"
```

## What is Configured in `config.toml`

- `[app].debug_mode` — launch mode for the test environment;
- `[app].hibernation` — restricted mode for the suggestion bot;
- `[app].event_history_capacity` — optional [event history limit](#event-history);
- `[tokens.*]` — Telegram bot tokens for `normal` and `debug` modes;
- `[ids.*]` — channel, chat and administrator IDs for each mode;
- `[locations]` — city coordinates for weather forecasts;
- `[ai]` — YandexGPT settings;
- `[vk]` — optional VK integration;
- `[database]` — PostgreSQL connection parameters.

The connection can also be overridden with `DATABASE_URL`; it is consumed through `asyncpg`.

The transfer commission is set in `dev/settings.py` through `BANK_TRANSFER_COMMISSION`.

The imperial calendar is created inside `dev/plugins/calendar/service.py` and reads JavaScript rules from `dev/utils/imperial_date_generator.js`.

## Event History

By default, the event bus keeps the latest 100 events and their payloads in memory
for diagnostics. All event names share this limit. Each new event displaces the
oldest once the limit is reached. To change the limit, set `event_history_capacity`
to a non-negative integer under `[app]` in `dev/config.toml` and restart.
Use `event_history_capacity = 0` to disable history while delivery continues.

`context.events.history_size` gives the current count. `context.events.emitted_events()`
returns a tuple of the retained events in emission order. History is lost on restart
and is never used for replay.

## Launch

From the repository root:

```bash
python dev/main.py
```

On startup:

- `bot_errors.log` is recreated;
- plugin texts are loaded;
- handlers and background jobs are registered;
- tests are run with `python -m pytest -q`;
- if tests pass, the scheduler starts;
- the main bot, RPG bot and bank bot start;
- the VK listener starts if the VK adapter is configured.

If tests fail, `dev/main.py` exits and bots are not started.

## Database

The main database is PostgreSQL. Set it in `[database]` in
`dev/config.toml` or override the connection with `DATABASE_URL`.

Tables are created in `dev/database/sqlite_db.py` during plugin initialization.

Scheduled posts and drafts are stored separately:

```text
dev/database/scheduled_posts.json
```

## Logs

Errors and system output are written to:

```text
bot_errors.log
```

The file is recreated when `dev/main.py` starts.
