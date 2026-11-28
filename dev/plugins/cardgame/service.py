from __future__ import annotations
from aiogram import types
from .catalog import get_rarity_label, get_pack_name, RARITY_WEIGHTS
from core.core_plugin.stats import log_event
from dataclasses import dataclass, field
from html import escape
import random
from settings import CURRENCY_NAME_GENITIVE, CURRENCY_SHORT_NAME
from plugins.bank.db import get_balance, set_balance
from database.sqlite_db import create_user_if_missing
from varibles.dialogue_loader import TEXT

TEAM_SIZE = 5
PACK_SIZE = 3

from .db import (
    get_pack_names, get_cards_by_category,
    get_inventory, get_pack_by_id,
    add_to_inventory,
)

MessageKey = tuple[int, int]
_pack_flows: dict[MessageKey, PackFlow] = {}
_lobbies: dict[MessageKey, ChallengeLobby] = {}
_user_lobbies: dict[int, MessageKey] = {}

from plugins.cardgame.battle import DuelSession, TeamBattleSession

GameSession = DuelSession | TeamBattleSession
_active_sessions: dict[int, GameSession] = {}


# TODO: возможно, стоит разбить на большее количество файлов.


def start_duel(
    player1_id: int,
    player1_name: str,
    player1_card: dict,
    player2_id: int,
    player2_name: str,
    player2_card: dict,
) -> DuelSession:
    session = DuelSession(player1_id, player1_name, player1_card, player2_id, player2_name, player2_card)
    for user_id in session.get_participant_ids():
        _active_sessions[user_id] = session
    return session


def start_team_battle(
    player1_id: int,
    player1_name: str,
    team1_cards: list[dict],
    player2_id: int,
    player2_name: str,
    team2_cards: list[dict],
) -> TeamBattleSession:
    session = TeamBattleSession(player1_id, player1_name, team1_cards, player2_id, player2_name, team2_cards)
    for user_id in session.get_participant_ids():
        _active_sessions[user_id] = session
    return session


def get_session(user_id: int) -> GameSession | None:
    return _active_sessions.get(user_id)


def end_session(user_id: int) -> None:
    session = _active_sessions.get(user_id)
    if session is None:
        return
    for participant_id in session.get_participant_ids():
        _active_sessions.pop(participant_id, None)




def _selection_limit(lobby) -> int:
        return 1 if lobby.mode == "duel" else TEAM_SIZE


async def _find_card_in_inventory(user_id: int, card_id: int) -> dict | None:
    inventory = await get_inventory(user_id)
    return next((card for card in inventory if int(card["id"]) == card_id), None)


def _log_battle_started(session, chat_id: int) -> None:
    log_event(
        "battle_started",
        bot="rpg",
        chat_id=chat_id,
        metadata={
            "mode": session.mode,
            "participants": [
                {"user_id": side.user_id, "name": side.name}
                for side in session.sides.values()
            ],
        },
    )


def _log_battle_finished(session, *, chat_id: int, trigger_user_id: int) -> None:
    winner_id = session.winner_user_id
    winner_name = session.sides[winner_id].name if winner_id in session.sides else None
    log_event(
        "battle_finished",
        bot="rpg",
        user_id=trigger_user_id,
        chat_id=chat_id,
        metadata={"mode": session.mode, "winner_user_id": winner_id, "winner_name": winner_name},
    )


