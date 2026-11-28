from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEV_ROOT = PROJECT_ROOT / "dev"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(DEV_ROOT) not in sys.path:
    sys.path.insert(0, str(DEV_ROOT))

from plugins.admin_utils.service import get_commands_for_set


class DummyLogger:
    def warning(self, *args, **kwargs):
        return None


class DummyContext:
    logger = DummyLogger()


def test_get_commands_for_set_reads_all_commands_files():
    context = DummyContext()

    commands = get_commands_for_set(context, "predlojka")
    command_names = {command.command for command in commands}

    assert "start" in command_names
    assert "help" in command_names
    assert "today" in command_names
    assert "mafia" in command_names
    assert "achievements" in command_names

    admin_commands = get_commands_for_set(context, "predlojka", include_admin=True)
    admin_names = {command.command for command in admin_commands}

    assert "setcmd" in admin_names
    assert "broadcast" in admin_names
