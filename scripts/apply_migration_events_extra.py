"""
Однократное применение migration_events_extra.sql (добавляет is_pushkin_card, is_near_weekend в events).
Используйте, если парсер афиши падает с UndefinedColumnError: is_near_weekend.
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
    path = Path(__file__).resolve().parent.parent / "sql" / "migration_events_extra.sql"
    if not path.exists():
        raise SystemExit(f"Not found: {path}")
    conn = await asyncpg.connect(url, server_settings={"client_encoding": "UTF8"})
    try:
        content = path.read_text(encoding="utf-8")
        await conn.execute(content)
        print("Done. Columns is_pushkin_card, is_near_weekend applied if missing.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
