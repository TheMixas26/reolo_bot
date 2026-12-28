from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import Mock, patch

from tests.support import isolated_project_imports


class VKAdapterTests(unittest.TestCase):
    def test_create_post_preserves_vk_origin_and_native_attachment(self):
        with isolated_project_imports():
            import requests
            from core.posting import Platform
            from plugins.vk.adapter import VKAdapter

            response = types.SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {
                    "response": [{"first_name": "Test", "last_name": "User"}]
                },
            )
            adapter = VKAdapter(token="token", group_id=123, api_version="5.199")
            event = {
                "object": {
                    "message": {
                        "id": 9,
                        "from_id": 7,
                        "peer_id": 2000000007,
                        "text": "Hello #question",
                        "attachments": [
                            {
                                "type": "photo",
                                "photo": {
                                    "owner_id": -123,
                                    "id": 45,
                                    "access_key": "secret-key",
                                },
                            }
                        ],
                    }
                }
            }

            with patch.object(requests, "post", return_value=response):
                post = asyncio.run(adapter.create_post_from_event(event))

            self.assertEqual(post.text, "Hello #question")
            self.assertFalse(post.is_question)
            self.assertEqual(post.origin.platform, Platform.VK)
            self.assertEqual(post.origin.chat_id, 2000000007)
            self.assertEqual(
                post.attachments[0].get_reference(Platform.VK),
                "photo-123_45_secret-key",
            )

    def test_publish_post_uses_vk_wall_target_and_vk_attachment(self):
        with isolated_project_imports():
            import requests
            from plugins.predlojka.classes import (
                MediaAttachment,
                MediaType,
                Platform,
                Post,
                PostAuthor,
                PostOrigin,
                PostTarget,
            )
            from plugins.vk.adapter import VKAdapter

            response = types.SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {"response": {"post_id": 88}},
            )
            adapter = VKAdapter(token="token", group_id=123, api_version="5.199")
            post = Post(
                author=PostAuthor(user_id=7, display_name="Test User"),
                origin=PostOrigin(
                    platform=Platform.VK,
                    chat_id=2000000007,
                    user_id=7,
                ),
                text="Hello",
                attachments=[
                    MediaAttachment(
                        media_type=MediaType.PHOTO,
                        references={Platform.VK: "photo-123_45"},
                    )
                ],
            )
            target = PostTarget(
                platform=Platform.VK,
                destination_id=-123,
                name="VK wall",
            )

            with patch.object(requests, "post", return_value=response) as api_call:
                result = adapter.publish_post(target, post, "Hello")

            self.assertEqual(result.message_ids, [88])
            self.assertEqual(api_call.call_args.args[0], "https://api.vk.com/method/wall.post")
            self.assertEqual(api_call.call_args.kwargs["data"]["owner_id"], -123)
            self.assertEqual(api_call.call_args.kwargs["data"]["attachments"], "photo-123_45")

    def test_unified_sender_sends_message_to_vk_peer(self):
        with isolated_project_imports():
            import requests
            from core.posting import Platform, PostPublisher, PostTarget
            from plugins.vk.adapter import VKAdapter, VKPostAdapter

            response = types.SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {"response": 99},
            )
            client = VKAdapter(token="token", group_id=123, api_version="5.199")
            sender = PostPublisher()
            sender.register_adapter(Platform.VK, VKPostAdapter(client))
            target = PostTarget(
                platform=Platform.VK,
                destination_id=2000000007,
                name="VK source chat",
            )

            with patch.object(requests, "post", return_value=response) as api_call:
                asyncio.run(sender.send_message(target, "Reply"))

            self.assertEqual(
                api_call.call_args.args[0],
                "https://api.vk.com/method/messages.send",
            )
            self.assertEqual(
                api_call.call_args.kwargs["data"]["peer_id"],
                2000000007,
            )

    def test_vk_plugin_registers_its_adapter_and_lifecycle_service(self):
        with isolated_project_imports():
            from core.posting import Platform, PostPublisher
            from plugins.vk.plugin import VKPlugin

            publisher = PostPublisher()
            register_service = Mock()
            context = types.SimpleNamespace(
                config=types.SimpleNamespace(
                    vk=types.SimpleNamespace(
                        enabled=True,
                        token="token",
                        group_id=123,
                        api_version="5.199",
                    )
                ),
                post_publisher=publisher,
                register_background_service=register_service,
                logger_factory=lambda *args, **kwargs: types.SimpleNamespace(
                    say=Mock()
                ),
            )

            VKPlugin.setup(context)

            self.assertIn(Platform.VK, publisher.adapters)
            self.assertEqual(
                publisher.default_target_for(Platform.VK).destination_id,
                -123,
            )
            register_service.assert_called_once()


if __name__ == "__main__":
    unittest.main()
