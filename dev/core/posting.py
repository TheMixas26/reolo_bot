from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol


class Platform(StrEnum):
    TELEGRAM = "telegram"
    VK = "vk"


class MediaType(StrEnum):
    TEXT = "text"
    STICKER = "sticker"
    PHOTO = "photo"
    VIDEO = "video"
    DOCUMENT = "document"
    AUDIO = "audio"
    VOICE = "voice"


@dataclass(slots=True)
class PostAuthor:
    user_id: int | str
    display_name: str
    username: str | None = None


@dataclass(slots=True)
class PostOrigin:
    platform: Platform
    chat_id: int | str
    user_id: int | str
    message_id: int | str | None = None
    media_group_id: str | None = None


@dataclass(slots=True)
class PostTarget:
    platform: Platform
    destination_id: int | str
    name: str


def reply_target_for_origin(origin: PostOrigin) -> PostTarget:
    destination_id = (
        origin.user_id
        if origin.platform == Platform.TELEGRAM
        else origin.chat_id
    )
    return PostTarget(
        platform=origin.platform,
        destination_id=destination_id,
        name=f"{origin.platform.value} source chat",
    )


@dataclass(slots=True)
class MediaAttachment:
    media_type: MediaType
    references: dict[Platform, str] = field(default_factory=dict)
    file_name: str | None = None

    def get_reference(self, platform: Platform) -> str | None:
        return self.references.get(platform)

    def set_reference(self, platform: Platform, value: str) -> None:
        self.references[platform] = value


@dataclass(slots=True)
class Post:
    author: PostAuthor
    origin: PostOrigin
    text: str = ""
    formatted_text: str | None = None
    text_parse_mode: str | None = None
    public_tags: list[str] = field(default_factory=list)
    is_anonymous: bool = False
    is_question: bool = False
    wants_ai: bool = False
    append_author_signature: bool = True
    attachments: list[MediaAttachment] = field(default_factory=list)
    targets: list[PostTarget] = field(default_factory=list)
    publish_at: datetime | None = None

    @property
    def has_media(self) -> bool:
        return bool(self.attachments)

    @property
    def is_album(self) -> bool:
        return len(self.attachments) > 1

    @property
    def primary_media_type(self) -> MediaType:
        if not self.attachments:
            return MediaType.TEXT
        return self.attachments[0].media_type

    @property
    def content_type_label(self) -> str:
        if self.is_album:
            return "album"
        return self.primary_media_type.value


@dataclass(slots=True)
class PublishResult:
    target_id: int | str
    message_ids: list[int | str] = field(default_factory=list)
    raw_response: Any = None


@dataclass(slots=True)
class PublishOutcome:
    results: dict[Platform, PublishResult] = field(default_factory=dict)
    errors: dict[Platform, str] = field(default_factory=dict)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def is_successful(self) -> bool:
        return bool(self.results) and not self.errors


class PostAdapter(Protocol):
    async def send_message(
        self,
        target: PostTarget,
        text: str,
        **kwargs: Any,
    ) -> Any: ...

    async def publish_post(
        self,
        target: PostTarget,
        post: Post,
        rendered_text: str,
        *,
        disable_notification: bool = False,
        parse_mode: str | None = None,
    ) -> PublishResult: ...


class PostPublisher:
    """Dispatches posts and messages to adapters registered by platform plugins."""

    def __init__(self) -> None:
        self.adapters: dict[Platform, PostAdapter] = {}
        self.default_targets: dict[Platform, PostTarget] = {}

    def register_adapter(
        self,
        platform: Platform,
        adapter: PostAdapter,
        *,
        default_target: PostTarget | None = None,
    ) -> None:
        self.adapters[platform] = adapter
        if default_target is not None:
            if default_target.platform != platform:
                raise ValueError("A default target must match its adapter platform.")
            self.default_targets[platform] = default_target

    def default_target_for(self, platform: Platform) -> PostTarget | None:
        return self.default_targets.get(platform)

    async def publish_post(
        self,
        post: Post,
        *,
        rendered_text: str,
        targets: list[PostTarget] | None = None,
        disable_notification: bool = False,
        parse_mode: str | None = None,
    ) -> PublishOutcome:
        resolved_targets = targets
        if resolved_targets is None:
            resolved_targets = post.targets or []
        if not resolved_targets:
            default_target = self.default_target_for(post.origin.platform)
            resolved_targets = [default_target] if default_target is not None else []
            if not post.targets:
                post.targets.extend(resolved_targets)
        if not resolved_targets:
            raise ValueError(
                f"No publishing target configured for {post.origin.platform.value}."
            )

        results: dict[Platform, PublishResult] = {}
        errors: dict[Platform, str] = {}
        for target in resolved_targets:
            adapter = self.adapters.get(target.platform)
            if adapter is None:
                errors[target.platform] = (
                    f"No adapter configured for {target.platform.value}."
                )
                continue
            try:
                result = await adapter.publish_post(
                    target,
                    post,
                    rendered_text,
                    disable_notification=disable_notification,
                    parse_mode=parse_mode,
                )
                results[target.platform] = result
            except Exception as error:
                errors[target.platform] = f"{target.name} ({target.platform.value}): {error}"

        if not results and errors:
            raise RuntimeError("; ".join(errors.values()))
        return PublishOutcome(results=results, errors=errors)

    async def send_message(self, target: PostTarget, text: str, **kwargs: Any) -> Any:
        adapter = self.adapters.get(target.platform)
        if adapter is None:
            raise RuntimeError(f"No adapter configured for {target.platform.value}.")
        return await adapter.send_message(target, text, **kwargs)
