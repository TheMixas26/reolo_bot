from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from core.context import TEXT
from plugins.core_plugin.stats import log_command_usage


def register_handlers(context) -> Router:
    router = Router(name="calendar-plugin")

    @router.message(Command("today"))
    async def imperial_today(message: Message):
        log_command_usage("predlojka", "today", message)
        try:
            from .service import calendar

            today = calendar.today()
            short_date = calendar.short()
            full_date = calendar.full()
            event = today["event"] if "event" in today else TEXT("today/event_fallback")

            response = TEXT(
                "today/response",
                short_date=short_date,
                full_date=full_date,
                event=event,
            )
            await message.reply(response)
        except Exception as error:
            context.logger.error(f"Ошибка в imperial_today: {error}")
            await message.reply(TEXT("err", "get_today_date"))

    @router.message(Command("nearest_event"))
    async def imperial_nearest_event(message: Message):
        log_command_usage("predlojka", "nearest_event", message)
        try:
            from .service import calendar

            events = calendar.next_events(3)

            response = TEXT("nearest_event/header")
            for event in events:
                response += TEXT(
                    "nearest_event/line",
                    day=f"{event['day']:02d}",
                    month=event["month"],
                    name=event["name"]["title"],
                    days=event["daysLeft"],
                )
            await message.reply(response)
        except Exception as error:
            context.logger.error(f"Ошибка в imperial_nearest_event: {error}")
            await message.reply(TEXT("err", "get_nearest_event"))

    @router.message(Command("all_events"))
    async def imperial_all_events(message: Message):
        log_command_usage("predlojka", "all_events", message)
        try:
            from .service import calendar

            events = calendar.all_events_with_countdown()

            response = TEXT("all_events/header")
            for event in events:
                response += TEXT(
                    "all_events/line",
                    day=f"{event['day']:02d}",
                    month=event["month"],
                    name=event["name"]["title"],
                    days=event["daysLeft"],
                )
            await message.reply(response)
        except Exception as error:
            context.logger.error(f"Ошибка в imperial_all_events: {error}")
            await message.reply(TEXT("err", "get_all_events"))

    return router