def build_pack_keyboard(packs: list[dict]) -> types.InlineKeyboardMarkup:
    keyboard: list[list[types.InlineKeyboardButton]] = []
    for pack in packs:
        keyboard.append([types.InlineKeyboardButton(text=f"{pack['name']} — {pack['price']} IB", callback_data=f"cg_pack:{pack['id']}")])
    keyboard.append([types.InlineKeyboardButton(text=TEXT("cg_btn_close"), callback_data="cg_pack_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_invite_keyboard() -> types.InlineKeyboardMarkup:
    keyboard = [
        [
            types.InlineKeyboardButton(text=TEXT("cg_btn_accept"), callback_data="cg_invite_accept"),
            types.InlineKeyboardButton(text=TEXT("cg_btn_decline"), callback_data="cg_invite_decline"),
        ],
        [types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_challenge"), callback_data="cg_invite_cancel")],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_duel_selection_keyboard(cards: list[dict]) -> types.InlineKeyboardMarkup:
    keyboard: list[list[types.InlineKeyboardButton]] = []
    for card in cards:
        keyboard.append([
            types.InlineKeyboardButton(
                name=f"{card['name']} ({get_rarity_label(card['rarity'])})",
                callback_data=f"cg_pick:{card['id']}",
            )
        ])
    keyboard.append([types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_challenge"), callback_data="cg_invite_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_team_selection_keyboard(cards: list[dict], selected_counts: dict[int, int], *, can_ready: bool) -> types.InlineKeyboardMarkup:
    keyboard: list[list[types.InlineKeyboardButton]] = []
    for card in cards:
        owned_amount = int(card.get("amount", 1))
        selected_amount = selected_counts.get(int(card["id"]), 0)
        remaining_amount = owned_amount - selected_amount
        if remaining_amount <= 0:
            continue
        keyboard.append([
            types.InlineKeyboardButton(
                name=f"{card['name']} ({get_rarity_label(card['rarity'])}) x{remaining_amount}",
                callback_data=f"cg_pick:{card['id']}",
            )
        ])
    ready_callback = "cg_pick_ready" if can_ready else "cg_pick_wait"
    keyboard.append([
        types.InlineKeyboardButton(text=TEXT("cg_btn_reset_selection"), callback_data="cg_pick_reset"),
        types.InlineKeyboardButton(text=TEXT("cg_btn_ready"), callback_data=ready_callback),
    ])
    keyboard.append([types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_challenge"), callback_data="cg_invite_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_duel_action_keyboard() -> types.InlineKeyboardMarkup:
    keyboard = [
        [
            types.InlineKeyboardButton(text=TEXT("cg_btn_attack"), callback_data="cg_duel_action:attack"),
            types.InlineKeyboardButton(text=TEXT("cg_btn_defend"), callback_data="cg_duel_action:defend"),
        ],
        [types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_battle"), callback_data="cg_battle_cancel")],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_team_actor_keyboard(cards) -> types.InlineKeyboardMarkup:
    keyboard: list[list[types.InlineKeyboardButton]] = []
    for card in cards:
        keyboard.append([types.InlineKeyboardButton(text=card.name, callback_data=f"cg_team_actor:{card.instance_id}")])
    keyboard.append([types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_battle"), callback_data="cg_battle_cancel")])
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_team_action_keyboard() -> types.InlineKeyboardMarkup:
    keyboard = [
        [
            types.InlineKeyboardButton(text=TEXT("cg_btn_attack"), callback_data="cg_team_action:attack"),
            types.InlineKeyboardButton(text=TEXT("cg_btn_defend"), callback_data="cg_team_action:defend"),
        ],
        [
            types.InlineKeyboardButton(text=TEXT("cg_btn_choose_another"), callback_data="cg_team_action:back"),
            types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_battle"), callback_data="cg_battle_cancel"),
        ],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_team_target_keyboard(cards) -> types.InlineKeyboardMarkup:
    keyboard: list[list[types.InlineKeyboardButton]] = []
    for card in cards:
        keyboard.append([types.InlineKeyboardButton(text=card.name, callback_data=f"cg_team_target:{card.instance_id}")])
    keyboard.append([
        types.InlineKeyboardButton(text=TEXT("cg_btn_back"), callback_data="cg_team_action:back"),
        types.InlineKeyboardButton(text=TEXT("cg_btn_cancel_battle"), callback_data="cg_battle_cancel"),
    ])
    return types.InlineKeyboardMarkup(inline_keyboard=keyboard)

@dataclass
class PackFlow:
    owner_id: int
    chat_id: int
    message_id: int
    packs: list[dict]


@dataclass
class ChallengeLobby:
    mode: str
    chat_id: int
    message_id: int
    initiator_id: int
    initiator_name: str
    opponent_id: int
    opponent_name: str
    stage: str = "invite"
    initiator_selection: list[dict] = field(default_factory=list)
    opponent_selection: list[dict] = field(default_factory=list)

    def participant_ids(self) -> tuple[int, int]:
        return (self.initiator_id, self.opponent_id)

    def current_selector_id(self) -> int | None:
        if self.stage == "initiator_pick":
            return self.initiator_id
        if self.stage == "opponent_pick":
            return self.opponent_id
        return None

    def current_selector_name(self) -> str | None:
        if self.stage == "initiator_pick":
            return self.initiator_name
        if self.stage == "opponent_pick":
            return self.opponent_name
        return None

    def get_selection(self, user_id: int) -> list[dict]:
        if user_id == self.initiator_id:
            return self.initiator_selection
        return self.opponent_selection

    def reset_selection(self, user_id: int) -> None:
        if user_id == self.initiator_id:
            self.initiator_selection = []
        else:
            self.opponent_selection = []

def build_message_key(chat_id: int, message_id: int) -> MessageKey:
    return (chat_id, message_id)


def register_pack_flow(flow: PackFlow) -> None:
    _pack_flows[build_message_key(flow.chat_id, flow.message_id)] = flow


def get_pack_flow(chat_id: int, message_id: int) -> PackFlow | None:
    return _pack_flows.get(build_message_key(chat_id, message_id))


def clear_pack_flow(chat_id: int, message_id: int) -> None:
    _pack_flows.pop(build_message_key(chat_id, message_id), None)


def register_lobby(lobby: ChallengeLobby) -> None:
    key = build_message_key(lobby.chat_id, lobby.message_id)
    _lobbies[key] = lobby
    for user_id in lobby.participant_ids():
        _user_lobbies[user_id] = key


def get_lobby(chat_id: int, message_id: int) -> ChallengeLobby | None:
    return _lobbies.get(build_message_key(chat_id, message_id))


def get_lobby_by_user(user_id: int) -> ChallengeLobby | None:
    key = _user_lobbies.get(user_id)
    if key is None:
        return None
    return _lobbies.get(key)


def clear_lobby(chat_id: int, message_id: int) -> None:
    key = build_message_key(chat_id, message_id)
    lobby = _lobbies.pop(key, None)
    if lobby is None:
        return
    for user_id in lobby.participant_ids():
        _user_lobbies.pop(user_id, None)


def clear_lobby_by_user(user_id: int) -> None:
    key = _user_lobbies.get(user_id)
    if key is None:
        return
    clear_lobby(*key)


def format_card_name(card: dict) -> str:
    return escape(str(card.get("name", "Неизвестная карта")))


def format_user_name(name: str) -> str:
    return escape(name or "Игрок")


def format_card_stats(card: dict) -> str:
    return f"❤️{card.get('hp', 0)} ⚔️{card.get('atk', 0)} 🛡️{card.get('def', 0)}"


def format_card_line(card: dict, *, include_amount: bool = False) -> str:
    amount = f" x{card.get('amount', 1)}" if include_amount else ""
    rarity = get_rarity_label(card.get("rarity"))
    pack_name = get_pack_name(card)
    return f"{format_card_name(card)}{amount} ({rarity}) — {format_card_stats(card)} | пак: {escape(pack_name)}"


def format_inventory(cards: list[dict]) -> str:
    lines = ["🎒 <b>Ваш инвентарь:</b>"]
    lines.extend(f"• {format_card_line(card, include_amount=True)}" for card in cards)
    return "\n".join(lines)


def format_card_catalog(cards: list[dict]) -> str:
    lines = ["📖 <b>Все доступные карты:</b>"]
    lines.extend(f"{card['id']}. {format_card_line(card)}" for card in cards)
    return "\n".join(lines)


def format_pack_menu(packs: list[dict], balance: int) -> str:
    lines = [
        TEXT("pack_menu/title"),
        "",
        TEXT("pack_menu/balance", balance=balance, currency=CURRENCY_NAME_GENITIVE),
        TEXT("pack_menu/description"),
    ]
    for pack in packs:
        description = f" — {escape(pack['description'])}" if pack.get("description") else ""
        lines.append(
            TEXT(
                "pack_menu/item",
                name=escape(pack["name"]),
                price=pack["price"],
                currency=CURRENCY_SHORT_NAME,
                description=description,
            )
        )
    return "\n".join(lines)


def format_pack_animation_frame(pack_name: str, step: int, total_steps: int) -> str:
    filled = "■" * step
    empty = "□" * max(0, total_steps - step)
    phrases = {
        1: TEXT("pack_animation/phrases/1"),
        2: TEXT("pack_animation/phrases/2"),
        3: TEXT("pack_animation/phrases/3"),
        4: TEXT("pack_animation/phrases/4"),
    }
    phrase = phrases.get(step, TEXT("pack_animation/phrases/default"))
    return TEXT(
        "pack_animation/frame",
        pack_name=escape(pack_name),
        phrase=phrase,
        filled=filled,
        empty=empty,
    )


def format_pack_result(pack_name: str, cards: list[dict], balance: int | None = None) -> str:
    lines = [TEXT("pack_result/title", pack_name=escape(pack_name))]
    if balance is not None:
        lines.append(TEXT("pack_result/balance", balance=balance, currency=CURRENCY_NAME_GENITIVE))
    lines.append("")
    lines.extend(f"• {format_card_line(card)}" for card in cards)
    return "\n".join(lines)


def format_wallet(balance: int) -> str:
    return TEXT("wallet", balance=balance, currency=CURRENCY_NAME_GENITIVE)


def format_event_list(events: list[dict]) -> str:
    if not events:
        return TEXT("events/empty")

    lines = [TEXT("events/title"), ""]
    for event in events:
        description = f"\n{escape(event['description'])}" if event.get("description") else ""
        lines.append(
            TEXT(
                "events/item",
                id=event["id"],
                title=escape(event["title"]),
                reward=event["reward"],
                currency=CURRENCY_SHORT_NAME,
                description=description,
            )
        )
        lines.append("")
    return "\n".join(lines).strip()


def format_admin_event_list(events: list[dict]) -> str:
    if not events:
        return TEXT("admin/events_empty")

    lines = [TEXT("admin/events_title")]
    for event in events:
        lines.append(
            TEXT(
                "admin/events_item",
                id=event["id"],
                status=event["status"],
                title=event["title"],
                reward=event["reward"],
                currency=CURRENCY_SHORT_NAME,
            )
        )
    return "\n".join(lines)


def format_admin_pack_list(packs: list[dict]) -> str:
    if not packs:
        return TEXT("admin/packs_empty")

    lines = [TEXT("admin/packs_title")]
    for pack in packs:
        status = TEXT("admin/pack_status_active") if pack["is_active"] else TEXT("admin/pack_status_hidden")
        lines.append(
            TEXT(
                "admin/pack_item",
                id=pack["id"],
                name=pack["name"],
                price=pack["price"],
                currency=CURRENCY_SHORT_NAME,
                status=status,
            )
        )
    return "\n".join(lines)


def format_invite(lobby: "ChallengeLobby") -> str:
    mode_title = TEXT("invite/mode_duel") if lobby.mode == "duel" else TEXT("invite/mode_team")
    return TEXT(
        "invite/text",
        mode=mode_title,
        initiator=format_user_name(lobby.initiator_name),
        opponent=format_user_name(lobby.opponent_name),
    )


def format_selection_prompt(lobby: "ChallengeLobby", team_size: int) -> str:
    selector_id = lobby.current_selector_id()
    if selector_id is None:
        return TEXT("selection/waiting")

    selected_cards = lobby.get_selection(selector_id)
    selected_names = (
        ", ".join(format_card_name(card) for card in selected_cards)
        if selected_cards
        else TEXT("selection/empty")
    )
    target_count = 1 if lobby.mode == "duel" else team_size
    return TEXT(
        "selection/text",
        selector=format_user_name(lobby.current_selector_name() or ""),
        target_count=target_count,
        selected_count=len(selected_cards),
        selected_names=selected_names,
    )


def format_lobby_ready(lobby: "ChallengeLobby") -> str:
    title = TEXT("lobby_ready/mode_duel") if lobby.mode == "duel" else TEXT("lobby_ready/mode_team")
    left = ", ".join(str(card.get("name", "?")) for card in lobby.initiator_selection)
    right = ", ".join(str(card.get("name", "?")) for card in lobby.opponent_selection)
    return TEXT(
        "lobby_ready/text",
        title=title,
        initiator=lobby.initiator_name,
        left=left,
        opponent=lobby.opponent_name,
        right=right,
    )

def _display_name(user) -> str:
    if user.first_name and user.last_name:
        return f"{user.first_name} {user.last_name}".strip()
    if user.first_name:
        return user.first_name
    if user.username:
        return f"@{user.username}"
    return f"id{user.id}"


def _reply_target(message):
    reply = getattr(message, "reply_to_message", None)
    if reply is None or reply.from_user is None:
        return None
    if reply.from_user.id == message.from_user.id:
        return None
    return reply.from_user



def _user_busy(user_id: int) -> bool:
    return get_session(user_id) is not None or get_lobby_by_user(user_id) is not None


async def _ensure_user(message) -> None:
    await create_user_if_missing(message.from_user.id, message.from_user.first_name, message.from_user.last_name)


def _none_if_dash(value: str) -> str | None:
    return None if value.strip() in {"-", ""} else value.strip()


def _parse_card_fields(parts: list[str]) -> dict:
    if len(parts) < 7:
        raise ValueError("Недостаточно параметров карты.")

    return {
        "name": parts[0].strip(),
        "rarity": parts[1].strip(),
        "hp": int(parts[2].strip()),
        "atk": int(parts[3].strip()),
        "def": int(parts[4].strip()),
        "type": _none_if_dash(parts[5]),
        "category": parts[6].strip(),
        "ability": _none_if_dash(parts[7]) if len(parts) > 7 else None,
        "image": _none_if_dash(parts[8]) if len(parts) > 8 else None,
        "desc": _none_if_dash(parts[9]) if len(parts) > 9 else None,
    }


def _parse_update_fields(parts: list[str]) -> dict:
    updates: dict = {}
    for part in parts:
        key, value = [item.strip() for item in part.split("=", 1)]
        if key in {"hp", "atk", "def"}:
            updates[key] = int(value)
        elif key == "is_active":
            updates[key] = value.lower() in {"1", "true", "yes", "on", "active", "активен"}
        else:
            updates[key] = _none_if_dash(value)
    return updates


async def roll_card(user_id: int, pack_name: str | None = None):
    packs = await list_packs()
    selected_pack = pack_name or next(iter(packs), None)
    if selected_pack is None:
        raise ValueError(TEXT("err/no_packs"))
    return await open_pack(user_id, selected_pack)


async def list_packs() -> list[str]:
    return await get_pack_names()


async def purchase_and_open_pack(
    user_id: int, pack_id: int, *, pack_size: int = PACK_SIZE
) -> tuple[dict, list[dict], int]:
    pack = await get_pack_by_id(pack_id)
    if pack is None or not pack.get("is_active"):
        raise ValueError(TEXT("err/pack_unavailable"))
    if not await get_cards_by_category(pack["name"]):
        raise ValueError(TEXT("err/pack_empty"))

    balance = int(await get_balance(user_id))
    price = int(pack["price"])
    if balance < price:
        raise ValueError(TEXT("err/not_enough_money", price=price, balance=balance))

    await set_balance(user_id, balance - price)
    cards = await open_pack(user_id, pack["name"], pack_size=pack_size)
    return pack, cards, balance - price


async def open_pack(user_id: int, pack_name: str, *, pack_size: int = PACK_SIZE) -> list[dict]:
    """Открывает конкретный пак и возвращает полученные карты."""
    pack_cards = await get_cards_by_category(pack_name)
    if not pack_cards:
        raise ValueError(TEXT("err/pack_not_found", pack_name=pack_name))

    rarities = list(RARITY_WEIGHTS.keys())
    weights = list(RARITY_WEIGHTS.values())
    cards: list[dict] = []

    for _ in range(pack_size):
        selected_rarity = random.choices(rarities, weights=weights, k=1)[0]
        selected_label = get_rarity_label(selected_rarity)
        rarity_pool = [card for card in pack_cards if get_rarity_label(card.get("rarity")) == selected_label]
        if not rarity_pool:
            rarity_pool = pack_cards

        card = random.choice(rarity_pool)
        await add_to_inventory(user_id, card["id"])
        cards.append(card)

    return cards


def count_total_inventory_cards(cards: list[dict]) -> int:
    return sum(int(card.get("amount", 1)) for card in cards)
