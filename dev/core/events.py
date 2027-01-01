from __future__ import annotations

import asyncio
import inspect
import logging
import re
from collections import deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Mapping


@dataclass(frozen=True, slots=True)
class Event:
    name: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class EventDefinition:
    name: str
    owner: str
    description: str


EventHandler = Callable[[Event], Awaitable[None] | None]
DEFAULT_HISTORY_CAPACITY = 100
_EVENT_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")

# TODO: подумать, надо ли мне в проекте ещё CommandBus и QueryBus, при неоюходимости - разработать
# TODO: пока что метим на... не знаю, 1.3, 1.4?.. Или в одном обновлении с веб-панелью...
class EventBus:
    """Доставляет события параллельно. При history_capacity=0 история отключена."""

    def __init__(
        self, logger: logging.Logger | None = None, *, history_capacity: int | None = None
    ) -> None:
        if history_capacity is None:
            history_capacity = DEFAULT_HISTORY_CAPACITY
        if isinstance(history_capacity, bool) or not isinstance(history_capacity, int):
            raise TypeError("history_capacity должен быть целым числом.")

        self._definitions: dict[str, EventDefinition] = {}
        self._handlers: dict[str, list[EventHandler]] = {}
        self._event_history: deque[Event] = deque(maxlen=history_capacity)
        self._logger = logger or logging.getLogger(__name__)

    def register_event(self, event_name: str, *, owner: str, description: str = "") -> None:
        """Регистрирует событие; повторная регистрация владельцем идемпотентна."""
        if not _EVENT_NAME_PATTERN.fullmatch(event_name):
            raise ValueError(
                f"Некорректное имя события {event_name!r}: используйте формат 'plugin.action'."
            )
        normalized_owner = owner.strip()
        if not normalized_owner:
            raise ValueError("У события должен быть указан владелец.")

        existing = self._definitions.get(event_name)
        if existing is not None and existing.owner != normalized_owner:
            raise ValueError(
                f"Событие {event_name!r} уже зарегистрировано плагином {existing.owner!r}."
            )
        if existing is not None and not description:
            description = existing.description
        self._definitions[event_name] = EventDefinition(event_name, normalized_owner, description)

    def registered_events(self) -> tuple[EventDefinition, ...]:
        """Возвращает объявления событий, отсортированные по имени."""
        return tuple(self._definitions[name] for name in sorted(self._definitions))

    @property
    def history_size(self) -> int:
        """Количество событий в диагностической истории."""
        return len(self._event_history)

    def emitted_events(self) -> tuple[Event, ...]:
        """Возвращает снимок последних событий в порядке отправки."""
        return tuple(self._event_history)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        handlers = self._handlers.setdefault(event_name, [])
        if handler not in handlers:
            handlers.append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        handlers = self._handlers.get(event_name)
        if handlers is None:
            return
        try:
            handlers.remove(handler)
        except ValueError:
            return
        if not handlers:
            del self._handlers[event_name]

    async def emit(self, event_name: str, **payload: Any) -> list[Exception]:
        if event_name not in self._definitions:
            raise ValueError(f"Событие {event_name!r} не зарегистрировано.")
        name = event_name
        event = Event(name=name, payload=dict(payload))
        self._event_history.append(event)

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
