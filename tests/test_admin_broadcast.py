from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from tests.support import isolated_project_imports


def _find_handler(router, name: str):
    for func, _filters, _kwargs in router.message_handlers:
        if func.__name__ == name:
            return func
    raise AssertionError(f"handler {name} is not registered")


def _message(text: str):
    return types.SimpleNamespace(
        text=text,
        from_user=types.SimpleNamespace(id=7),
        chat=types.SimpleNamespace(id=99),
        bot=types.SimpleNamespace(send_message=AsyncMock()),
        answer=AsyncMock(),
        reply=AsyncMock(),
    )


class AdminBroadcastTests(unittest.TestCase):
    def test_broadcast_requires_correct_math_answer(self):
        with isolated_project_imports():
            handlers = __import__(
                "plugins.admin_utils.handlers", fromlist=["register_handlers"]
            )
            from aiogram.fsm.context import FSMContext

            context = types.SimpleNamespace(admin_id=7, logger=Mock())
            router = handlers.register_handlers(context)
            command = _find_handler(router, "public_notify_command")
            answer_challenge = _find_handler(router, "handle_broadcast_challenge")
            send_broadcast = _find_handler(router, "handle_public_notify")
            state = FSMContext()
            message = _message("/broadcast")

            with patch.object(handlers, "log_command_usage"), \
                 patch.object(handlers, "get_all_users", new_callable=AsyncMock) as get_users, \
                 patch.object(handlers, "log_event"):
                asyncio.run(command(message, state))

                self.assertIs(
                    state.state, handlers.AdminStates.waiting_for_broadcast_challenge
                )
                expected_answer = state.data["broadcast_answer"]

                message.text = str(expected_answer + 1)
                asyncio.run(answer_challenge(message, state))

                get_users.assert_not_awaited()
                self.assertIs(
                    state.state, handlers.AdminStates.waiting_for_broadcast_challenge
                )

                message.text = str(expected_answer)
                asyncio.run(answer_challenge(message, state))

                self.assertIs(state.state, handlers.AdminStates.waiting_for_broadcast)
                message.text = "Important update"
                get_users.return_value = [{"user_id": 101}, {"user_id": 202}]
                asyncio.run(send_broadcast(message, state))

            self.assertEqual(
                [call.args for call in message.bot.send_message.await_args_list],
                [(101, "Important update"), (202, "Important update")],
            )
            self.assertIsNone(state.state)
            self.assertIsNone(context.broadcast_waiting_for)


if __name__ == "__main__":
    unittest.main()
