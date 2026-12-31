"""
Централизованная конфигурация Reolo Bot.
"""

from __future__ import annotations

import sys
import tomllib

from dataclasses import dataclass
from pathlib import Path
from typing import Any


# ============================================================
# Exceptions
# ============================================================

class ConfigError(Exception):
    """Ошибка конфигурации приложения."""


# ============================================================
# Data structures
# ============================================================

@dataclass(frozen=True)
class AppConfig:
    debug_mode: bool
    hibernation: bool
    private_channel: str
    mode: str
    event_history_capacity: int | None = None


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    user: str
    password: str
    name: str


@dataclass(frozen=True)
class BotTokens:
    predlojka: str
    rpg: str
    bank: str


@dataclass(frozen=True)
class TelegramIDs:
    channel: int
    admin: int
    channel_red: int
    chat_mishas_den: int
    backup_chat: int


@dataclass(frozen=True)
class AIConfig:
    catalog_id: str
    key_id: str
    secret_key: str


@dataclass(frozen=True)
class VKConfig:
    enabled: bool
    token: str
    group_id: int
    owner_id: int
    api_version: str


@dataclass(frozen=True)
class Config:
    config_version: str

    app: AppConfig
    database: DatabaseConfig
    tokens: BotTokens
    ids: TelegramIDs

    locations: dict[str, tuple[float, float]]

    ai: AIConfig
    vk: VKConfig


# ============================================================
# Helpers
# ============================================================

def get_section(data: dict, name: str) -> dict:
    """Получает секцию конфигурации."""

    section = data.get(name)

    if not isinstance(section, dict):
        raise ConfigError(f"Отсутствует секция [{name}]")

    return section


def get_required(data: dict, key: str, section: str) -> Any:
    """Получает обязательный параметр."""

    value = data.get(key)

    if value is None or value == "":
        raise ConfigError(
            f"Не указан параметр '{key}' в секции [{section}]"
        )

    if isinstance(value, str) and not value.strip():
        raise ConfigError(
            f"Параметр '{key}' в секции [{section}] пуст"
        )

    return value


def get_int(data: dict, key: str, section: str) -> int:
    """Получает целочисленный параметр."""

    value = get_required(data, key, section)

    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(
            f"Параметр '{key}' в секции [{section}] должен быть числом"
        )

    return value


def get_bool(data: dict, key: str, section: str) -> bool:
    """Получает логический параметр."""

    value = get_required(data, key, section)

    if not isinstance(value, bool):
        raise ConfigError(
            f"Параметр '{key}' в секции [{section}] "
            f"должен иметь значение true или false"
        )

    return value

def get_optional_string(data: dict, key: str, section: str) -> str:
    value = data.get(key, "")

    if not isinstance(value, str):
        raise ConfigError(
            f"Параметр '{key}' в [{section}] должен быть строкой"
        )

    return value


# ============================================================
# Configuration loader
# ============================================================

