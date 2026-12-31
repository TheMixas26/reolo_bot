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


def _entity(kind, offset, length, **kwargs):
    return types.SimpleNamespace(type=kind, offset=offset, length=length, **kwargs)


class SubmissionFormattingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(isolated_project_imports())
        from plugins.predlojka import service

        self.service = service
        self.format = service.apply_html_entities

    def test_plain_text_is_escaped_once(self):
        self.assertEqual(self.format(None), "")
        self.assertEqual(self.format("""<&"'>"""), "&lt;&amp;&quot;&#x27;&gt;")
        self.assertEqual(
            self.service._build_formatted_text("it's <ok> #art", []),
            ("it&#x27;s &lt;ok&gt;", "HTML"),
        )

    def test_nested_and_adjacent_utf16_ranges(self):
        entities = [
            _entity("italic", 3, 2),
            _entity("code", 6, 2),
            _entity("bold", 3, 3),
            _entity("underline", 5, 1),
        ]
        self.assertEqual(
            self.format("🌍 🐍Я<&", entities),
            "🌍 <b><i>🐍</i><u>Я</u></b><code>&lt;&amp;</code>",
        )

    def test_custom_templates_wrap_nested_content_and_escape_attributes(self):
        entities = [
            _entity("text_link", 0, 2, url='https://example.org/?a=1&b="x"'),
            _entity("bold", 0, 2),
        ]
        subs = {"bold": "<strong>{text}</strong>", "text_link": '<a href="{url}"><i>{text}</i></a>'}
        self.assertEqual(
            self.format("A&B", entities, subs),
            '<a href="https://example.org/?a=1&amp;b=&quot;x&quot;"><i><strong>A&amp;</strong></i></a>B',
        )

    def test_bad_ranges_and_unknown_entities_do_not_hide_valid_neighbors(self):
        entities = [
            None,
            types.SimpleNamespace(type="bold", offset=0),
            _entity("bold", "0", 1),
            _entity("italic", 1, 1),
            _entity("bold", 0, 1),
            _entity("bold", -1, 3),
            _entity("code", 0, 99),
            _entity("italic", 2, 0),
            _entity("unknown", 2, 1),
            _entity("text_link", 2, 1, url="javascript:bad"),
            _entity("spoiler", 3, 2),
        ]
        self.assertEqual(self.format("🌍<&x", entities), "🌍&lt;<tg-spoiler>&amp;x</tg-spoiler>")

    def test_crossing_ranges_and_invalid_nesting_preserve_text(self):
        entities = [
            _entity("italic", 1, 3),
            _entity("strikethrough", 0, 3),
            _entity("code", 0, 1),
            _entity("pre", 3, 2, language="python"),
        ]
        self.assertEqual(
            self.format("abc<x", entities),
            '<s>abc</s><pre><code class="language-python">&lt;x</code></pre>',
        )

    def test_submission_boundaries_follow_visible_text_and_preserve_code_indentation(self):
        self.assertEqual(
            self.service._build_formatted_text("#anon foo #art", [_entity("bold", 0, 14)]),
            ("<b>foo</b>", "HTML"),
        )
        self.assertEqual(
            self.service._build_formatted_text("#anon #art", [_entity("bold", 0, 10)]),
            (None, None),
        )
        self.assertEqual(
            self.service._build_formatted_text("if x:\n    y < z", [_entity("pre", 0, 15)]),
            ("<pre>if x:\n    y &lt; z</pre>", "HTML"),
        )

    def test_invalid_links_are_plain_text_and_mentions_need_a_user_id(self):
        for url in (None, "https://", "https://[bad", "https://example.org/\0", "data:text/plain,hi"):
            with self.subTest(url=url):
                entity = _entity("text_link", 0, 1, url=url)
                self.assertEqual(self.format("<", [entity]), "&lt;")
        mention = _entity("text_mention", 0, 1)
        self.assertEqual(self.format("<", [mention]), "&lt;")
        mention.user = types.SimpleNamespace(id=2**52)
        self.assertEqual(self.format("<", [mention]), "&lt;")
        mention.user = types.SimpleNamespace(id=9)
        self.assertEqual(self.format("<", [mention]), '<a href="tg://user?id=9">&lt;</a>')

    def test_url_and_quote_boundaries(self):
        link = "https://example.org/?a=1&b=2"
        entities = [
            _entity("blockquote", 0, 2),
            _entity("expandable_blockquote", 1, 1),
            _entity("url", 2, len(link)),
        ]
        escaped = "https://example.org/?a=1&amp;b=2"
        self.assertEqual(
            self.format("ab" + link, entities),
            f'<blockquote>ab</blockquote><a href="{escaped}">{escaped}</a>',
        )

    def _album(self, captions, entities):
        items = [
            types.SimpleNamespace(
                content_type="photo", photo=[types.SimpleNamespace(file_id=f"photo-{index}")],
                caption=text, caption_entities=spans, media_group_id="album", message_id=index,
                from_user=types.SimpleNamespace(id=1, first_name="Test", last_name=None),
                chat=types.SimpleNamespace(id=1),
            )
            for index, (text, spans) in enumerate(zip(captions, entities, strict=True))
        ]
        content = self.service._parse_submission_text("\n".join(text for text in captions if text))
        post = self.service._build_platform_post_from_album(items, content)
        restored = self.service._deserialize_post(self.service._serialize_post(post))
        preview = self.service._compose_publish_text(content, "Test")
        text, mode = self.service._resolve_rendered_text(restored, preview, None)
        media = self.service._build_album_media(restored, text, mode)
        self.assertEqual(media[0].parse_mode, "HTML")
        self.assertTrue(all(item.caption is None for item in media[1:]))
        return restored, preview, media[0].caption

    def test_album_normalizes_tag_lines_once_across_captions(self):
        for captions in (["A\n#art", "B"], ["A", "#anon\nB"], ["A", "#anon", "#art", "B"]):
            with self.subTest(captions=captions):
                post, preview, published = self._album(captions, [None] * len(captions))
                self.assertEqual(post.text, "A\n\nB")
                self.assertEqual(post.formatted_text, post.text)
                self.assertEqual(published, preview)

    def test_album_checks_utf16_boundaries_within_each_caption(self):
        post, preview, published = self._album(
            ["🪻A\n#art", None, "🌍B"],
            [
                [_entity("bold", 2, 1), _entity("underline", 0, 12)],
                None,
                [_entity("italic", 2, 1), _entity("code", 1, 1), _entity("spoiler", -9, 2)],
            ],
        )
        self.assertEqual(post.text, "🪻A\n\n🌍B")
        self.assertEqual(post.formatted_text, "🪻<b>A</b>\n\n🌍<i>B</i>")
        self.assertEqual(published, preview.replace(post.text, post.formatted_text))

    def test_submission_keeps_link_fragments_and_removes_only_visible_tags(self):
        message = types.SimpleNamespace(
            text="Go & #anon #art",
            entities=[
                _entity("text_link", 0, 2, url="https://example.org/#part"),
                _entity("bold", 3, 1),
                _entity("italic", 6, 2),
            ],
            from_user=types.SimpleNamespace(id=1, first_name="Test", last_name=None),
            chat=types.SimpleNamespace(id=1),
            message_id=1,
        )
        content = self.service._parse_submission_text(message.text)
        post = self.service._build_platform_post_from_message(message, content)
        restored = self.service._deserialize_post(self.service._serialize_post(post))
        self.assertEqual(restored.text, "Go &")
        self.assertEqual(restored.public_tags, ["#art"])
        self.assertTrue(restored.is_anonymous)
        expected = '<a href="https://example.org/#part">Go</a> <b>&amp;</b>\n\n🏷️ #art\n\n🤫 Аноним'
        self.assertEqual(self.service._resolve_rendered_text(restored, restored.text, None), (expected, "HTML"))
        self.assertEqual(
            self.service._resolve_rendered_text(restored, "manual", "MarkdownV2"),
            ("manual", "MarkdownV2"),
        )


if __name__ == "__main__":
    unittest.main()
