from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, TypeVar


_T = TypeVar("_T")
_background_tasks: set[asyncio.Task[Any]] = set()


def create_background_task(
    coroutine: Coroutine[Any, Any, _T],
    *,
    name: str,
    logger: logging.Logger,
) -> asyncio.Task[_T]:
    task = asyncio.create_task(coroutine, name=name)
    _background_tasks.add(task)

    def report_failure(completed: asyncio.Task[Any]) -> None:
        _background_tasks.discard(completed)
        if completed.cancelled():
            return

        error = completed.exception()
        if error is not None:
            logger.error(
                "Background task %s failed",
                completed.get_name(),
                exc_info=(type(error), error, error.__traceback__),
            )

    task.add_done_callback(report_failure)
    return task


async def cancel_background_tasks() -> None:
    tasks = tuple(_background_tasks)
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)