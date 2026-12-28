from __future__ import annotations

import asyncio


async def run_listener(context, adapter) -> None:
    logger = context.logger.getChild("vk")
    logger.info("VK listener started.")

    while not adapter.is_stopping:
        try:
            async for update in adapter.listen():
                if adapter.is_stopping:
                    return
                if update.get("type") != "message_new":
                    continue

                message = update.get("object", {}).get("message", {})
                if not message or message.get("out"):
                    continue
                if int(message.get("from_id", 0)) <= 0:
                    continue

                post = await adapter.create_post_from_event(update)
                errors = await context.events.emit(
                    "platform.message_received",
                    post=post,
                )
                if errors:
                    logger.error(
                        "VK message processing failed with %d handler error(s).",
                        len(errors),
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            if adapter.is_stopping:
                return
            logger.exception("VK listener failed; retrying in 2 seconds.")
            await asyncio.sleep(2)


def register_services(context, adapter) -> None:
    context.register_background_service(
        lambda: run_listener(context, adapter),
        shutdown=adapter.close,
    )