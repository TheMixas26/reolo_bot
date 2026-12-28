from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from tests.support import FakeBot, isolated_project_imports


def _make_context(bot: FakeBot):
    from core.posting import PostPublisher

    return types.SimpleNamespace(
        predlojka_bot=bot,
        tg_adapter=types.SimpleNamespace(),
        admin_id=100,
        config=types.SimpleNamespace(
            ids=types.SimpleNamespace(
                channel=200,
                admin=100,
                channel_red=201,
                chat_mishas_den=202,
                backup_chat=203,
            ),
            app=types.SimpleNamespace(hibernation=False),
        ),
        post_publisher=PostPublisher(),
        telegram_admin_target=types.SimpleNamespace(),
    )


class PredlojkaPluginTests(unittest.TestCase):
    def test_plugin_subscribes_to_shared_platform_message_event(self):
        with isolated_project_imports():
            from core.events import EventBus

            plugin_module = __import__(
                "plugins.predlojka.plugin",
                fromlist=["PredlojkaPlugin"],
            )
            events = EventBus()
            events.register_event(
                "platform.message_received",
                owner="core",
            )
            context = types.SimpleNamespace(
                events=events,
                ensure_bot=Mock(return_value=FakeBot()),
                logger_factory=lambda *args, **kwargs: types.SimpleNamespace(
                    say=Mock()
                ),
            )

            with patch.object(
                plugin_module.PredlojkaPlugin,
                "register_jobs",
            ), patch.object(
                plugin_module.PredlojkaPlugin,
                "register_handlers",
            ), patch.object(
                plugin_module,
                "handle_platform_message_received",
                new_callable=AsyncMock,
            ) as handler:
                plugin_module.PredlojkaPlugin.setup(context)
                asyncio.run(
                    events.emit(
                        "platform.message_received",
                        post=object(),
                    )
                )

            handler.assert_awaited_once()

    def test_register_handlers_uses_context_bot_and_runtime(self):
        with isolated_project_imports():
            handlers_module = __import__("plugins.predlojka.handlers", fromlist=["register_handlers"])
            bot = FakeBot()
            context = _make_context(bot)

            router = handlers_module.register_handlers(context)

            self.assertIs(handlers_module.plugin_context, context)
            self.assertIs(handlers_module.predlojka_bot, context.predlojka_bot)
            self.assertEqual(handlers_module.admin, context.admin_id)
            self.assertEqual(len(router.message_handlers), 6)
            self.assertEqual(len(router.callback_query_handlers), 10)

            same_router = handlers_module.register_handlers(context)
            self.assertIs(same_router, router)
            self.assertEqual(len(router.message_handlers), 6)
            self.assertEqual(len(router.callback_query_handlers), 10)

    def test_submission_tags_are_parsed_as_control_and_public_tags(self):
        with isolated_project_imports():
            service_module = __import__("plugins.predlojka.service", fromlist=["_parse_submission_text"])

            content = service_module._parse_submission_text("Текст #анон #вопрос #мем #Мем email#не-тег")

            self.assertEqual(content.clean_text, "Текст email#не-тег")
            self.assertEqual(content.public_tags, ["#мем"])
            self.assertTrue(content.is_anonymous)
            self.assertTrue(content.is_question)
            self.assertFalse(content.wants_ai)
            self.assertEqual(content.route, "post")

    def test_anonymous_and_question_tags_are_recognized(self):
        with isolated_project_imports():
            service_module = __import__("plugins.predlojka.service", fromlist=["_parse_submission_text"])

            content = service_module._parse_submission_text("Привет #аноним #вопрос #important")

            self.assertEqual(content.clean_text, "Привет")
            self.assertEqual(content.public_tags, ["#important"])
            self.assertTrue(content.is_anonymous)
            self.assertTrue(content.is_question)
            self.assertEqual(content.route, "post")

    def test_route_tags_are_control_tags_not_public_tags(self):
        with isolated_project_imports():
            service_module = __import__("plugins.predlojka.service", fromlist=["_parse_submission_text"])

            content = service_module._parse_submission_text("#dm #event #ai #ignore Привет #важно")

            self.assertEqual(content.clean_text, "Привет")
            self.assertEqual(content.public_tags, ["#важно"])
            self.assertEqual(content.route, "message")
            self.assertTrue(content.wants_ai)
            self.assertTrue(content.ignore_reaction)
            self.assertFalse(content.is_question)


if __name__ == "__main__":
    unittest.main()
