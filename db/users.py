"""Пользователи бота (лиды). Регистрация по tg_id."""
from typing import Optional

import asyncpg
from db.pool import get_pool


async def get_user_by_tg_id(tg_id: int) -> Optional[asyncpg.Record]:
    """Возвращает полную строку users по tg_id или None, если пользователя нет."""
    pool = get_pool()
    return await pool.fetchrow(
        "SELECT id, tg_id, username, first_name, segment, last_activity, joined_at FROM users WHERE tg_id = $1",
        tg_id,
    )


async def get_or_create_user(tg_id: int, username: Optional[str] = None, first_name: Optional[str] = None) -> asyncpg.Record:
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT id FROM users WHERE tg_id = $1",
        tg_id,
    )
    if row:
        await pool.execute(
            "UPDATE users SET username = $1, first_name = $2, last_activity = NOW() WHERE tg_id = $3",
            username,
            first_name,
            tg_id,
        )
        return await pool.fetchrow("SELECT id FROM users WHERE tg_id = $1", tg_id)
    await pool.execute(
        """INSERT INTO users (tg_id, username, first_name) VALUES ($1, $2, $3)
           ON CONFLICT (tg_id) DO UPDATE SET username = $2, first_name = $3, last_activity = NOW()""",
        tg_id,
        username,
        first_name,
    )
    return await pool.fetchrow("SELECT id FROM users WHERE tg_id = $1", tg_id)
