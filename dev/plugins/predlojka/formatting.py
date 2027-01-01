"""Telegram HTML for Predlojka submissions."""

import re
from collections.abc import Iterable, Mapping
from html import escape
from urllib.parse import urlsplit

from .classes import PostParser


_TEMPLATES = {
    "bold": "<b>{text}</b>",
    "italic": "<i>{text}</i>",
    "underline": "<u>{text}</u>",
    "strikethrough": "<s>{text}</s>",
    "spoiler": "<tg-spoiler>{text}</tg-spoiler>",
    "code": "<code>{text}</code>",
    "pre": "<pre>{text}</pre>",
    "blockquote": "<blockquote>{text}</blockquote>",
    "expandable_blockquote": "<blockquote expandable>{text}</blockquote>",
    "text_link": '<a href="{url}">{text}</a>',
    "text_mention": '<a href="{url}">{text}</a>',
    "url": '<a href="{url}">{text}</a>',
}
_STYLES = {"bold", "italic", "underline", "strikethrough", "spoiler"}
_LITERAL = {"pre", "code"}


def _entity_tags(entity, source, custom_subs):
    kind = entity.type
    template = _TEMPLATES.get(kind)
    url = ""
    if kind in ("text_link", "url"):
        url = source if kind == "url" else getattr(entity, "url", None)
        if not isinstance(url, str) or re.search(r"[\s\x00-\x1f\x7f]", url):
            return None
        try:
            link = urlsplit(url)
            if link.scheme not in ("http", "https", "tg") or not link.hostname or link.port == 0:
                return None
        except ValueError:
            return None
    elif kind == "text_mention":
        user_id = getattr(getattr(entity, "user", None), "id", None)
        if type(user_id) is not int or not 0 < user_id < 2**52:
            return None
        url = f"tg://user?id={user_id}"
    elif kind == "pre":
        language = getattr(entity, "language", None)
        if isinstance(language, str) and re.fullmatch(r"[\w.+#-]+", language):
            template = f'<pre><code class="language-{language}">{{text}}</code></pre>'

    if isinstance(custom_subs, Mapping):
        template = custom_subs.get(kind, template)
    if not isinstance(template, str) or template.count("{text}") != 1:
        return None
    opening, closing = template.split("{text}")
    if url:
        url = escape(url)
        return opening.replace("{url}", url), closing.replace("{url}", url)
    return opening, closing


def _can_nest(parent, child):
    if parent == child or parent in _LITERAL or child in _LITERAL:
        return False
    return parent in _STYLES or child in _STYLES


def _entity_spans(text, entities, custom_subs=None):
    if not entities or not isinstance(entities, Iterable):
        return

    # Telegram uses UTF-16 code units. Omit offsets inside surrogate pairs.
    offsets = {0: 0}
    units = 0
    for index, char in enumerate(text, 1):
        units += 2 if ord(char) > 0xFFFF else 1
        offsets[units] = index

    spans = []
    for entity in entities:
        kind = getattr(entity, "type", None)
        offset = getattr(entity, "offset", None)
        length = getattr(entity, "length", None)
        if not isinstance(kind, str) or type(offset) is not int or type(length) is not int:
            continue
        start, end = offsets.get(offset), offsets.get(offset + length)
        if start is None or end is None or start >= end:
            continue
        tags = _entity_tags(entity, text[start:end] if kind == "url" else None, custom_subs)
        if tags:
            spans.append((start, end, kind, tags))

    # Open outer ranges first. Keep the earlier range if two ranges cross.
    stack = []
    for start, end, kind, tags in sorted(spans, key=lambda span: (span[0], -span[1])):
        while stack and stack[-1][0] <= start:
            stack.pop()
        if stack and end > stack[-1][0]:
            continue
        if all(_can_nest(parent, kind) for _, parent in stack):
            stack.append((end, kind))
            yield start, end, kind, tags


def _submission_body(text, spans):
    # Find submission tags before generating hrefs or HTML escapes such as &#x27;.
    chars = list(text)
    for tag in PostParser.iter_submission_tags(text):
        chars[tag.start():tag.end()] = [""] * len(tag[0])

    # The parser only normalizes whitespace. Treat literal code as non-whitespace
    # for this pass and keep each surviving character at its original index.
    layout = chars.copy()
    for start, end, kind, _ in spans:
        if kind in _LITERAL:
            layout[start:end] = ["x" if c else "" for c in chars[start:end]]
    normalized = PostParser._normalize_submission_text("".join(layout))
    positions = [0]
    for index, char in enumerate(layout):
        if char == "\t":
            char = chars[index] = " "
        if char.isspace() and not normalized.startswith(char, positions[-1]):
            chars[index] = ""
        positions.append(positions[-1] + len(chars[index]))
    return "".join(chars), positions


def apply_html_entities(text, entities=None, custom_subs=None, *, submission=False):
    """Render Telegram entities. Invalid and unsupported spans keep their escaped text.

    custom_subs maps entity types to trusted HTML templates containing one {text}
    and optionally {url}. Entity offsets count UTF-16 units in the original text.
    Submission mode applies PostParser tag and whitespace rules before rendering.
    """
    text = text or ""
    spans = list(_entity_spans(text, entities, custom_subs)) if entities else []
    return _render_html(text, spans, submission=submission)


def format_album_captions(captions):
    """Validate UTF-16 ranges locally, then clean and render the joined submission."""
    chunks = []
    spans = []
    base = 0
    for caption, entities in captions:
        for start, end, kind, tags in _entity_spans(caption, entities):
            spans.append((base + start, base + end, kind, tags))
        chunks.append(caption)
        base += len(caption) + 1  # Python characters, including the joining newline
    return _render_html("\n".join(chunks), spans, submission=True)


def _render_html(text, spans, *, submission):
    if not spans:
        if submission:
            text = PostParser.parse_submission_text(text).clean_text
        return escape(text)

    positions = None
    if submission:
        text, positions = _submission_body(text, spans)

    markers = {}
    for start, end, _, (opening, closing) in spans:
        if positions is not None:
            start, end = positions[start], positions[end]
            if start == end:
                continue
        # Adjacent spans close before the next opens. Nested spans close inside out.
        markers.setdefault(start, []).append(opening)
        markers.setdefault(end, []).insert(0, closing)

    parts = []
    cursor = 0
    for position, tags in sorted(markers.items()):
        parts.append(escape(text[cursor:position]))
        parts.extend(tags)
        cursor = position
    parts.append(escape(text[cursor:]))
    return "".join(parts)
