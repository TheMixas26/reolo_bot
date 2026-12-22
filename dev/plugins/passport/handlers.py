import asyncio
import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from .service import render_passport_png

logger = logging.getLogger(__name__)


def _read_avatar_bytes(data) -> bytes | None:
    """
    Судя по всему, Telegram может вернуть либо raw bytes, либо stream-onject или типа того.
    Что-то поменял, вроде теперь аватар не должен сбрасываться в None.
    """
    if data is None:
        return None
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    if hasattr(data, "read"):
        try:
            chunk = data.read()
            if isinstance(chunk, (bytes, bytearray)):
                return bytes(chunk)
        except Exception as e:
            logger.exception(e)
            raise(ValueError)
    return None


def register_handlers(context) -> Router:
    router = Router(name="passport-plugin")

    @router.message(Command("passport"))
    async def passport_command(message: Message):
        user = message.from_user
        first_name = (user.first_name or "Неведомый").strip() or "Неведомый"
        last_name = (user.last_name or "").strip()

        avatar_bytes = None
        try:
            profile_photos = await message.bot.get_user_profile_photos(user.id)
            if profile_photos.total_count:
                file_id = await message.bot.get_file(profile_photos.photos[0][-1].file_id)
                download_result = await message.bot.download_file(file_id.file_path)
                avatar_bytes = _read_avatar_bytes(download_result)
        except ValueError:
            await message.reply("Не получилось прочитать аватар! Обратитесь к админу.")

        except Exception as e:
            logger.exception(f"Не удалось скачать аватар пользователя {user.id} для паспорта\n\n{e}")
            avatar_bytes = None

        png = await asyncio.to_thread(
            render_passport_png,
            first_name,
            last_name if last_name else None,
            avatar_bytes,
        )
        caption = f"Паспорт {first_name} {last_name}".strip() if last_name else f"Паспорт {first_name}"
        await message.answer_photo(
            BufferedInputFile(png, filename="passport.png"),
            caption=caption,
        )

    return router