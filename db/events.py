"""
PostgreSQL accessors for museum events displayed in Telegram (weekly afisha + per-building visits).

Отбор по AFISHA_RULES: `is_actual`, не schedule/announcement, скрытие за
EVENT_HIDE_HOURS_BEFORE_START до начала, дедупликация по (title, start_date, time_info).
"""

import re
from datetime import date, datetime, timedelta
from datetime import time as dt_time

import asyncpg

from config import BUILDING_ADDRESSES, EVENT_HIDE_HOURS_BEFORE_START, TIMEZONE
from db.pool import get_pool
from services.building_hints import detect_building_id, effective_building_id_for_display
from texts import event_dedupe_fingerprint

# Типы, исключаемые из вывода
EXCLUDED_EVENT_TYPES = ("schedule", "announcement")

# Заголовки-контейнеры афиши (не отдельные мероприятия) — см. AFISHA_RULES.md
_EXCLUDED_TITLE_FRAGMENTS = (
    "афиша выходных",
    "афиша на выходные",
    "афиша программ",
)


def _sql_title_not_container(first_param: int) -> str:
    """Условие SQL: title не похож на сводный блок афиши. first_param — номер первого $ для LIKE-параметров."""
    parts = []
    for j in range(len(_EXCLUDED_TITLE_FRAGMENTS)):
        parts.append(f"LOWER(title) NOT LIKE ${first_param + j}")
    return " AND ".join(parts)


def _title_container_params() -> tuple:
    return tuple(f"%{frag}%" for frag in _EXCLUDED_TITLE_FRAGMENTS)


def _title_junk_score(title: str) -> int:
    """Меньше — чище заголовок (меньше мусора в начале)."""
    t = (title or "").strip()
    months_pat = "|".join(
        [
            "января",
            "февраля",
            "марта",
            "апреля",
            "мая",
            "июня",
            "июля",
            "августа",
            "сентября",
            "октября",
            "ноября",
            "декабря",
        ]
    )
    if re.match(rf"^\d{{1,2}}\s+({months_pat})\s+в\s*\d{{1,2}}[.:]\d{{2}}", t, re.I):
        return 3
    if re.match(r"^\d{1,2}\s+\S+", t):
        return 2
    return 0


def _preferred_building_from_title(title: str) -> int | None:
    """Подсказка здания из текста названия (при выборе между дублями). Согласовано с services.building_hints."""
    return detect_building_id(title or "")


def _pick_better_duplicate_row(a: dict, b: dict) -> dict:
    """Какую запись оставить при одинаковом fingerprint."""
    sa, sb = _title_junk_score(a.get("title") or ""), _title_junk_score(b.get("title") or "")
    if sa != sb:
        return a if sa < sb else b
    combined = (a.get("title") or "") + " " + (b.get("title") or "")
    pref = _preferred_building_from_title(combined)
    if pref is not None:
        ba, bb = a.get("building_id"), b.get("building_id")
        if ba == pref and bb != pref:
            return a
        if bb == pref and ba != pref:
            return b
    la, lb = len(a.get("title") or ""), len(b.get("title") or "")
    if la != lb:
        return a if la < lb else b
    return a if (a.get("id") or 0) <= (b.get("id") or 0) else b


def _pick_better_record(ra, rb):
    """asyncpg.Record: возвращает предпочтительную строку."""
    da, db = dict(ra), dict(rb)
    chosen = _pick_better_duplicate_row(da, db)
    return ra if chosen.get("id") == da.get("id") else rb


def _cutoff_now() -> datetime:
    return datetime.now(TIMEZONE) - timedelta(hours=EVENT_HIDE_HOURS_BEFORE_START)


def _today_museum() -> date:
    """Сегодняшняя дата в часовом поясе музея (для границ недели и фильтров)."""
    return datetime.now(TIMEZONE).date()


def _week_bounds_for_afisha(today: date) -> tuple[date, date]:
    """Границы недели для «Афиша на неделю»: пн–вс. В воскресенье и в пт с 17:00 (кроме последней пт месяца) — следующая неделя."""
    now = datetime.now(TIMEZONE)
    weekday = today.weekday()  # 0=пн, 6=вс
    # Воскресенье (6) -> следующая неделя
    if weekday == 6:
        start = today + timedelta(days=1)
        return start, start + timedelta(days=6)
    # Пятница 17:00+ (кроме последней пятницы месяца) -> следующая неделя
    if weekday == 4 and now.hour >= 17:
        # Последняя пятница месяца?
        next_fri = today
        while (next_fri + timedelta(days=7)).month == today.month:
            next_fri += timedelta(days=7)
        if today == next_fri:
            pass  # санитарный день — показываем текущую неделю
        else:
            start = today + timedelta(days=3)  # понедельник следующей недели
            return start, start + timedelta(days=6)
    # Текущая неделя: понедельник — воскресенье
    start = today - timedelta(days=weekday)
    return start, start + timedelta(days=6)