def load_config(
    path: Path | str | None = None
) -> Config:

    if path is None:
        path = Path(__file__).resolve().parent / "config.toml"

    path = Path(path)

    # ---------------- Load TOML ----------------

    try:
        with path.open("rb") as file:
            data = tomllib.load(file)

    except FileNotFoundError:
        raise ConfigError(
            f"Не найден файл конфигурации: {path}\n"
            "Создайте config.toml или запустите программу с --setup."
        )

    except tomllib.TOMLDecodeError as error:
        raise ConfigError(
            f"Ошибка синтаксиса TOML:\n{error}"
        )

    # ---------------- Application ----------------

    app = get_section(data, "app")

    debug_mode = get_bool(app, "debug_mode", "app")

    mode = "debug" if debug_mode else "normal"

    event_history_capacity = None
    if "event_history_capacity" in app:
        event_history_capacity = get_int(app, "event_history_capacity", "app")
        if not 0 <= event_history_capacity <= sys.maxsize:
            raise ConfigError(
                f"Параметр 'event_history_capacity' в [app] должен быть от 0 до {sys.maxsize}"
            )

    app_config = AppConfig(
        debug_mode=debug_mode,
        hibernation=get_bool(app, "hibernation", "app"),
        private_channel=get_required(
            app, "private_channel", "app"
        ),
        mode=mode,
        event_history_capacity=event_history_capacity
    )

    # ---------------- PostgreSQL ----------------

    db = get_section(data, "database")

    database_config = DatabaseConfig(
        host=get_required(db, "host", "database"),
        port=get_int(db, "port", "database"),
        user=get_required(db, "user", "database"),
        password=get_required(db, "password", "database"),
        name=get_required(db, "name", "database")
    )

    # ---------------- Tokens ----------------

    tokens_section = get_section(data, "tokens")
    selected_tokens = get_section(tokens_section, mode)

    tokens_config = BotTokens(
        predlojka=get_required(
            selected_tokens, "predlojka", f"tokens.{mode}"
        ),
        rpg=get_required(
            selected_tokens, "rpg", f"tokens.{mode}"
        ),
        bank=get_required(
            selected_tokens, "bank", f"tokens.{mode}"
        )
    )

    # ---------------- Telegram IDs ----------------

    ids_section = get_section(data, "ids")
    selected_ids = get_section(ids_section, mode)

    ids_config = TelegramIDs(
        channel=get_int(selected_ids, "channel", f"ids.{mode}"),
        admin=get_int(selected_ids, "admin", f"ids.{mode}"),
        channel_red=get_int(
            selected_ids, "channel_red", f"ids.{mode}"
        ),
        chat_mishas_den=get_int(
            selected_ids, "chat_mishas_den", f"ids.{mode}"
        ),
        backup_chat=get_int(
            selected_ids, "backup_chat", f"ids.{mode}"
        )
    )

    # ---------------- Locations ----------------

    locations_section = get_section(data, "locations")

    locations = {}

    for name, coordinates in locations_section.items():

        if (
            not isinstance(coordinates, list)
            or len(coordinates) != 2
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                for value in coordinates
            )
        ):
            raise ConfigError(
                f"Некорректные координаты города '{name}'"
            )

        locations[name] = (
            float(coordinates[0]),
            float(coordinates[1])
        )

    # ---------------- AI ----------------

    ai = get_section(data, "ai")

    ai_config = AIConfig(
        catalog_id=get_required(ai, "catalog_id", "ai"),
        key_id=get_required(ai, "key_id", "ai"),
        secret_key=get_required(ai, "secret_key", "ai")
    )

    # ---------------- VK ----------------

    vk = get_section(data, "vk")

    vk_enabled = get_bool(vk, "enabled", "vk")

    vk_config = VKConfig(
        enabled=vk_enabled,
        token=(
            get_required(vk, "token", "vk")
            if vk_enabled else ""
        ),
        group_id=get_int(vk, "group_id", "vk"),
        owner_id=get_int(vk, "owner_id", "vk"),
        api_version=get_required(vk, "api_version", "vk")
    )

    # ---------------- Final configuration ----------------

    return Config(
        config_version=get_required(
            data, "config_version", "root"
        ),

        app=app_config,
        database=database_config,
        tokens=tokens_config,
        ids=ids_config,
        locations=locations,
        ai=ai_config,
        vk=vk_config
    )







# ИДЕИ ДЛЯ НАЗВАНИЯ АПДЕЙТОВ

#     IMPERIAL TREASURY (Казначейство Империи) — Большое обновление экономики: банк, налоги, переводы, фонды.
#     MERCANTILE GUILD ACCORD (Договор Купеческой Гильдии) — Добавление магазина, торговли между пользователями, аукциона.
#     INDUSTRIAL FORGING (Промышленная Ковка) — Система крафта предметов, улучшения снаряжения, апгрейда.
#     RESOURCE MANDATE (Ресурсный Мандат) — Введение новых ресурсов (деревья, руда, данные) и системы их сбора.
#
#     CARDMANIA UPDATE
#  
# IMPERIAL DECREE

# Категория 3: Военная Доктрина и Экспансия
# (Для расширения RPG, PvP, кланов, новых локаций)
#     WARFOOTING DIRECTIVE (Директива «На Военном Положении») — PvP-система, дуэли, рейтинги, турниры.
#     LEGION FORMATION (Формирование Легиона) — Система кланов/гильдий/легионов с общими чатами, казной, войнами.
#     FRONTIER EXPANSION (Расширение Фронтира) — Добавление новых локаций для исследования, подземелий, ивентов.
#     VANGUARD ASSAULT (Атака Авангарда) — Масштабные PvE-рейды или мировые боссы.

#     COMMS-ARRAY REVAMP (Модернизация Ком-Массива) — Улучшение личных сообщений от бота, рассылок, системы уведомлений.
#     DIPLOMATIC CABLE (Дипломатическая Линия) — Функции для послов (связь между серверами), система союзов.
#     PROPAGANDIST'S TOOLKIT (Инструментарий Пропагандиста) — Новые виды постов (опросы, мемы), улучшение «Предложки», статистика активности.
#     ARCHIVAL SYSTEM (Архивная Система) — Поиск по прошлым постам, командам, каталог лута/предметов.

#     FORBIDDEN DATASLATE (Запрещённый Датаслейт) — Введение рискованных, но мощных функций (например, лотерея с большим проигрышем/выигрышем, хакинг).
#     ARCANE MACHINERY (Таинственные Механизмы) — Система уникальных, сложных в получении артефактов с особыми эффектами.
#     QUARANTINE PROTOCOL (Карантинный Протокол) — Изоляция «опасных» функций или пользователей (игровая тюрьма, камера с особыми квестами).
#     OMNISSIAH'S BLESSING (Благословение Омниссии) — Глобальный апгрейд всех систем бота, посвящённый «дню рождения» бота или сервера.
