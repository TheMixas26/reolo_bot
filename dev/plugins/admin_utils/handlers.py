import asyncio
import random

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import FSInputFile, Message

from .jobs import backupDB
from .service import set_commands
from core.context import TEXT
from plugins.core_plugin.stats import log_command_usage, log_event
from database.sqlite_db import get_all_users


class AdminStates(StatesGroup):
    waiting_for_fake_post = State()
    waiting_for_broadcast_challenge = State()
    waiting_for_broadcast = State()


def _create_broadcast_challenge() -> tuple[str, int]:
    operation = random.choice(("+", "-"))
    left = random.randint(20, 99)
    right = random.randint(10, 99)

    if operation == "+":
        return f"{left} + {right}", left + right

    if left < right:
        left, right = right, left
    return f"{left} - {right}", left - right


def register_handlers(context) -> Router:
    admin = context.admin_id
    router = Router(name="admin-utils-plugin") 

    def clear_broadcast_waiting(user_id: int) -> None:
        if getattr(context, "broadcast_waiting_for", None) == user_id:
            context.broadcast_waiting_for = None

    @router.message(Command("fake_post"))
    async def handle_fake_post(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            return
        log_command_usage("predlojka", "fake_post", message)

        if message.reply_to_message:
            try:
                caption = message.reply_to_message.caption or message.reply_to_message.text or ""
                await message.bot.copy_message(
                    context.channel,
                    message.chat.id,
                    message.reply_to_message.message_id,
                    caption=caption or None,
                )
                await message.reply(TEXT("fakepost", "successfully"))
                log_event(
                    "fake_post_sent",
                    bot="predlojka",
                    user_id=message.from_user.id,
                    chat_id=message.chat.id,
                    metadata={"mode": "reply_copy"},
                )
                return
            except Exception as error:
                await message.reply(f"{TEXT('err', 'message_forward')}{error}")
                return

        await message.reply(TEXT("fakepost", "start"), parse_mode="MarkdownV2")
        await state.set_state(AdminStates.waiting_for_fake_post)

    @router.message(AdminStates.waiting_for_fake_post)
    async def handle_fake_post_text(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            return
        try:
            await message.bot.send_message(context.channel, message.text)
            await message.answer(TEXT("fakepost", "done"))
            log_event(
                "fake_post_sent",
                bot="predlojka",
                user_id=message.from_user.id,
                chat_id=message.chat.id,
                metadata={"mode": "text"},
            )
        except Exception as error:
            await message.answer(TEXT("err/fake_post_send", error=error))
        finally:
            await state.clear()

    @router.message(Command("stop_bot"))
    async def stop_bot(message: Message):
        if message.from_user.id != admin:
            return
        log_command_usage("predlojka", "stop_bot", message)
        await message.reply(TEXT("stop_bot"))
        await message.answer_photo(FSInputFile("doc/shoot-at-the-server-room-during-the-evacuation.png"))
        raise SystemExit("Бот остановлен администратором")

    @router.message(Command("update_bot"))
    async def update_bot(message: Message):
        if message.from_user.id != admin:
            return
        log_command_usage("predlojka", "update_bot", message)
        await message.reply(TEXT("update_bot"))
        process = await asyncio.create_subprocess_exec("git", "pull")
        await process.wait()
        raise SystemExit("Бот перезапущен администратором")

    @router.message(Command("broadcast"))
    async def public_notify_command(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            await message.answer(TEXT("not_an_admin"))
            return
        log_command_usage("predlojka", "broadcast", message)
        expression, answer = _create_broadcast_challenge()
        await state.update_data(broadcast_answer=answer)
        await state.set_state(AdminStates.waiting_for_broadcast_challenge)
        await message.reply(TEXT("broadcast_start", expression=expression))
        # mark context so other plugins (eg. predlojka) won't intercept the admin's next message
        context.broadcast_waiting_for = message.from_user.id

    @router.message(AdminStates.waiting_for_broadcast_challenge, Command("cancel"))
    @router.message(AdminStates.waiting_for_broadcast, Command("cancel"))
    async def cancel_public_notify(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            await message.answer(TEXT("not_an_admin"))
            return
        await state.clear()
        clear_broadcast_waiting(message.from_user.id)
        await message.reply(TEXT("broadcast_cancelled"))

    @router.message(AdminStates.waiting_for_broadcast_challenge)
    async def handle_broadcast_challenge(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            await message.answer(TEXT("not_an_admin"))
            return

        try:
            answer = int((message.text or "").strip())
        except ValueError:
            await message.reply(TEXT("broadcast_challenge_wrong"))
            return

        challenge_data = await state.get_data()
        if answer != challenge_data.get("broadcast_answer"):
            await message.reply(TEXT("broadcast_challenge_wrong"))
            return

        await state.set_state(AdminStates.waiting_for_broadcast)
        await message.reply(TEXT("broadcast_ready"))

    @router.message(AdminStates.waiting_for_broadcast)
    async def handle_public_notify(message: Message, state: FSMContext):
        if message.from_user.id != admin:
            await message.answer(TEXT("not_an_admin"))
            return
        try:
            users = await get_all_users()
            sent_count = 0
            for user in users:
                try:
                    await message.bot.send_message(user["user_id"], message.text)
                    sent_count += 1
                except Exception as error:
                    context.logger.error(f"Ошибка при отправке сообщения пользователю {user['user_id']}: {error}")
            log_event(
                "broadcast_completed",
                bot="predlojka",
                user_id=message.from_user.id,
                chat_id=message.chat.id,
                metadata={"sent_count": sent_count},
            )
            await message.reply(TEXT("broadcast_done"))
        except Exception as error:
            await message.reply(TEXT("err/broadcast", error=error))
        finally:
            try:
                await state.clear()
            finally:
                clear_broadcast_waiting(message.from_user.id)

    @router.message(Command("send_actual_db"))
    async def send_actual_db(message: Message):
        if message.from_user.id != admin:
            await message.reply(TEXT("not_an_admin"))
            return
        log_command_usage("predlojka", "send_actual_db", message)
        await backupDB(context)
        log_event("backup_requested", bot="predlojka", user_id=message.from_user.id, chat_id=message.chat.id)
        await message.reply(TEXT("backup_successfully_send"))

    @router.message(Command("setcmd"))
    async def initial_send_commands(message: Message):
        await set_commands(context, message)

    @router.message(Command("send_smth"))
    async def handle_send_personal_daily(message: Message):
        log_command_usage("predlojka", "send_smth", message)
        if message.from_user.id != admin:
            return
        command_text = message.text.replace("/send_smth", "").strip()
        try:
            user_id_str, text_to_send = command_text.split("|", 1)
            user_id = int(user_id_str.strip())
            text_to_send = text_to_send.strip()
        except ValueError:
            await message.reply(TEXT("err/send_smth_format"))
            return
        except Exception as error:
            await message.reply(TEXT("err/send_smth_unexpected", error=error))
            return

        try:
            await message.bot.send_message(user_id, text_to_send)
            await message.reply(TEXT("send_smth_success", user_id=user_id))
        except Exception as error:
            await message.reply(TEXT("err/send_smth_failed", user_id=user_id, error=error))

    return router
