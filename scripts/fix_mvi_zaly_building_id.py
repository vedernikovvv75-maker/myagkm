"""
Разовая правка БД: обзорная экскурсия по залам МВИ («Всё для фронта» и т.д.) → building_id = 2.

Запуск из корня проекта (нужен .env с DATABASE_URL):
  python scripts/fix_mvi_zaly_building_id.py
"""

import asyncio
import os
import sys
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

# Условия согласованы с services/building_hints.py (LOWER + типичные варианты буквы ё)
SQL_UPDATE = """
UPDATE events
SET building_id = 2
WHERE is_actual = TRUE
  AND building_id IS DISTINCT FROM 2
  AND (
    lower(replace(title, 'ё', 'е')) LIKE '%все для фронта%'
    OR lower(replace(title, 'ё', 'е')) LIKE '%все для победы%'
    OR lower(replace(title, 'ё', 'е')) LIKE '%за нашу советскую%'
  );
"""


async def main() -> None:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL не задан в .env")
    conn = await asyncpg.connect(url, server_settings={"client_encoding": "UTF8"})
    try:
        res = await conn.execute(SQL_UPDATE)
        print(res)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
