from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import FSInputFile, Message
from core.context import AppContext

try:
    from aiogram.types import ChatMemberUpdated
except ImportError:
    ChatMemberUpdated = object

from core.context import TEXT
from settings import PROJECT_NAME, render_text_template
from plugins.core_plugin.stats import log_command_usage, log_event
from core.manifest import render_summary
from database.sqlite_db import user_exists, create_user_if_missing
from .service import get_changelog


def get_member_departure_reason(event: ChatMemberUpdated) -> str | None:
    """Return a Telegram-supported reason for a user departure, if this is one."""
    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    if old_status == new_status:
        return None
    if new_status == "left":
        return "left"
    if new_status == "kicked":
        return "kicked"
    if new_status == "banned":
        return "banned"
    return None


def format_farewell_name(event: ChatMemberUpdated) -> str:
    user = event.new_chat_member.user
    name = " ".join(part for part in (user.first_name, user.last_name) if part)
    if not name:
        name = f"@{user.username}" if user.username else "Участник"
    return escape(name)


def register_handlers(context: AppContext) -> Router:
    router = Router(name="core-plugin")
    logger = context.logger

    chat_member_decorator = getattr(router, "chat_member", None)
    if chat_member_decorator is not None:
        @chat_member_decorator(F.chat.id == context.channel)
        async def farewell_on_departure(event: ChatMemberUpdated):
            reason = get_member_departure_reason(event)
            if reason is None:
                return

            name = format_farewell_name(event)
            log_event(
                "member_departure",
                bot="predlojka",
                user_id=event.new_chat_member.user.id,
                chat_id=event.chat.id,
                metadata={
                    "reason": reason,
                    "old_status": event.old_chat_member.status,
                    "new_status": event.new_chat_member.status,
                },
            )

            try:
                await event.bot.send_message(
                    event.chat.id,
                    TEXT("farewell_message", name=name),
                    parse_mode="HTML",
                )
            except Exception as error:
                logger.error("Не удалось отправить прощальное сообщение: %s", error)

    @router.message(Command("start"))
    async def start(message: Message):
        log_command_usage("predlojka", "start", message)
        if await user_exists(message.from_user.id):
            await message.reply(text="С возвращением!!! Ожидаем постов)")
        else:
            await create_user_if_missing(message.from_user.id, message.from_user.first_name, message.from_user.last_name)
            await message.reply(text=f"Добро пожаловать в бота \"{PROJECT_NAME}!\"")
            log_event("user_registered", bot="predlojka", user_id=message.from_user.id, chat_id=message.chat.id)

    @router.message(Command("changelog"))
    async def changelog(message: Message):
        file_path, bot_version = get_changelog()
        log_command_usage("predlojka", "changelog", message)

        if file_path is not None:
            await message.answer_document(
                FSInputFile(file_path),
                caption=TEXT("changelog_command", bot_version=bot_version),
                parse_mode="HTML",
            )
        else:
            await message.reply(text=TEXT("err", "changelog_command"))
            logger.error(bot_version)

    @router.message(Command("help"))
    async def help_command(message: Message):
        log_command_usage("predlojka", "help", message)
        try:
            help_string = TEXT("help_info")
            await message.reply(text=help_string, parse_mode="HTML")
        except Exception as error:
            logger.error(error)
            await message.reply(text=TEXT("err", "help_command"))


    @router.message(Command("plugins"))
    async def plugins_command(message: Message):
        log_command_usage("predlojka", "plugins", message)
        text = await render_summary()
        await message.reply(text)


    @router.message(Command("terms"))
    async def terms_command(message: Message):
        log_command_usage("predlojka", "terms", message)
        try:
            caption = TEXT("terms")
            await message.reply_document(
                FSInputFile("EULA.md"),
                caption=caption,
            )
        except Exception as e:
            logger.error(e)
            await message.reply(text=TEXT("err", "terms_sending"))

    @router.message(Command("privacy"))
    async def privacy_command(message: Message):
        log_command_usage("predlojka", "privacy", message)
        try:
            caption = TEXT("privacy")
            await message.reply_document(
                FSInputFile("PRIVACY.md"),
                caption=caption,
            )
        except Exception as e:
            logger.error(e)
            await message.reply(text=TEXT("err", "privacy_sending"))

    return router
