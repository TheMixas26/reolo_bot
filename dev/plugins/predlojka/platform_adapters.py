from __future__ import annotations

import inspect

from aiogram import types

from core.posting import MediaType, Platform, Post, PostTarget, PublishResult
from . import service as predlojka_service


async def _maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


class TelegramPostAdapter:
    def __init__(self, bot) -> None:
        self.bot = bot

    async def send_message(self, target: PostTarget, text: str, **kwargs):
        return await _maybe_await(
            self.bot.send_message(target.destination_id, text, **kwargs)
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
        if target.platform != Platform.TELEGRAM:
            raise ValueError("Telegram adapter received a non-Telegram target.")

        destination_id = target.destination_id
        effective_text, effective_parse_mode = predlojka_service._resolve_rendered_text(
            post,
            rendered_text,
            parse_mode,
        )

        if post.is_album:
            media = predlojka_service._build_album_media(
                post,
                effective_text,
                effective_parse_mode,
            )
            if len(media) != len(post.attachments):
                raise ValueError(
                    "Every album attachment must have a Telegram-compatible media reference."
                )
            response = await _maybe_await(
                self.bot.send_media_group(destination_id, media)
            )
            return PublishResult(
                target_id=destination_id,
                message_ids=[item.message_id for item in response],
                raw_response=response,
            )

        if not post.attachments:
            response = await self.send_message(
                target,
                effective_text,
                disable_notification=disable_notification,
                parse_mode=effective_parse_mode,
            )
            return PublishResult(
                target_id=destination_id,
                message_ids=[response.message_id],
                raw_response=response,
            )

        attachment = post.attachments[0]
        file_id = attachment.get_reference(Platform.TELEGRAM)
        if not file_id:
            raise ValueError(
                f"Attachment {attachment.media_type.value!r} has no Telegram media reference."
            )

        if attachment.media_type == MediaType.STICKER:
            sticker = await _maybe_await(
                self.bot.send_sticker(
                    destination_id,
                    file_id,
                    disable_notification=disable_notification,
                )
            )
            message_ids = [sticker.message_id]
            responses = [sticker]
            if effective_text:
                text_message = await self.send_message(
                    target,
                    effective_text,
                    disable_notification=disable_notification,
                    parse_mode=effective_parse_mode,
                )
                message_ids.append(text_message.message_id)
                responses.append(text_message)
            return PublishResult(
                target_id=destination_id,
                message_ids=message_ids,
                raw_response=responses,
            )

        method_by_type = {
            MediaType.PHOTO: "send_photo",
            MediaType.VIDEO: "send_video",
            MediaType.DOCUMENT: "send_document",
            MediaType.AUDIO: "send_audio",
            MediaType.VOICE: "send_voice",
        }
        method_name = method_by_type.get(attachment.media_type)
        if method_name is None:
            raise ValueError(
                f"Unsupported Telegram post media type: {attachment.media_type.value}."
            )
        sender = getattr(self.bot, method_name)
        response = await _maybe_await(
            sender(
                destination_id,
                file_id,
                caption=effective_text or None,
                disable_notification=disable_notification,
                parse_mode=effective_parse_mode,
            )
        )
        return PublishResult(
            target_id=destination_id,
            message_ids=[response.message_id],
            raw_response=response,
        )
