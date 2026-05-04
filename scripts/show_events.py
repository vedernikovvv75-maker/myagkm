"""
Вывод событий из таблицы events (результаты парсинга).
Запуск: python scripts/show_events.py
Требуется: .env с DATABASE_URL.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import asyncpg


async def main() -> None:
    url = os.getenv("DATABASE_URL")
    if not url:
        print("DATABASE_URL не задан. Заполните .env")
        return
    try:
        conn = await asyncpg.connect(url, server_settings={"client_encoding": "UTF8"})
    except Exception as e:
        print("Ошибка подключения к БД:", e)
        return
    try:
        rows = await conn.fetch("""
            SELECT id, title, start_date, end_date, time_info, link, building_id, is_actual
            FROM events
            ORDER BY start_date NULLS LAST, time_info NULLS LAST
        """)
        print(f"Всего записей в events: {len(rows)}\n")
        for r in rows:
            print(
                f"ID {r['id']} | is_actual={r['is_actual']} | {r['start_date']} | {r['time_info'] or '—'} | building_id={r['building_id']}"
            )
            print(f"   {r['title']}")
            print(f"   link: {r['link'] or '—'}")
            print()
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
