"""
Однократное применение migration_events_link_title_date_unique.sql:
замена уникального индекса по link на составной (link, title, start_date, time_info) для upsert нескольких событий с одной страницы.
Запуск: python scripts/apply_migration_events_link_title_date_unique.py
"""

import asyncio
import os
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def main() -> None:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL not set. Create .env from EnvExample.")
    path = (
        Path(__file__).resolve().parent.parent
        / "sql"
        / "migration_events_link_title_date_unique.sql"
    )
    if not path.exists():
        raise SystemExit(f"Not found: {path}")
    conn = await asyncpg.connect(url, server_settings={"client_encoding": "UTF8"})
    try:
        content = path.read_text(encoding="utf-8")
        await conn.execute(content)
        print("Done. Index events_link_unique dropped, events_link_title_date_unique created.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