def _dedupe_events(rows: list) -> list:
    """
    Дедуп по нормализованному (title, time) + дата; при коллизии — более «чистая» запись.
    Разные link в БД дают разный upsert, поэтому в выдаче схлопываем.
    """
    order: list = []
    best: dict = {}
    for r in rows:
        fp_title, fp_time = event_dedupe_fingerprint(r.get("title"), r.get("time_info"))
        key = (fp_title, fp_time, r.get("start_date"))
        if key not in best:
            order.append(key)
            best[key] = r
            continue
        best[key] = _pick_better_record(best[key], r)
    return [best[k] for k in order]


async def get_events_for_week(limit: int = 80) -> list[asyncpg.Record]:
    """Афиша на неделю: start_date в границах недели по правилам AFISHA_RULES."""
    today = _today_museum()
    start, end = _week_bounds_for_afisha(today)
    cutoff = _cutoff_now()
    pool = get_pool()
    # Колонки: id, title, start_date, time_info, building_id, age_rating, ticket_url; event_type для фильтра
    t1, t2, t3 = _title_container_params()
    query = f"""
        SELECT id, title, start_date, end_date, time_info, building_id, age_rating, ticket_url
        FROM events
        WHERE is_actual = TRUE
          AND start_date IS NOT NULL
          AND start_date >= $1 AND start_date <= $2
          AND (event_type IS NULL OR event_type NOT IN ('schedule', 'announcement'))
          AND {_sql_title_not_container(4)}
        ORDER BY start_date NULLS LAST, time_info NULLS LAST
        LIMIT $3
    """
    rows = await pool.fetch(query, start, end, limit, t1, t2, t3)
    # Фильтр по времени: до начала > 1 ч (упрощённо: по start_date + time_info в тот же день до 19:00 для end_date)
    out = []
    for r in rows:
        start_dt = datetime.combine(r["start_date"], dt_time(0, 0), tzinfo=TIMEZONE)
        if r["time_info"]:
            try:
                t = (r["time_info"] or "").strip()
                if ":" in t:
                    parts = t.split(":")
                    h = int(parts[0])
                    m = int(parts[1][:2]) if len(parts) > 1 and parts[1][:2].isdigit() else 0
                    start_dt = start_dt.replace(hour=h, minute=m)
            except (ValueError, TypeError):
                pass
        if start_dt < cutoff:
            continue
        if r["end_date"] and r["end_date"] == today and start_dt.hour >= 19:
            continue
        out.append(r)
    return _dedupe_events(out)


async def get_events_by_building(building_id: int, limit: int = 20) -> list[asyncpg.Record]:
    """Мероприятия по зданию для «Спланировать визит»: та же календарная неделя, что и «Афиша на неделю»."""
    today = _today_museum()
    week_start, week_end = _week_bounds_for_afisha(today)
    cutoff = _cutoff_now()
    pool = get_pool()
    tc1, tc2, tc3 = _title_container_params()
    query = f"""
        SELECT id, title, start_date, end_date, time_info, building_id, age_rating, ticket_url
        FROM events
        WHERE is_actual = TRUE
          AND start_date IS NOT NULL
          AND start_date >= $1 AND start_date <= $2
          AND building_id = $3
          AND (event_type IS NULL OR event_type NOT IN ('schedule', 'announcement'))
          AND {_sql_title_not_container(5)}
        ORDER BY start_date NULLS LAST, time_info NULLS LAST
        LIMIT $4
    """
    rows = await pool.fetch(query, week_start, week_end, building_id, limit, tc1, tc2, tc3)
    out = []
    for r in rows:
        start_dt = datetime.combine(r["start_date"], dt_time(0, 0), tzinfo=TIMEZONE)
        if r["time_info"]:
            try:
                t = (r["time_info"] or "").strip()
                if ":" in t:
                    parts = t.split(":")
                    h = int(parts[0])
                    m = int(parts[1][:2]) if len(parts) > 1 and parts[1][:2].isdigit() else 0
                    start_dt = start_dt.replace(hour=h, minute=m)
            except (ValueError, TypeError):
                pass
        if start_dt < cutoff:
            continue
        if r["end_date"] and r["end_date"] == today and start_dt.hour >= 19:
            continue
        out.append(r)
    return _dedupe_events(out)


async def get_event_by_id(event_id: int) -> asyncpg.Record | None:
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT id, title, start_date, end_date, time_info, building_id, age_rating, ticket_url FROM events WHERE id = $1",
        event_id,
    )
    return row


def format_event_address(building_id: int | None, title: str | None = None) -> str:
    """Адрес площадки; при title исправляет ошибочное building_id=1 по названию (старые записи БД)."""
    bid = effective_building_id_for_display(building_id, title)
    if bid is not None and bid in BUILDING_ADDRESSES:
        return BUILDING_ADDRESSES[bid]
    return "—"


def event_start_datetime(ev: dict) -> datetime | None:
    """Дата и время начала мероприятия (timezone-aware) по start_date и time_info."""
    d = ev.get("start_date")
    if not d:
        return None
    start_dt = datetime.combine(d, dt_time(0, 0), tzinfo=TIMEZONE)
    t = (ev.get("time_info") or "").strip()
    if t and ":" in t:
        try:
            parts = t.split(":")
            h = int(parts[0])
            m = int(parts[1][:2]) if len(parts) > 1 and parts[1][:2].isdigit() else 0
            start_dt = start_dt.replace(hour=h, minute=m)
        except (ValueError, TypeError):
            pass
    return start_dt
