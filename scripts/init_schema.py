"""Bootstrap PostgreSQL schema for the bot (`schema.sql` + migrations + optional seeds).

Применение с нуля: `DATABASE_URL` из `.env`, порядок файлов см. SQL_ORDER в коде.
Кодировка клиента: UTF-8.
"""

import asyncio
import os
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

load_dotenv()

# Порядок: schema, затем миграции по возрастанию номера
SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
SQL_ORDER = [
    "schema.sql",
    "migration_dedupe_events_link.sql",
    "migration_events_link_unique.sql",
    "migration_events_extra.sql",
    "migration_events_link_title_date_unique.sql",
    "migration_user_event_reminders_unique.sql",
]
SEED_OPTIONAL = [
    "seed_buildings_schedule.sql",
]


def _split_sql(content: str) -> list[str]:
    """Разбить SQL на отдельные команды (asyncpg выполняет по одной). Убираем только ведущие комментарии."""
    statements = []
    for part in content.replace("\r\n", "\n").split(";\n"):
        lines = part.strip().split("\n")
        while lines and (not lines[0].strip() or lines[0].strip().startswith("--")):
            lines.pop(0)
        stmt = "\n".join(lines).strip()
        if stmt:
            statements.append(stmt + ";")
    return statements


async def main() -> None:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL not set. Create .env from EnvExample.")
    try:
        conn = await asyncpg.connect(
            url,
            server_settings={"client_encoding": "UTF8"},
        )
    except (ConnectionRefusedError, OSError) as e:
        print("Не удалось подключиться к PostgreSQL:")
        print(f"  {e}")
        print("\nПроверьте:")
        print("  • Запущен ли сервер PostgreSQL (localhost:5432 или хост из DATABASE_URL).")
        print("  • Верны ли в .env хост, порт, пользователь и пароль в DATABASE_URL.")
        raise SystemExit(1) from e
    try:
        for name in SQL_ORDER + SEED_OPTIONAL:
            path = SQL_DIR / name
            if not path.exists():
                print(f"Skip (not found): {name}")
                continue
            print(f"Execute: {name}")
            content = path.read_text(encoding="utf-8")
            if "DO $$" in content:
                await conn.execute(content)
            else:
                for stmt in _split_sql(content):
                    if stmt.strip():
                        await conn.execute(stmt)
        print("Done.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
