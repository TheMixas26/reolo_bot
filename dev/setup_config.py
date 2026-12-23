
"""
Первоначальная настройка Reolo Bot.

Создаёт dev/config.toml и проверяет введённые данные.
"""

import json
import os
import sys

from datetime import datetime
from getpass import getpass
from pathlib import Path


# ============================================================
# Paths
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "dev"
CONFIG_PATH = CONFIG_DIR / "config.toml"


# ============================================================
# Console
# ============================================================

class Console:

    PURPLE = "\033[95m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    BOLD = "\033[1m"

    @staticmethod
    def print(text="", color=None):
        if color:
            text = f"{color}{text}{Console.RESET}"

        print(text)

    @staticmethod
    def title(text):
        print()
        Console.print("=" * 55, Console.PURPLE)
        Console.print(text.center(55), Console.BOLD)
        Console.print("=" * 55, Console.PURPLE)
        print()

    @staticmethod
    def section(text):
        print()
        Console.print(f"--- {text} ---", Console.CYAN)

    @staticmethod
    def success(text):
        Console.print(f"[ OK ] {text}", Console.GREEN)

    @staticmethod
    def warning(text):
        Console.print(f"[ !! ] {text}", Console.YELLOW)

    @staticmethod
    def error(text):
        Console.print(f"[ERROR] {text}", Console.RED)


# ============================================================
# Input helpers
# ============================================================

def ask_text(
    prompt: str,
    default: str | None = None,
    required: bool = True
) -> str:

    suffix = f" [{default}]" if default is not None else ""

    while True:
        value = input(f"{prompt}{suffix}: ").strip()

        if not value and default is not None:
            value = default

        if not value and required:
            Console.warning("Это поле обязательно.")
            continue

        return value


def ask_secret(
    prompt: str,
    required: bool = True
) -> str:

    while True:
        value = getpass(f"{prompt}: ").strip()

        if not value and required:
            Console.warning("Это поле обязательно.")
            continue

        return value


def ask_bool(prompt: str, default: bool = False) -> bool:

    default_text = "Y/n" if default else "y/N"

    while True:
        value = input(f"{prompt} [{default_text}]: ").strip().lower()

        if not value:
            return default

        if value in ("y", "yes", "д", "да"):
            return True

        if value in ("n", "no", "н", "нет"):
            return False

        Console.warning("Введите y или n.")


def ask_int(prompt: str, default: int | None = None) -> int:

    while True:
        suffix = f" [{default}]" if default is not None else ""
        value = input(f"{prompt}{suffix}: ").strip()

        if not value and default is not None:
            return default

        try:
            return int(value)
        except ValueError:
            Console.warning("Необходимо ввести целое число.")


def ask_coordinates(prompt: str, default: list | None = None) -> list:

    while True:
        suffix = (
            f" [{default[0]}, {default[1]}]"
            if default else ""
        )

        value = input(f"{prompt}{suffix}: ").strip()

        if not value and default:
            return default

        try:
            parts = [float(x.strip()) for x in value.split(",")]

            if len(parts) != 2:
                raise ValueError

            lat, lon = parts

            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError

            return [lat, lon]

        except ValueError:
            Console.warning(
                "Введите координаты в формате: 45.0428, 41.9734"
            )


# ============================================================
# TOML serializer
# ============================================================

def toml_string(value: str) -> str:
    """Безопасное представление строки TOML."""

    return json.dumps(value, ensure_ascii=False)


def toml_value(value) -> str:

    if isinstance(value, bool):
        return "true" if value else "false"

    if isinstance(value, str):
        return toml_string(value)

    if isinstance(value, (int, float)):
        return str(value)

    if isinstance(value, list):
        return "[" + ", ".join(
            toml_value(item) for item in value
        ) + "]"

    raise TypeError(f"Неподдерживаемый тип TOML: {type(value)}")


def serialize_toml(data: dict) -> str:
    """Преобразует вложенный словарь в TOML."""

    lines = []

    def write_section(section: dict, prefix: str = ""):

        for key, value in section.items():

            if isinstance(value, dict):
                continue

            lines.append(f"{key} = {toml_value(value)}")

        for key, value in section.items():

            if not isinstance(value, dict):
                continue

            section_name = f"{prefix}.{key}" if prefix else key

            lines.append("")
            lines.append(f"[{section_name}]")

            write_section(value, section_name)

    for key, value in data.items():

        if not isinstance(value, dict):
            lines.append(f"{key} = {toml_value(value)}")

    for key, value in data.items():

        if isinstance(value, dict):
            lines.append("")
            lines.append(f"[{key}]")
            write_section(value, key)

    return "\n".join(lines) + "\n"


# ============================================================
# Setup wizard
# ============================================================

def create_config() -> dict:

    Console.title("REOLO BOT | INITIAL SETUP")

    Console.print(
        "Добро пожаловать в мастер первоначальной настройки Reolo Bot."
    )
    Console.print(
        "Заполните необходимые параметры приложения."
    )
    Console.print(
        "Секретные значения вводятся скрыто."
    )

    # --------------------------------------------------------
    # Application
    # --------------------------------------------------------

    Console.section("1. APPLICATION")

    debug_mode = ask_bool(
        "Использовать режим DEBUG?",
        default=False
    )

    hibernation = ask_bool(
        "Включить режим гибернации?",
        default=True
    )

    private_channel = ask_text(
        "Название приватного канала",
        default="IN_DEV"
    )

    mode = "debug" if debug_mode else "normal"

    Console.success(f"Выбран режим: {mode.upper()}")

    # --------------------------------------------------------
    # PostgreSQL
    # --------------------------------------------------------

    Console.section("2. POSTGRESQL")

    database = {
        "host": ask_text("Хост PostgreSQL", "localhost"),
        "port": ask_int("Порт PostgreSQL", 5432),
        "user": ask_text("Пользователь БД", "reolo_bot"),
        "password": ask_secret("Пароль PostgreSQL"),
        "name": ask_text("Название базы данных", "reolo_database")
    }

    # --------------------------------------------------------
    # Telegram tokens
    # --------------------------------------------------------

    Console.section("3. TELEGRAM TOKENS")

    tokens = {}

    for current_mode in ("normal", "debug"):

        Console.print(f"\nНастройка токенов: {current_mode.upper()}")

        tokens[current_mode] = {
            "predlojka": ask_secret(
                "Токен Предложки"
            ),
            "rpg": ask_secret(
                "Токен RPG-бота"
            ),
            "bank": ask_secret(
                "Токен банковского бота"
            )
        }

    # --------------------------------------------------------
    # Telegram IDs
    # --------------------------------------------------------

    Console.section("4. TELEGRAM IDs")

    ids = {}

    id_fields = {
        "channel": "ID основного канала",
        "admin": "ID администратора",
        "channel_red": "ID резервного канала",
        "chat_mishas_den": "ID чата Мишиного Дена",
        "backup_chat": "ID резервного чата"
    }

    for current_mode in ("normal", "debug"):

        Console.print(f"\nНастройка ID: {current_mode.upper()}")

        ids[current_mode] = {}

        for key, description in id_fields.items():
            ids[current_mode][key] = ask_int(description)

    # --------------------------------------------------------
    # Locations
    # --------------------------------------------------------

    Console.section("5. LOCATIONS")

    locations = {}

    if ask_bool("Добавить координаты городов?", True):

        defaults = {
            "stavropol": [45.0428, 41.9734],
            "moscow": [55.7558, 37.6173],
            "saint_petersburg": [59.9343, 30.3351],
            "tula": [54.1930, 37.6173],
            "ekaterinburg": [56.8389, 60.6057]
        }

        for name, coordinates in defaults.items():

            if ask_bool(f"Добавить {name}?", True):
                locations[name] = ask_coordinates(
                    f"Координаты {name}",
                    coordinates
                )

    # --------------------------------------------------------
    # AI
    # --------------------------------------------------------

    Console.section("6. AI")

    ai = {
        "catalog_id": ask_text(
            "AI Catalog ID",
            required=False
        ),
        "key_id": ask_text(
            "AI Key ID",
            required=False
        ),
        "secret_key": ask_secret(
            "AI Secret Key",
            required=False
        )
    }

    # --------------------------------------------------------
    # VK
    # --------------------------------------------------------

    Console.section("7. VK INTEGRATION")

    vk_enabled = ask_bool(
        "Включить интеграцию VK?",
        default=False
    )

    vk = {
        "enabled": vk_enabled,
        "token": "",
        "group_id": 0,
        "owner_id": 0,
        "api_version": "5.199"
    }

    if vk_enabled:

        vk["token"] = ask_secret("VK API Token")
        vk["group_id"] = ask_int("VK Group ID")
        vk["owner_id"] = ask_int("VK Owner ID")
        vk["api_version"] = ask_text(
            "VK API Version",
            "5.199"
        )

    # --------------------------------------------------------
    # Final data
    # --------------------------------------------------------

    return {
        "config_version": "1.0.0",

        "app": {
            "debug_mode": debug_mode,
            "hibernation": hibernation,
            "private_channel": private_channel
        },

        "database": database,

        "tokens": tokens,

        "ids": ids,

        "locations": locations,

        "ai": ai,

        "vk": vk
    }


# ============================================================
# Save configuration
# ============================================================

def save_config(data: dict) -> None:

    import tomllib

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    content = serialize_toml(data)

    # Проверяем TOML до записи.
    try:
        tomllib.loads(content)
    except tomllib.TOMLDecodeError as error:
        raise RuntimeError(
            f"Не удалось сформировать корректный TOML: {error}"
        )

    # Создаём резервную копию существующего файла.
    if CONFIG_PATH.exists():

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        backup_path = CONFIG_DIR / f"config.backup_{timestamp}.toml"

        backup_path.write_bytes(CONFIG_PATH.read_bytes())

        Console.success(
            f"Создана резервная копия: {backup_path.name}"
        )

    # Сначала записываем временный файл.
    temp_path = CONFIG_PATH.with_suffix(".toml.tmp")

    temp_path.write_text(content, encoding="utf-8")

    # На Unix ограничиваем доступ к секретам.
    if os.name == "posix":
        os.chmod(temp_path, 0o600)

    # Атомарно заменяем основной конфиг.
    temp_path.replace(CONFIG_PATH)

    Console.success(f"Конфигурация сохранена: {CONFIG_PATH}")


# ============================================================
# Main setup function
# ============================================================

def run_setup(force: bool = False) -> bool:

    if CONFIG_PATH.exists() and not force:

        Console.success("Конфигурация уже существует.")
        return True

    if CONFIG_PATH.exists():

        Console.warning(
            "Существующая конфигурация будет заменена."
        )

        if not ask_bool("Продолжить?", False):
            Console.warning("Настройка отменена.")
            return False

    data = create_config()

    Console.section("8. SAVING")

    try:
        save_config(data)

    except Exception as error:
        Console.error(f"Ошибка сохранения: {error}")
        return False

    Console.success("Первоначальная настройка завершена!")

    return True


# ============================================================
# Automatic configuration check
# ============================================================

def ensure_config(force: bool = False) -> bool:

    if CONFIG_PATH.exists() and not force:
        return True

    Console.title("REOLO BOT | CONFIGURATION")

    if force:
        Console.warning("Запрошена повторная настройка.")
    else:
        Console.warning("Файл конфигурации не найден!")
        Console.print(
            f"Ожидаемый путь: {CONFIG_PATH}"
        )

    if not sys.stdin.isatty():
        Console.error(
            "Невозможно запустить мастер настройки: "
            "консоль не поддерживает интерактивный ввод."
        )
        return False

    if not force:

        if not ask_bool(
            "Выполнить первоначальную настройку сейчас?",
            default=True
        ):
            Console.warning(
                "Запуск отменён. Создайте конфигурацию "
                "через python setup_config.py"
            )
            return False

    return run_setup(force=force)


# ============================================================
# Standalone execution
# ============================================================

if __name__ == "__main__":

    try:
        success = run_setup(force=True)
        sys.exit(0 if success else 1)

    except KeyboardInterrupt:
        print("\nНастройка прервана пользователем.")
        sys.exit(130)
