from __future__ import annotations

import asyncio
import logging
import types
import unittest
from unittest.mock import AsyncMock, patch

from tests.support import isolated_project_imports


class EventBusTests(unittest.TestCase):
    def test_all_subscribers_receive_the_same_event_concurrently(self):
        with isolated_project_imports():
            from core.events import EventBus, EventType

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                second_subscriber_started = asyncio.Event()
                received = []

                async def first(event):
                    await asyncio.wait_for(second_subscriber_started.wait(), timeout=1)
                    received.append(("first", event.payload["user_id"]))

                async def second(event):
                    second_subscriber_started.set()
                    received.append(("second", event.payload["user_id"]))

                bus.subscribe(EventType.POST_APPROVED, first)
                bus.subscribe(EventType.POST_APPROVED, second)
                failures = await bus.emit(EventType.POST_APPROVED, user_id=42)

                self.assertEqual(failures, [])
                self.assertCountEqual(received, [("first", 42), ("second", 42)])

            asyncio.run(run())

    def test_bank_and_achievements_subscribe_to_approved_post(self):
        with isolated_project_imports():
            from core.events import EventBus, EventType
            from plugins.achievements import jobs as achievement_jobs
            from plugins.bank import service as bank_service

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                context = types.SimpleNamespace(
                    predlojka_bot=types.SimpleNamespace(send_message=AsyncMock())
                )
                bus.subscribe(EventType.POST_APPROVED, bank_service.reward_approved_post)
                bus.subscribe(
                    EventType.POST_APPROVED,
                    lambda event: achievement_jobs.on_post_approved(context, event),
                )

                with patch.object(bank_service, "add_balance", AsyncMock(return_value=25)) as add_balance, \
                     patch.object(bank_service, "log_event") as bank_log, \
                     patch.object(
                         achievement_jobs,
                         "get_achievement_by_code",
                         AsyncMock(return_value={
                             "code": "first_post",
                             "name": "First post",
                             "description": "First approved post",
                         }),
                     ), \
                     patch.object(achievement_jobs, "grant_achievement", AsyncMock(return_value=True)) as grant, \
                     patch.object(achievement_jobs, "log_event") as achievement_log:
                    failures = await bus.emit(
                        EventType.POST_APPROVED,
                        user_id=7,
                        post_id="telegram:20:30",
                    )

                self.assertEqual(failures, [])
                add_balance.assert_awaited_once_with(7, bank_service.POST_REWARD_PER_APPROVED_POST)
                bank_log.assert_called_once()
                grant.assert_awaited_once_with(7, "first_post")
                context.predlojka_bot.send_message.assert_awaited_once()
                achievement_log.assert_called_once()

            asyncio.run(run())

    def test_subscriber_failure_does_not_prevent_other_subscribers(self):
        with isolated_project_imports():
            from core.events import EventBus, EventType

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                received = []

                async def failing(_event):
                    raise RuntimeError("subscriber failed")

                async def succeeding(event):
                    received.append(event.name)

                bus.subscribe(EventType.POST_APPROVED, failing)
                bus.subscribe(EventType.POST_APPROVED, succeeding)
                failures = await bus.emit(EventType.POST_APPROVED)

                self.assertEqual(len(failures), 1)
                self.assertIsInstance(failures[0], RuntimeError)
                self.assertEqual(received, [str(EventType.POST_APPROVED)])

            asyncio.run(run())

    def test_scheduled_album_emits_complete_approval_payload(self):
        with isolated_project_imports():
            from plugins.predlojka import jobs

            async def run():
                record = {
                    "doc_id": 91,
                    "payload": {"media": [], "post_data": {"origin": {}}},
                    "content_type": "album",
                    "is_question": True,
                    "source_user_id": 7,
                }

                with patch.object(jobs, "get_due_scheduled_posts", AsyncMock(return_value=[record])), \
                     patch.object(jobs, "remove_scheduled_post", AsyncMock()), \
                     patch.object(jobs.handlers, "_publish_album_payload", AsyncMock()), \
                     patch.object(jobs.handlers, "_emit_post_approved", AsyncMock()) as emit:
                    await jobs.publish_due_scheduled_posts()

                emit.assert_awaited_once_with(
                    {
                        "media": [],
                        "post_data": {"origin": {}},
                        "source_user_id": 7,
                        "content_type": "album",
                        "is_question": True,
                    }
                )

            asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
