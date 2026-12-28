# Запуск и настройка

> [INFO]
> Проект полностью сменил архитектуру с синхронной на ассинхронную.
> Это значит, что любая информация здесь модет быть недостоверной.
> Устаревшая информация отмечается [!] перед началом блока. Будьте бдительны!

## Требования

- Python `3.11+` (для встроенного модуля `tomllib`)
- Telegram bot tokens для нужных ботов
- ключи Yandex Cloud, если используется `#ai`
- VK token, если нужна публикация во VK

Установка зависимостей:

```bash
pip install -r requirements.txt
```

## Где должен лежать `config.toml`

Текущий загрузчик читает `dev/config.toml`. Создать файл с правильными
секциями можно интерактивным мастером:

```bash
python dev/setup_config.py
```

Это важно по двум причинам:

- `dev/config.py` загружает именно TOML-файл;
- часть путей в коде задана относительно корня репозитория.

Поэтому запускать проект стоит именно так:

```bash
python dev/main.py
```

Запуск из каталога `dev/` может привести к неправильным относительным путям.

## Где менять несекретные параметры

Для публичных настроек проекта есть отдельный файл:

```text
dev/settings.py
```

Туда вынесены:

- названия проекта и ботов;
- username карточного бота;
- отображаемые названия валюты;
- комиссия банковых переводов;
- названия календаря;
- другие параметры брендинга, которые не должны считаться секретами.

## Основные секции `dev/config.toml`

Мастер создаёт конфигурацию следующей структуры:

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

## Что настраивается в `config.toml`

- `[app].debug_mode` — режим запуска для тестового окружения;
- `[app].hibernation` — ограниченный режим работы предложки;
- `[tokens.*]` — токены Telegram-ботов для режимов `normal` и `debug`;
- `[ids.*]` — ID каналов, чатов и администратора для каждого режима;
- `[locations]` — координаты городов для прогноза погоды;
- `[ai]` — настройки YandexGPT;
- `[vk]` — опциональная интеграция VK.
- `[database]` — параметры PostgreSQL.

Либо можно переопределить подключение переменной окружения `DATABASE_URL`;
подключение всё равно создаётся через `asyncpg`.

Комиссия переводов задаётся в `dev/settings.py` через `BANK_TRANSFER_COMMISSION`.

Имперский календарь создаётся внутри `dev/plugins/calendar/service.py` и читает JavaScript-правила из `dev/utils/imperial_date_generator.js`.

## Запуск

Из корня репозитория:

```bash
python dev/main.py
```

При старте:

- пересоздаётся `bot_errors.log`;
- загружаются тексты плагинов;
- регистрируются обработчики и фоновые задачи;
- запускаются тесты командой `python -m pytest -q`;
- если тесты прошли, стартует планировщик;
- запускаются основной бот, RPG-бот и банковый бот ([!]);
- VK-listener запускается автоматически, если в `[vk]` указано `enabled = true`;
  для публикаций укажите токен сообщества и `group_id`.

Если тесты падают, `dev/main.py` завершает работу и боты не запускаются.

## [!] База данных

[!] Основная база — PostgreSQL. Подключение задаётся `[database]` в
`dev/config.toml` или переменной `DATABASE_URL`.

Таблицы создаются в `dev/database/sqlite_db.py` при инициализации плагинов
после запуска event loop.

Отложенные публикации и черновики хранятся отдельно:

```text
dev/database/scheduled_posts.json
```

## Логи

Ошибки и служебный вывод пишутся в:

```text
bot_errors.log
```

Файл пересоздаётся при старте `dev/main.py`.
