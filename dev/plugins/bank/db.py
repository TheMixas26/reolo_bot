from database.connection import execute, fetchrow, get_pool


async def get_balance(user_id: int) -> float:
    row = await fetchrow("SELECT balance FROM user_accounts WHERE user_id = $1", user_id)
    if row is None:
        return 0
    return row["balance"]


async def set_balance(user_id: int, balance: float) -> None:
    await execute("UPDATE user_accounts SET balance = $1 WHERE user_id = $2", balance, user_id)


async def add_balance(user_id: int, amount: float) -> float:
    row = await fetchrow(
        """
        UPDATE user_accounts
        SET balance = balance + $1
        WHERE user_id = $2
        RETURNING balance
        """,
        amount,
        user_id,
    )
    return row["balance"] if row else 0


async def transfer_balance(
    sender_id: int,
    recipient_id: int,
    amount: float,
    credited_amount: float,
) -> str:
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            accounts = await conn.fetch(
                """
                SELECT user_id, balance
                FROM user_accounts
                WHERE user_id = ANY($1::bigint[])
                ORDER BY user_id
                FOR UPDATE
                """,
                [sender_id, recipient_id],
            )
            balances = {row["user_id"]: row["balance"] for row in accounts}

            if sender_id not in balances or recipient_id not in balances:
                return "account_missing"
            if balances[sender_id] < amount:
                return "insufficient_funds"

            await conn.execute(
                "UPDATE user_accounts SET balance = balance - $1 WHERE user_id = $2",
                amount,
                sender_id,
            )
            await conn.execute(
                "UPDATE user_accounts SET balance = balance + $1 WHERE user_id = $2",
                credited_amount,
                recipient_id,
            )

    return "completed"
