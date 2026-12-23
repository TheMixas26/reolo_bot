from __future__ import annotations

import asyncio
import inspect
import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Awaitable, Callable, Mapping


class EventType(StrEnum):
    POST_APPROVED = "post.approved"


@dataclass(frozen=True, slots=True)
class Event:
    name: str
    payload: Mapping[str, Any]


EventHandler = Callable[[Event], Awaitable[None] | None]


class EventBus:
    """Доставляет события всем подписчикам параллельно."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}
        self._logger = logger or logging.getLogger(__name__)

    def subscribe(self, event_name: str | EventType, handler: EventHandler) -> None:
        handlers = self._handlers.setdefault(str(event_name), [])
        if handler not in handlers:
            handlers.append(handler)

    def unsubscribe(self, event_name: str | EventType, handler: EventHandler) -> None:
        handlers = self._handlers.get(str(event_name))
        if handlers is None:
            return
        try:
            handlers.remove(handler)
        except ValueError:
            return
        if not handlers:
            del self._handlers[str(event_name)]

    async def emit(self, event_name: str | EventType, **payload: Any) -> list[Exception]:
        name = str(event_name)
        event = Event(name=name, payload=dict(payload))

        async def deliver(handler: EventHandler) -> Exception | None:
            try:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
            except Exception as error:
                self._logger.exception("Обработчик события %s завершился с ошибкой: %r", name, handler)
                return error
            return None

        results = await asyncio.gather(
            *(deliver(handler) for handler in tuple(self._handlers.get(name, ())))
        )
        return [result for result in results if result is not None]
