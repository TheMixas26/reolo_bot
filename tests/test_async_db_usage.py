from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests.support import DEV_ROOT, iter_python_files

# Служебные функции пула соединений и миграции: они вызываются внутри
# database/*.py и не обязаны быть awaited на каждом месте вызова.
EXCLUDED_NAMES = {
    "execute",
    "fetch",
    "fetchrow",
    "fetchval",
    "get_pool",
    "init_pool",
    "close_pool",
    "init_db",
    "init_cardgame_database",
    "init_permission_tables",
    "migrate",
    "migrate_table",
}

SCHEDULING_CALLS = {
    "create_task",
    "gather",
    "ensure_future",
    "run",
    "run_until_complete",
    "wait_for",
    "shield",
    "run_coroutine_threadsafe",
}


def _db_module_paths() -> list[Path]:
    paths = [DEV_ROOT / "core" / "permissions.py"]
    paths.extend(sorted((DEV_ROOT / "database").glob("*.py")))
    paths.extend(sorted((DEV_ROOT / "plugins").glob("*/db.py")))
    return [path for path in paths if path.exists()]


def _async_db_names() -> set[str]:
    names: set[str] = set()
    for path in _db_module_paths():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name not in EXCLUDED_NAMES:
                names.add(node.name)
    return names


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_scheduled(node: ast.AST) -> bool:
    """Разрешает вызовы вида create_task(coro()), gather(coro()) и т.п."""
    current = node
    for _ in range(4):
        current = getattr(current, "_parent", None)
        if current is None:
            return False
        if isinstance(current, ast.Call):
            name = _call_name(current)
            if name in SCHEDULING_CALLS:
                return True
    return False


class AsyncDatabaseUsageTests(unittest.TestCase):
    def test_db_coroutines_are_awaited(self):
        """Незавершённая async-миграция ловится до запуска ботов."""
        async_names = _async_db_names()
        self.assertTrue(async_names, "Не найдено ни одной async-функции БД")

        problems: list[str] = []
        for path in iter_python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    child._parent = parent

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = _call_name(node)
                if name not in async_names:
                    continue
                if isinstance(getattr(node, "_parent", None), ast.Await):
                    continue
                if _is_scheduled(node):
                    continue

                relative = path.relative_to(DEV_ROOT)
                problems.append(f"{relative}:{node.lineno} -> {name}()")

        self.assertEqual(
            problems,
            [],
            "Найдены вызовы async-функций БД без await:\n" + "\n".join(problems),
        )


if __name__ == "__main__":
    unittest.main()
