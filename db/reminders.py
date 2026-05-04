"""User reminders for museum events (DB CRUD + message text for outbound sends).

Напоминания о мероприятиях: запись при нажатии кнопки, выборка к отправке.
"""

from datetime import datetime
from typing import Any

import asyncpg

from config import MONTH_GENITIVE, TIMEZONE
from db.events import format_event_address
from db.pool import get_pool


async def upsert_reminder(
    user_id: int,
    event_id: int,
    remind_1d: bool = False,
    remind_3h: bool = False,
) -> None:
    """
    Создаёт или обновляет запись в user_event_reminders.
    Один ряд на пару (user_id, event_id); флаги remind_1d и remind_3h обновляются.
    """
    pool = get_pool()
    await pool.execute(
        """
        INSERT INTO user_event_reminders (user_id, event_id, remind_1d, remind_3h)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (user_id, event_id)
        DO UPDATE SET
          remind_1d = user_event_reminders.remind_1d OR EXCLUDED.remind_1d,
          remind_3h = user_event_reminders.remind_3h OR EXCLUDED.remind_3h
        """,
        user_id,
        event_id,
        remind_1d,
        remind_3h,
    )


async def get_reminder_event_titles_for_user(user_id: int) -> list[str]:
    """Список названий мероприятий, на которые пользователь подписан (напоминания)."""
    pool = get_pool()
    rows = await pool.fetch(
        """
        SELECT e.title
        FROM user_event_reminders r
        JOIN events e ON e.id = r.event_id
        WHERE r.user_id = $1 AND e.title IS NOT NULL
        ORDER BY e.start_date NULLS LAST
        """,
        user_id,
    )
    return [str(r["title"]).strip() for r in rows if r.get("title")]


def _event_start_dt(row: asyncpg.Record) -> datetime | None:
    """Дата и время начала мероприятия по полям start_date и time_info."""
    d = row.get("start_date")
    if not d:
        return None
    start_dt = datetime.combine(d, datetime.min.time(), tzinfo=TIMEZONE)
    t = (row.get("time_info") or "").strip()
    if t and ":" in t:
        try:
            parts = t.split(":")
            h = int(parts[0])
            m = int(parts[1][:2]) if len(parts) > 1 and parts[1][:2].isdigit() else 0
            start_dt = start_dt.replace(hour=h, minute=m)
        except (ValueError, TypeError):
            pass
    return start_dt


async def get_due_reminders(
    window_1d_hours: tuple[float, float] = (22.0, 26.0),
    window_3h_hours: tuple[float, float] = (2.0, 4.0),
) -> list[dict[str, Any]]:
    """
    Возвращает список напоминаний к отправке: записей с событием и пользователем,
    у которых начало мероприятия попадает в окно «за день» или «за 3 часа».
    Каждый элемент: id, user_id, tg_id, event_id, title, start_date, time_info, building_id,
    remind_1d, remind_3h, send_1d (bool), send_3h (bool).
    """
    pool = get_pool()
    rows = await pool.fetch(
        """
        SELECT r.id, r.user_id, r.event_id, r.remind_1d, r.remind_3h,
               u.tg_id,
               e.title, e.start_date, e.time_info, e.building_id
        FROM user_event_reminders r
        JOIN users u ON u.id = r.user_id
        JOIN events e ON e.id = r.event_id
        WHERE (r.remind_1d = TRUE OR r.remind_3h = TRUE)
          AND e.start_date IS NOT NULL
        """
    )
    now = datetime.now(TIMEZONE)
    result = []
    for r in rows:
        start_dt = _event_start_dt(r)
        if not start_dt:
            continue
        delta = start_dt - now
        delta_h = delta.total_seconds() / 3600.0
        send_1d = r["remind_1d"] and window_1d_hours[0] <= delta_h <= window_1d_hours[1]
        send_3h = r["remind_3h"] and window_3h_hours[0] <= delta_h <= window_3h_hours[1]
        if send_1d or send_3h:
            result.append(
                {
                    "id": r["id"],
                    "user_id": r["user_id"],
                    "tg_id": r["tg_id"],
                    "event_id": r["event_id"],
                    "title": r["title"],
                    "start_date": r["start_date"],
                    "time_info": r["time_info"],
                    "building_id": r["building_id"],
                    "remind_1d": r["remind_1d"],
                    "remind_3h": r["remind_3h"],
                    "send_1d": send_1d,
                    "send_3h": send_3h,
                }
            )
    return result


def format_reminder_message(
    title: str,
    start_date,
    time_info: str | None,
    building_id: int | None,
    kind: str,
) -> str:
    """Текст напоминания для отправки в Telegram (HTML)."""
    date_str = f"{start_date.day} {MONTH_GENITIVE[start_date.month]}" if start_date else ""
    time_str = (time_info or "").strip() or "—"
    addr = format_event_address(building_id, title)
    if kind == "1d":
        prefix = "⏰ Напоминание: завтра"
    else:
        prefix = "⏰ Напоминание: через 3 часа"
    return f"{prefix}\n\n<b>{date_str}, {time_str}</b> {title}\n({addr})"


async def mark_reminder_sent(
    reminder_id: int, sent_1d: bool = False, sent_3h: bool = False
) -> None:
    """Сбрасывает флаг(и) напоминания после отправки."""
    if not (sent_1d or sent_3h):
        return
    pool = get_pool()
    sets = []
    if sent_1d:
        sets.append("remind_1d = FALSE")
    if sent_3h:
        sets.append("remind_3h = FALSE")
    await pool.execute(
        f"UPDATE user_event_reminders SET {', '.join(sets)} WHERE id = $1",
        reminder_id,
    )
