from __future__ import annotations

import asyncio

from plugins.core_plugin.stats import log_event
from core.events import Event
from .service import get_fallback_message


async def process_ai_request(context, event: Event) -> None:
    user_id = int(event.payload["user_id"])
    chat_id = int(event.payload["chat_id"])
    message_id = int(event.payload["message_id"])
    prompt_text = str(event.payload["prompt"])
    name = str(event.payload["display_name"])
    bot = context.predlojka_bot
    response_message = await bot.send_message(
        chat_id,
        "Думаю... (*￣3￣)╭",
        reply_to_message_id=message_id,
    )

    log_event("ai_requested", bot="predlojka", user_id=user_id, chat_id=chat_id)

    try:
        full_text = await asyncio.to_thread(context.ai_service.ask_ai, prompt_text, name)
        await bot.edit_message_text(full_text, chat_id=chat_id, message_id=response_message.message_id)
        log_event("ai_completed", bot="predlojka", user_id=user_id, chat_id=chat_id)
    except Exception as error:
        context.logger.error(f"Ошибка в AI-запросе: {error}")
        log_event(
            "ai_failed",
            bot="predlojka",
            user_id=user_id,
            chat_id=chat_id,
            metadata={"error": str(error)[:300]},
        )
        error_text = get_fallback_message()
        try:
            await bot.edit_message_text(error_text, chat_id=chat_id, message_id=response_message.message_id)
        except Exception:
            await bot.send_message(chat_id, "Извините, ошибка обработки...")


def register_handlers(context) -> None:
    logger = context.logger_factory("ai", persona="Варя")
    logger.say("AI-плагин подключён. #ai обрабатывается через предложку.")
