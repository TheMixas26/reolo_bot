from __future__ import annotations

import asyncio
import html
import re
import secrets
import threading
from typing import Any

import requests

from core.posting import (
    MediaAttachment,
    MediaType,
    Platform,
    Post,
    PostAuthor,
    PostOrigin,
    PostTarget,
    PublishResult,
)


class VKAPIError(RuntimeError):
    pass


class VKAdapter:
    API_URL = "https://api.vk.com/method/"

    def __init__(
        self,
        *,
        token: str,
        group_id: int,
        api_version: str,
        timeout: float = 30,
    ) -> None:
        if not token:
            raise ValueError("VK access token must not be empty.")
        if group_id <= 0:
            raise ValueError("VK group ID must be positive.")
        if not api_version:
            raise ValueError("VK API version must not be empty.")
        self.token = token
        self.group_id = abs(group_id)
        self.api_version = api_version
        self.timeout = timeout
        self._stop_event = threading.Event()
        self._display_names: dict[int, str] = {}

    def _call(self, method: str, **params):
        response = requests.post(
            self.API_URL + method,
            data={
                **params,
                "access_token": self.token,
                "v": self.api_version,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        error = payload.get("error")
        if error:
            code = error.get("error_code", "unknown")
            message = error.get("error_msg", "VK API request failed")
            raise VKAPIError(f"VK API {method} failed ({code}): {message}")
        if "response" not in payload:
            raise VKAPIError(f"VK API {method} returned no response.")
        return payload["response"]

    def send_message(self, peer_id: int, text: str):
        return self._call(
            "messages.send",
            group_id=self.group_id,
            peer_id=peer_id,
            random_id=secrets.randbelow(2**31),
            message=text,
        )

    def publish_post(
        self,
        target: PostTarget,
        post: Post,
        text: str,
        *,
        disable_notification: bool = False,
        parse_mode: str | None = None,
    ):
        if target.platform != Platform.VK:
            raise ValueError("VK adapter received a non-VK target.")

        attachments: list[str] = []
        for attachment in post.attachments:
            if attachment.media_type == MediaType.VOICE:
                raise ValueError("VK wall posts do not support voice-message attachments.")
            reference = attachment.get_reference(Platform.VK)
            if not reference:
                raise ValueError(
                    f"Attachment {attachment.media_type.value!r} has no VK media reference."
                )
            if not reference.startswith(("photo", "video", "doc", "audio")):
                raise ValueError(f"Unsupported VK attachment reference: {reference!r}.")
            attachments.append(reference)

        params = {
            "owner_id": int(target.destination_id),
            "from_group": 1,
            "message": self._plain_text(text, parse_mode=parse_mode),
        }
        if disable_notification:
            params["mute_notifications"] = 1
        if attachments:
            params["attachments"] = ",".join(attachments)
        response = self._call("wall.post", **params)
        post_id = response.get("post_id")
        if post_id is None:
            raise VKAPIError("VK wall.post response did not contain a post ID.")
        return PublishResult(
            target_id=target.destination_id,
            message_ids=[post_id],
            raw_response=response,
        )

    @staticmethod
    def _plain_text(text: str, *, parse_mode: str | None = None) -> str:
        if parse_mode == "MarkdownV2":
            text = re.sub(r"\\(.)", r"\1", text)
            text = text.replace("*", "")
            text = re.sub(r"(?m)^>\s?", "", text)
        elif parse_mode == "HTML":
            text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
            text = re.sub(r"<[^>]+>", "", text)
            text = html.unescape(text)
        return text

    async def build_display_name(self, user_id: int) -> str:
        if user_id not in self._display_names:
            users = await asyncio.to_thread(
                self._call,
                "users.get",
                user_ids=user_id,
            )
            if not users:
                raise VKAPIError(f"VK returned no profile for user {user_id}.")
            user = users[0]
            self._display_names[user_id] = (
                f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
                or f"id{user_id}"
            )
        return self._display_names[user_id]

    async def create_post_from_event(self, event: dict) -> Post:
        message = event.get("object", {}).get("message", {})
        if not message:
            raise ValueError("VK message event does not contain a message.")

        user_id = int(message.get("from_id", 0))
        peer_id = int(message.get("peer_id", 0))
        if user_id <= 0 or peer_id <= 0:
            raise ValueError("VK message has an invalid sender or peer ID.")

        attachments = [
            media
            for item in message.get("attachments", [])
            if (media := self._create_attachment(item)) is not None
        ]
        author = PostAuthor(
            user_id=user_id,
            display_name=await self.build_display_name(user_id),
        )
        origin = PostOrigin(
            platform=Platform.VK,
            chat_id=peer_id,
            user_id=user_id,
            message_id=message.get("id"),
        )
        return Post(
            author=author,
            origin=origin,
            text=message.get("text") or "",
            attachments=attachments,
        )

    @staticmethod
    def _create_attachment(item: dict) -> MediaAttachment | None:
        attachment_type = item.get("type")
        data = item.get(attachment_type, {})
        media_type_by_vk_type = {
            "photo": MediaType.PHOTO,
            "video": MediaType.VIDEO,
            "doc": MediaType.DOCUMENT,
            "audio": MediaType.AUDIO,
            "audio_message": MediaType.VOICE,
        }
        media_type = media_type_by_vk_type.get(attachment_type)
        if media_type is None:
            return None

        owner_id = data.get("owner_id")
        attachment_id = data.get("id")
        if owner_id is None or attachment_id is None:
            raise ValueError(f"VK {attachment_type} attachment is missing its ID.")
        reference = f"{attachment_type.replace('_', '')}{owner_id}_{attachment_id}"
        access_key = data.get("access_key")
        if access_key:
            reference += f"_{access_key}"
        return MediaAttachment(
            media_type=media_type,
            references={Platform.VK: reference},
            file_name=data.get("title"),
        )

    def _get_long_poll_server(self) -> dict:
        return self._call("groups.getLongPollServer", group_id=self.group_id)

    def _poll_long_poll_server(self, server: dict) -> dict:
        response = requests.get(
            server["server"],
            params={
                "act": "a_check",
                "key": server["key"],
                "ts": server["ts"],
                "wait": 25,
                "version": 3,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    async def listen(self):
        server = await asyncio.to_thread(self._get_long_poll_server)
        while not self._stop_event.is_set():
            try:
                payload = await asyncio.to_thread(
                    self._poll_long_poll_server,
                    server,
                )
            except requests.RequestException:
                if self._stop_event.is_set():
                    return
                raise

            failure = payload.get("failed")
            if failure == 1:
                server["ts"] = payload["ts"]
                continue
            if failure in (2, 3):
                server = await asyncio.to_thread(self._get_long_poll_server)
                continue
            if failure is not None:
                raise VKAPIError(f"VK long poll failed ({failure}).")

            server["ts"] = payload["ts"]
            for update in payload.get("updates", []):
                yield update

    def close(self) -> None:
        self._stop_event.set()

    @property
    def is_stopping(self) -> bool:
        return self._stop_event.is_set()


class VKPostAdapter:
    def __init__(self, client: VKAdapter) -> None:
        self.client = client

    async def send_message(
        self,
        target: PostTarget,
        text: str,
        **kwargs: Any,
    ):
        if target.platform != Platform.VK:
            raise ValueError("VK adapter received a non-VK target.")
        if kwargs:
            raise ValueError(
                f"VK messages do not support these options: {', '.join(sorted(kwargs))}."
            )
        return await asyncio.to_thread(
            self.client.send_message,
            int(target.destination_id),
            text,
        )

    async def publish_post(
        self,
        target: PostTarget,
        post: Post,
        rendered_text: str,
        *,
        disable_notification: bool = False,
        parse_mode: str | None = None,
    ) -> PublishResult:
        return await asyncio.to_thread(
            self.client.publish_post,
            target,
            post,
            rendered_text,
            disable_notification=disable_notification,
            parse_mode=parse_mode,
        )
