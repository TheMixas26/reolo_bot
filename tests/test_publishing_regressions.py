from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import AsyncMock, patch

from tests.support import FakeBot, isolated_project_imports


def _make_context(bot: FakeBot):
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
        post_publisher=types.SimpleNamespace(),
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
