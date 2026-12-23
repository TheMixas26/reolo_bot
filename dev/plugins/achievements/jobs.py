from plugins.core_plugin.stats import log_event
from core.context import TEXT
from core.events import Event
from .db import get_achievement_by_code, grant_achievement


async def on_post_approved(context, event: Event) -> None:
    """Выдаёт достижение за первый успешно опубликованный пост пользователя."""
    user_id = int(event.payload["user_id"])
    first_post_achievement = await get_achievement_by_code("first_post")
    if first_post_achievement is None:
        return

    granted = await grant_achievement(user_id, first_post_achievement["code"])
    if not granted:
        return

    await context.predlojka_bot.send_message(
        user_id,
        TEXT("new_achievment", name=first_post_achievement["name"], desc=first_post_achievement["description"]),
    )
    log_event(
        "achievement_granted_auto",
        bot="predlojka",
        user_id=user_id,
        metadata={"achievement_code": first_post_achievement["code"]},
    )
