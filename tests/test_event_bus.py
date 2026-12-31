from __future__ import annotations

import asyncio
import gc
import logging
import tempfile
import types
import unittest
import weakref
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from tests.support import isolated_project_imports


class EventBusTests(unittest.TestCase):
    def test_all_subscribers_receive_the_same_event_concurrently(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                event_name = "post.approved"
                bus.register_event(event_name, owner="predlojka")
                second_subscriber_started = asyncio.Event()
                received = []

                async def first(event):
                    await asyncio.wait_for(second_subscriber_started.wait(), timeout=1)
                    received.append(("first", event.payload["user_id"]))

                async def second(event):
                    second_subscriber_started.set()
                    received.append(("second", event.payload["user_id"]))

                bus.subscribe(event_name, first)
                bus.subscribe(event_name, second)
                failures = await bus.emit(event_name, user_id=42)

                self.assertEqual(failures, [])
                self.assertCountEqual(received, [("first", 42), ("second", 42)])

            asyncio.run(run())

    def test_emitted_events_returns_history_in_emission_order(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                bus.register_event("post.approved", owner="predlojka")
                bus.register_event("ai.requested", owner="ai")

                self.assertEqual(bus.emitted_events(), ())

                await bus.emit("post.approved", user_id=42)
                await bus.emit("ai.requested", prompt="hello")

                events = bus.emitted_events()
                self.assertIsInstance(events, tuple)
                self.assertEqual(
                    [(event.name, dict(event.payload)) for event in events],
                    [
                        ("post.approved", {"user_id": 42}),
                        ("ai.requested", {"prompt": "hello"}),
                    ],
                )

            asyncio.run(run())

    def test_default_history_evicts_the_oldest_event(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run():
                bus = EventBus()
                bus.register_event("test.sample", owner="test")
                item = Mock()
                first_item = weakref.ref(item)
                await bus.emit("test.sample", seq=0, item=item)
                del item
                for seq in range(1, 101):
                    await bus.emit("test.sample", seq=seq)

                events = bus.emitted_events()
                self.assertEqual(len(events), 100)
                self.assertEqual([event.payload["seq"] for event in events], list(range(1, 101)))
                self.assertEqual(bus.history_size, len(events))
                gc.collect()
                self.assertIsNone(first_item())

            asyncio.run(run())

    def test_history_limit_does_not_limit_delivery(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run(capacity, expected):
                bus = EventBus(history_capacity=capacity)
                received = []
                for name in ("post.approved", "ai.requested"):
                    bus.register_event(name, owner="test")
                    bus.subscribe(name, received.append)

                for seq, name in enumerate(("post.approved", "ai.requested", "post.approved")):
                    self.assertEqual(await bus.emit(name, seq=seq), [])

                self.assertEqual([event.payload["seq"] for event in received], [0, 1, 2])
                self.assertEqual([event.payload["seq"] for event in bus.emitted_events()], expected)
                self.assertEqual(bus.history_size, len(expected))

            for capacity, expected in ((0, []), (2, [1, 2])):
                with self.subTest(capacity=capacity):
                    asyncio.run(run(capacity, expected))

    def test_app_context_reads_event_history_capacity_from_toml(self):
        with isolated_project_imports(), tempfile.TemporaryDirectory() as directory:
            from config import ConfigError, load_config
            from core.context import AppContext

            path = Path(directory) / "config.toml"
            config = """
config_version = "1.0.0"
database = { host = "test", port = 5432, user = "test", password = "test", name = "test" }
tokens.normal = { predlojka = "test", rpg = "test", bank = "test" }
ids.normal = { channel = 1, admin = 2, channel_red = 3, chat_mishas_den = 4, backup_chat = 5 }
locations = {}
ai = { catalog_id = "test", key_id = "test", secret_key = "test" }
vk = { enabled = false, group_id = 0, owner_id = 0, api_version = "test" }
[app]
debug_mode = false
hibernation = false
private_channel = "test"
"""
            for setting, expected in (
                ("", 2),
                ("event_history_capacity = 1", 1),
                ("event_history_capacity = 0", 0),
            ):
                with self.subTest(setting=setting):
                    path.write_text(config + setting, encoding="utf-8")
                    context = AppContext(
                        scheduler=Mock(),
                        logger=logging.getLogger("test"),
                        config=load_config(path),
                        admin_id=2,
                        chat_mishas_den=4,
                        channel=1,
                        debug_status=False,
                        hybernation_status=False,
                    )
                    for seq in range(2):
                        asyncio.run(context.events.emit("platform.message_received", seq=seq))
                    self.assertEqual(len(context.events.emitted_events()), expected)

            for value in ("-1", "false", "1.5", '"2"'):
                with self.subTest(value=value):
                    path.write_text(config + "event_history_capacity = " + value, encoding="utf-8")
                    with self.assertRaisesRegex(ConfigError, "event_history_capacity"):
                        load_config(path)

    def test_bank_and_achievements_subscribe_to_approved_post(self):
        with isolated_project_imports():
            from core.events import EventBus
            from plugins.achievements import jobs as achievement_jobs
            from plugins.bank import service as bank_service

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                event_name = "post.approved"
                bus.register_event(event_name, owner="predlojka")
                context = types.SimpleNamespace(
                    predlojka_bot=types.SimpleNamespace(send_message=AsyncMock())
                )
                bus.subscribe(event_name, bank_service.reward_approved_post)
                bus.subscribe(
                    event_name,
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
                         event_name,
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

    def test_ai_plugin_handles_request_from_event_bus(self):
        with isolated_project_imports():
            from core.events import EventBus
            from plugins.ai import handlers as ai_handlers
            from plugins.ai.plugin import AIPlugin

            async def run():
                bot = types.SimpleNamespace(
                    send_message=AsyncMock(return_value=types.SimpleNamespace(message_id=55)),
                    edit_message_text=AsyncMock(),
                )
                logger = types.SimpleNamespace(
                    error=Mock(),
                    info=Mock(),
                    warning=Mock(),
                    debug=Mock(),
                )
                plugin_logger = types.SimpleNamespace(say=Mock())
                context = types.SimpleNamespace(
                    predlojka_bot=bot,
                    ensure_bot=Mock(return_value=bot),
                    ai_service=types.SimpleNamespace(ask_ai=lambda prompt, name: "AI reply"),
                    logger=logger,
                    logger_factory=lambda *args, **kwargs: plugin_logger,
                    events=EventBus(logger),
                )

                with patch.object(ai_handlers, "log_event"):
                    AIPlugin.setup(context)
                    failures = await context.events.emit(
                        "ai.requested",
                        user_id=7,
                        chat_id=99,
                        message_id=23,
                        prompt="question",
                        display_name="Test User",
                    )

                self.assertEqual(failures, [])
                bot.send_message.assert_awaited_once_with(
                    99,
                    "Думаю... (*￣3￣)╭",
                    reply_to_message_id=23,
                )
                bot.edit_message_text.assert_awaited_once_with(
                    "AI reply",
                    chat_id=99,
                    message_id=55,
                )

            asyncio.run(run())

    def test_subscriber_failure_does_not_prevent_other_subscribers(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                event_name = "post.approved"
                bus.register_event(event_name, owner="predlojka")
                received = []

                async def failing(_event):
                    raise RuntimeError("subscriber failed")

                async def succeeding(event):
                    received.append(event.name)

                bus.subscribe(event_name, failing)
                bus.subscribe(event_name, succeeding)
                failures = await bus.emit(event_name)

                self.assertEqual(len(failures), 1)
                self.assertIsInstance(failures[0], RuntimeError)
                self.assertEqual(received, [event_name])

            asyncio.run(run())

    def test_plugins_can_register_dynamic_events_without_core_event_type(self):
        with isolated_project_imports():
            from core.events import EventBus

            async def run():
                bus = EventBus(logging.getLogger("test.events"))
                received = []

                async def listener(event):
                    received.append(event.payload["spell"])

                bus.subscribe("alchemy.potion_brewed", listener)
                bus.register_event(
                    "alchemy.potion_brewed",
                    owner="alchemy",
                    description="Игрок сварил зелье.",
                )
                await bus.emit("alchemy.potion_brewed", spell="healing")

                self.assertEqual(received, ["healing"])
                self.assertEqual(
                    bus.registered_events()[0].owner,
                    "alchemy",
                )

            asyncio.run(run())

    def test_event_name_must_be_namespaced_and_owner_cannot_be_replaced(self):
        with isolated_project_imports():
            from core.events import EventBus

            bus = EventBus(logging.getLogger("test.events"))
            with self.assertRaises(ValueError):
                bus.register_event("unscoped", owner="plugin")

            bus.register_event("alchemy.potion_brewed", owner="alchemy")
            with self.assertRaises(ValueError):
                bus.register_event("alchemy.potion_brewed", owner="another_plugin")

            with self.assertRaises(ValueError):
                asyncio.run(bus.emit("unknown.event"))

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
