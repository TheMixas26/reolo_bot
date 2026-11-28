"""Пример конфигурации бота.

Скопируйте файл в `dev/config.py` и заполните своими значениями:

    cp dev/config.example.py dev/config.py

`dev/config.py` намеренно добавлен в `.gitignore` и не должен попадать
в репозиторий: в нём лежат токены и ключи.
"""

import os

# True — используются тестовые боты/каналы, False — production.
DEBUG_MODE = True
HIBERNATION = False

# ---------------- PostgreSQL ----------------
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
POSTGRES_USER = os.getenv("POSTGRES_USER", "reolo_bot")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "change-me")
POSTGRES_DB = os.getenv("POSTGRES_DB", "reolo_database")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}",
)
POSTGRES_DSN = DATABASE_URL

# ---------------- Telegram ----------------
# ID канала, в который публикуются посты.
channel = 0

PREDLOJKA_TOKEN = "123456:replace-with-predlojka-bot-token"
RPG_TOKEN = "123456:replace-with-rpg-bot-token"
BANK_TOKEN = "123456:replace-with-bank-bot-token"

# Telegram ID администратора.
admin = 0
# ID второго канала/чата, если используется.
channel_red = 0
# Основной чат сообщества.
chat_mishas_den = 0
# Чат для служебных сообщений и бэкапов.
backup_chat = 0

old_location = (0.0, 0.0)

location = [
    {"city": "0.0, 0.0"},
]

# ---------------- VK ----------------
VK_TOKEN = ""
VK_GROUP_ID = 0
VK_OWNER_ID = 0
VK_API_VERSION = "5.199"

# ---------------- Yandex AI ----------------
CATALOG_ID = ""
KEY_ID = ""
SECRET_KEY = ""
