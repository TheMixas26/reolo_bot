from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import AsyncMock, patch

from tests.support import isolated_project_imports


def _message(text: str):
    return types.SimpleNamespace(
        text=text,
        from_user=types.SimpleNamespace(id=7),
        chat=types.SimpleNamespace(id=99),
        reply=AsyncMock(),
    )


def _find_handler(router, name: str):
    for func, _filters, _kwargs in router.message_handlers:
        if func.__name__ == name:
            return func
    raise AssertionError(f"handler {name} is not registered")


class DiceCommandTests(unittest.TestCase):
    def _setup(self, dice_value: int, balance: float = 100):
        handlers = __import__("plugins.bank.handlers", fromlist=["register_handlers"])
        dice_result = types.SimpleNamespace(
            dice=types.SimpleNamespace(value=dice_value),
            reply=AsyncMock(),
        )
        bank_bot = types.SimpleNamespace(
            send_dice=AsyncMock(return_value=dice_result),
            send_message=AsyncMock(),
        )
        context = types.SimpleNamespace(admin_id=1, bank_bot=bank_bot)
        _, router = handlers.register_handlers(context)
        handler = _find_handler(router, "command_dice")
        return handlers, handler, dice_result, bank_bot

    def test_dice_without_bet_shows_help(self):
        with isolated_project_imports():
            handlers, handler, dice_result, _ = self._setup(dice_value=5)
            message = _message("/dice")

            with patch.object(handlers, "get_balance", AsyncMock()) as get_balance:
                asyncio.run(handler(message))

            get_balance.assert_not_awaited()
            message.reply.assert_awaited_once_with(handlers.TEXT("dice_info"))
            dice_result.reply.assert_not_awaited()

    def test_dice_rejects_non_numeric_bet(self):
        with isolated_project_imports():
            handlers, handler, dice_result, _ = self._setup(dice_value=5)
            message = _message("/dice abc")

            with patch.object(handlers, "get_balance", AsyncMock()) as get_balance:
                asyncio.run(handler(message))

            get_balance.assert_not_awaited()
            message.reply.assert_awaited_once_with(
                handlers.TEXT("err", "wrong_dice_usage")
            )
            dice_result.reply.assert_not_awaited()

    def test_dice_win_pays_bet_multiplier(self):
        with isolated_project_imports():
            handlers, handler, dice_result, bank_bot = self._setup(
                dice_value=5, balance=100
            )
            message = _message("/dice 10")
            history = types.SimpleNamespace(increase=AsyncMock(return_value=9))

            with patch.object(handlers, "get_balance", AsyncMock(return_value=100)), \
                 patch.object(handlers, "set_balance", AsyncMock()) as set_balance, \
                 patch.object(handlers, "history", history):
                asyncio.run(handler(message))

            bank_bot.send_dice.assert_awaited_once_with(99)
            set_balance.assert_awaited_once_with(7, 105)
            dice_result.reply.assert_awaited_once_with(
                handlers.TEXT("dice/win", prize=15, remains=9)
            )

    def test_dice_loss_charges_bet(self):
        with isolated_project_imports():
            handlers, handler, dice_result, _ = self._setup(
                dice_value=2, balance=100
            )
            message = _message("/dice 10")
            history = types.SimpleNamespace(increase=AsyncMock(return_value=8))

            with patch.object(handlers, "get_balance", AsyncMock(return_value=100)), \
                 patch.object(handlers, "set_balance", AsyncMock()) as set_balance, \
                 patch.object(handlers, "history", history):
                asyncio.run(handler(message))

            set_balance.assert_awaited_once_with(7, 90)
            dice_result.reply.assert_awaited_once_with(
                handlers.TEXT("dice/lose", remains=8)
            )

    def test_dice_rejects_bet_above_balance(self):
        with isolated_project_imports():
            handlers, handler, dice_result, bank_bot = self._setup(
                dice_value=5, balance=5
            )
            message = _message("/dice 10")

            with patch.object(handlers, "get_balance", AsyncMock(return_value=5)), \
                 patch.object(handlers, "set_balance", AsyncMock()) as set_balance:
                asyncio.run(handler(message))

            set_balance.assert_not_awaited()
            bank_bot.send_dice.assert_not_awaited()
            message.reply.assert_awaited_once_with(
                handlers.TEXT("err", "not_enought_money")
            )


if __name__ == "__main__":
    unittest.main()
