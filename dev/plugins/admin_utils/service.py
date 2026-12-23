from settings import render_text_template
from plugins.core_plugin.stats import log_command_usage, log_event
from core.context import TEXT
from aiogram.types import BotCommand, BotCommandScopeChat
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
COMMANDS_FILE_PATH = PROJECT_ROOT / "dev" / "plugins" / "admin_utils" / "commands.txt"


async def set_commands(context, message=None):
        if message and message.from_user.id != context.admin_id:
            return

        scope = BotCommandScopeChat(chat_id=context.admin_id)

        await context.predlojka_bot.set_my_commands(get_commands_for_set(context, "predlojka"))
        await context.predlojka_bot.set_my_commands(
            get_commands_for_set(context, "predlojka", include_admin=True),
            scope=scope
        )
        if context.bank_bot is not None:
            await context.bank_bot.set_my_commands(get_commands_for_set(context, "bank"))
        if context.rpg_bot is not None:
            await context.rpg_bot.set_my_commands(get_commands_for_set(context, "rpg"))
            await context.rpg_bot.set_my_commands(
                get_commands_for_set(context, "rpg", include_admin=True),
                scope=scope,
            )

        if message:
            log_command_usage("predlojka", "setcmd", message)
        log_event("commands_synced", bot="system", metadata={"triggered_by": message.from_user.id if message else "scheduler"})

        if message:
            await message.reply(TEXT('setcmd_successfully'))



def crisis_log(context, message: str):
    for i in range(100):
        context.logger.error(message)


async def crisis_tg(context, message: str):
    """Отправляет администратору сообщение о критической ошибке"""
    try:
        for i in range(10):
            await context.predlojka_bot.send_message(
                context.admin_id,
                message,
                parse_mode='HTML',
                disable_notification=False
            )
    except:
        crisis_log("🚨 КРИТИЧЕСКИЙ КРИЗИС: БОТ УМЕР И НЕ МОЖЕТ СООБЩИТЬ О КРИЗИСЕ")


def get_commands_for_set(context, bot_name: str = "predlojka", include_admin: bool = False) -> list[BotCommand]:
    registry = _load_command_registry(context)
    user_section = registry.get(f"{bot_name}_user", [])
    if not include_admin:
        return user_section
    admin_section = registry.get(f"{bot_name}_admin", [])
    return user_section + admin_section


def _normalize_section_name(raw_name: str) -> str:
    return raw_name.strip().strip("[]").strip().lower()


def _iter_command_files() -> list[Path]:
    search_roots = [PROJECT_ROOT, PROJECT_ROOT / "dev"]
    files: set[Path] = set()

    for root in search_roots:
        if not root.exists():
            continue
        for path in root.rglob("commands.txt"):
            if path.is_file():
                files.add(path.resolve())

    return sorted(files, key=lambda path: str(path))


def _append_commands_from_file(registry: dict[str, list[BotCommand]], file_path: Path, context) -> None:
    current_section = "predlojka_user"

    try:
        with file_path.open("r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue

                if line.startswith("[") and line.endswith("]"):
                    current_section = _normalize_section_name(line)
                    registry.setdefault(current_section, [])
                    continue

                parts = line.split(" - ", 1)
                if len(parts) != 2:
                    if hasattr(context, "logger"):
                        context.logger.warning(f"Неправильный формат строки: {line}")
                    continue

                command_name, description = parts
                command = BotCommand(
                    command=command_name.strip(),
                    description=render_text_template(description.strip()),
                )
                section_commands = registry.setdefault(current_section, [])
                if not any(existing.command == command.command for existing in section_commands):
                    section_commands.append(command)
    except OSError:
        if hasattr(context, "logger"):
            context.logger.warning(f"Не удалось прочитать файл команд: {file_path}")


def _load_command_registry(context) -> dict[str, list[BotCommand]]:
    registry: dict[str, list[BotCommand]] = {}
    command_files = _iter_command_files()

    # Сохраняем поддержку явно заданного файла команд (например, в тестах
    # или при переопределении пути через COMMANDS_FILE_PATH).
    if COMMANDS_FILE_PATH.is_file():
        explicit_file = COMMANDS_FILE_PATH.resolve()
        command_files = [explicit_file] + [path for path in command_files if path != explicit_file]

    if not command_files:
        registry["predlojka_user"] = [
            BotCommand(command="start", description="Запустить бота"),
            BotCommand(command="help", description="Помощь"),
        ]
        return registry

    for command_file in command_files:
        _append_commands_from_file(registry, command_file, context)

    return registry
