from __future__ import annotations

import ast
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _read_ast(relative_path: str) -> tuple[str, ast.Module]:
    path = PROJECT_ROOT / relative_path
    source = path.read_text(encoding="utf-8")
    return source, ast.parse(source, filename=str(path))


def _callback_filter_sources(tree: ast.Module) -> list[str]:
    filters: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "callback_query":
            continue
        filters.extend(ast.unparse(argument) for argument in node.args)
    return filters


class CallbackFilterRegressionTests(unittest.TestCase):
    def test_cardgame_callbacks_use_callback_data(self):
        _, tree = _read_ast("dev/plugins/cardgame/handlers.py")
        filters = _callback_filter_sources(tree)

        self.assertTrue(filters)
        text_filters = [item for item in filters if "F.text" in item]
        self.assertEqual(
            text_filters,
            [],
            "CallbackQuery не имеет .text: используйте F.data",
        )
        self.assertTrue(
            any("cg_pack_cancel" in item and "F.data" in item for item in filters),
            "кнопка cg_pack_cancel должна обрабатываться callback-хендлером",
        )

    def test_cardgame_does_not_use_aiogram2_next_step_handler(self):
        source, _ = _read_ast("dev/plugins/cardgame/handlers.py")
        self.assertNotIn("register_next_step_handler", source)

    def test_mafia_releases_chat_in_finally(self):
        source, tree = _read_ast("dev/plugins/mafia/handlers.py")

        self.assertNotIn("chat_id.chat.id", source)
        finalizers = [
            ast.unparse(ast.Module(body=node.finalbody, type_ignores=[]))
            for node in ast.walk(tree)
            if isinstance(node, ast.Try) and node.finalbody
        ]
        self.assertTrue(
            any(
                'games.release(game.chat_id, "mafia")' in block
                and "service.remove_game(game.chat_id)" in block
                for block in finalizers
            ),
            "run_game_loop должен освобождать чат в finally",
        )


if __name__ == "__main__":
    unittest.main()
