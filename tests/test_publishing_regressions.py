from __future__ import annotations

import asyncio
import types
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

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


def _make_post(classes, attachments):
    return classes.Post(
        author=classes.PostAuthor(user_id=1, display_name="Tester"),
        origin=classes.PostOrigin(
            platform=classes.Platform.TELEGRAM,
            chat_id=1,
            user_id=1,
        ),
        text="caption",
        attachments=attachments,
    )


class PublishingRegressionTests(unittest.TestCase):
    def test_post_serialization_round_trips_targets_and_publish_time(self):
        with isolated_project_imports():
            service = __import__("plugins.predlojka.service", fromlist=["_serialize_post"])
            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            post = _make_post(classes, [])
            post.targets = [
                classes.PostTarget(
                    platform=classes.Platform.VK,
                    destination_id=-123,
                    name="VK channel",
                )
            ]
            post.publish_at = datetime(2026, 12, 27, 15, 30)

            restored = service._deserialize_post(service._serialize_post(post))

            self.assertEqual(restored.targets, post.targets)
            self.assertEqual(restored.publish_at, post.publish_at)

            legacy_data = service._serialize_post(post)
            legacy_data.pop("targets")
            legacy_data.pop("publish_at")
            legacy_post = service._deserialize_post(legacy_data)
            self.assertEqual(legacy_post.targets, [])
            self.assertIsNone(legacy_post.publish_at)

    def test_publisher_uses_post_targets_when_no_targets_are_configured(self):
        with isolated_project_imports():
            from core.posting import PostPublisher, PublishResult

            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            post = _make_post(classes, [])
            target = classes.PostTarget(
                platform=classes.Platform.VK,
                destination_id=-123,
                name="VK channel",
            )
            post.targets.append(target)
            async def publish_post(*args, **kwargs):
                return PublishResult(target_id=target.destination_id)

            adapter = types.SimpleNamespace(publish_post=publish_post)
            publisher = PostPublisher()
            publisher.register_adapter(classes.Platform.VK, adapter)

            outcome = asyncio.run(
                publisher.publish_post(post, rendered_text="hello")
            )

            self.assertEqual(outcome.results[classes.Platform.VK].target_id, -123)

    def test_publisher_selects_default_destination_from_source_platform(self):
        with isolated_project_imports():
            from core.posting import PostPublisher, PublishResult

            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            post = _make_post(classes, [])
            post.origin.platform = classes.Platform.VK
            target = classes.PostTarget(
                platform=classes.Platform.VK,
                destination_id=-456,
                name="VK wall",
            )
            async def publish_post(*args, **kwargs):
                return PublishResult(target_id=target.destination_id)

            adapter = types.SimpleNamespace(publish_post=publish_post)
            publisher = PostPublisher()
            publisher.register_adapter(
                classes.Platform.VK,
                adapter,
                default_target=target,
            )

            outcome = asyncio.run(
                publisher.publish_post(post, rendered_text="hello")
            )

            self.assertEqual(post.targets, [target])
            self.assertEqual(outcome.results[classes.Platform.VK].target_id, -456)

    def test_direct_message_answer_routes_to_origin_platform_and_peer(self):
        with isolated_project_imports():
            from core.posting import PostPublisher

            handlers = __import__(
                "plugins.predlojka.handlers",
                fromlist=["handle_direct_message_answer_input"],
            )
            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            handlers.register_handlers(_make_context(FakeBot()))
            send_message = AsyncMock()
            handlers.post_publisher = PostPublisher()
            handlers.post_publisher.register_adapter(
                classes.Platform.VK,
                types.SimpleNamespace(send_message=send_message),
            )
            handlers.pending_direct_message_answers[100] = {
                "control_message_id": 200,
                "payload": {
                    "source_user_id": 10**12 + 7,
                    "post_data": {
                        "origin": {
                            "platform": "vk",
                            "chat_id": 555,
                            "user_id": 7,
                        }
                    },
                },
            }
            message = types.SimpleNamespace(
                from_user=types.SimpleNamespace(id=100),
                chat=types.SimpleNamespace(id=100),
                message_id=201,
                text="Thanks for your message",
                reply=AsyncMock(),
            )

            with patch.object(
                handlers, "safe_delete_message", AsyncMock()
            ), patch.object(handlers, "_bot_call", AsyncMock()):
                asyncio.run(handlers.handle_direct_message_answer_input(message))

            target, reply_text = send_message.await_args.args
            self.assertEqual(target.platform, classes.Platform.VK)
            self.assertEqual(target.destination_id, 555)
            self.assertEqual(reply_text, "Ответ администрации:\n\nThanks for your message")

    def test_platform_event_is_normalized_by_predlojka_domain_handler(self):
        with isolated_project_imports():
            from core.events import Event
            from core.posting import Platform, Post, PostAuthor, PostOrigin

            handlers = __import__(
                "plugins.predlojka.handlers",
                fromlist=["handle_platform_message_received"],
            )
            handlers.register_handlers(_make_context(FakeBot()))
            post = Post(
                author=PostAuthor(user_id=7, display_name="VK User"),
                origin=PostOrigin(
                    platform=Platform.VK,
                    chat_id=2000000007,
                    user_id=7,
                ),
                text="Question #question #art",
            )

            with patch.object(
                handlers,
                "_submit_external_post_async",
                AsyncMock(),
            ) as submit:
                asyncio.run(
                    handlers.handle_platform_message_received(
                        Event("platform.message_received", {"post": post})
                    )
                )

            self.assertEqual(post.text, "Question")
            self.assertEqual(post.public_tags, ["#art"])
            self.assertTrue(post.is_question)
            submit.assert_awaited_once()

    def test_schedule_stores_publish_time_with_post_data_without_mutating_queue(self):
        with isolated_project_imports():
            handlers = __import__(
                "plugins.predlojka.handlers",
                fromlist=["handle_schedule_datetime_input"],
            )
            handlers.register_handlers(_make_context(FakeBot()))
            scheduled_at = datetime.now() + timedelta(days=2)
            schedule_text = scheduled_at.strftime("%d.%m.%Y %H:%M")
            expected_publish_at = datetime.strptime(schedule_text, "%d.%m.%Y %H:%M")
            stored_payload = {"post_data": {"text": "hello"}}
            handlers.pending_scheduled_publications[1] = {
                "storage_payload": stored_payload,
                "content_type": "text",
                "is_question": False,
                "is_anonymous": False,
                "source_user_id": 5,
                "queue_type": "single",
                "moderation_message_id": 10,
            }
            message = types.SimpleNamespace(
                from_user=types.SimpleNamespace(id=1),
                chat=types.SimpleNamespace(id=100),
                message_id=11,
                text=schedule_text,
            )

            with patch.object(
                handlers, "create_scheduled_post", AsyncMock(return_value=12)
            ) as save_post, patch.object(
                handlers, "_clear_preview_messages", AsyncMock()
            ), patch.object(
                handlers, "safe_delete_message", AsyncMock()
            ), patch.object(handlers, "_bot_call", AsyncMock()):
                asyncio.run(handlers.handle_schedule_datetime_input(message))

            saved_payload = save_post.await_args.kwargs["payload"]
            self.assertEqual(
                saved_payload["post_data"]["publish_at"],
                expected_publish_at.isoformat(),
            )
            self.assertNotIn("publish_at", stored_payload["post_data"])

    def test_single_photo_publishes_to_int_channel_id(self):
        with isolated_project_imports():
            handlers = __import__("plugins.predlojka.handlers", fromlist=["publish_post"])
            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            bot = FakeBot()
            handlers.register_handlers(_make_context(bot))

            post = _make_post(
                classes,
                [
                    classes.MediaAttachment(
                        media_type=classes.MediaType.PHOTO,
                        references={classes.Platform.TELEGRAM: "file-id"},
                    )
                ],
            )

            result = asyncio.run(
                handlers.publish_post(200, post, "caption", parse_mode="HTML")
            )

            self.assertEqual(result.target_id, 200)
            self.assertEqual(result.message_ids, [1])

    def test_album_publishes_to_int_channel_id(self):
        with isolated_project_imports():
            handlers = __import__("plugins.predlojka.handlers", fromlist=["publish_post"])
            classes = __import__("plugins.predlojka.classes", fromlist=["Post"])
            bot = FakeBot()
            handlers.register_handlers(_make_context(bot))

            post = _make_post(
                classes,
                [
                    classes.MediaAttachment(
                        media_type=classes.MediaType.PHOTO,
                        references={classes.Platform.TELEGRAM: "photo-id"},
                    ),
                    classes.MediaAttachment(
                        media_type=classes.MediaType.VIDEO,
                        references={classes.Platform.TELEGRAM: "video-id"},
                    ),
                ],
            )

            result = asyncio.run(
                handlers.publish_post(200, post, "caption", parse_mode="HTML")
            )

            self.assertEqual(result.target_id, 200)
            self.assertEqual(result.message_ids, [1, 2])

    def test_publish_warning_notifier_accepts_exception(self):
        with isolated_project_imports():
            handlers = __import__(
                "plugins.predlojka.handlers",
                fromlist=["_notify_publish_warnings"],
            )
            handlers.register_handlers(_make_context(FakeBot()))

            # Раньше здесь падало на exception.values().
            asyncio.run(handlers._notify_publish_warnings(ValueError("boom")))

    def test_publish_payload_reraises_after_warning(self):
        with isolated_project_imports():
            handlers = __import__(
                "plugins.predlojka.handlers",
                fromlist=["_publish_payload"],
            )
            handlers.register_handlers(_make_context(FakeBot()))
            payload = {
                "content_type": "photo",
                "publish_text": "caption",
                "post_data": {"stub": True},
            }

            with patch.object(
                handlers,
                "publish_post",
                AsyncMock(side_effect=RuntimeError("publish failed")),
            ), patch.object(
                handlers,
                "_deserialize_post",
                return_value=object(),
            ), patch.object(
                handlers,
                "_notify_publish_warnings",
                AsyncMock(),
            ) as notifier:
                with self.assertRaises(RuntimeError):
                    asyncio.run(handlers._publish_payload(payload))

            notifier.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
