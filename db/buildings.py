"""Здания и расписание (opening_hours). day_of_week: 0=вс, 1=пн, ..., 6=сб."""
from typing import List
import asyncpg
from db.pool import get_pool

DAY_NAMES = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"]


async def get_buildings() -> List[asyncpg.Record]:
    pool = get_pool()
    return await pool.fetch("SELECT id, name, address FROM buildings ORDER BY id")


async def get_opening_hours_for_building(building_id: int) -> List[asyncpg.Record]:
    """Порядок: пн=1, вт=2, ..., вс=0 (как в seed). Вернём в порядке пн–вс для таблицы."""
    pool = get_pool()
    rows = await pool.fetch(
        "SELECT day_of_week, open_time, close_time, is_closed FROM opening_hours WHERE building_id = $1 ORDER BY day_of_week",
        building_id,
    )
    # Переупорядочить: пн, вт, ср, чт, пт, сб, вс (day_of_week 1,2,3,4,5,6,0)
    order = [1, 2, 3, 4, 5, 6, 0]
    by_day = {r["day_of_week"]: r for r in rows}
    return [by_day[d] for d in order if d in by_day]
