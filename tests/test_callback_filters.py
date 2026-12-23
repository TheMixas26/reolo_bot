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
        game_loop = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "run_game_loop"
        )
        finalizer_calls = [
            node
            for try_node in ast.walk(game_loop)
            if isinstance(try_node, ast.Try) and try_node.finalbody
            for statement in try_node.finalbody
            for node in ast.walk(statement)
            if isinstance(node, ast.Call)
        ]
        self.assertTrue(
            any(
                ast.unparse(call.func) == "games.release"
                and len(call.args) == 2
                and ast.unparse(call.args[0]) == "game.chat_id"
                and isinstance(call.args[1], ast.Constant)
                and call.args[1].value == "mafia"
                for call in finalizer_calls
            )
            and any(
                ast.unparse(call.func) == "service.remove_game"
                and len(call.args) == 1
                and ast.unparse(call.args[0]) == "game.chat_id"
                for call in finalizer_calls
            ),
            "run_game_loop должен освобождать чат в finally",
        )


if __name__ == "__main__":
    unittest.main()
