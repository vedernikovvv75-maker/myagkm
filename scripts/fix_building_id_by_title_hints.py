"""
Переносит события между площадками по подсказкам в title.

Почему нужно:
- В БД часть событий могла остаться с building_id=1 (ошибка парсинга/контейнерных страниц).
- В UI мы можем подменять адрес, но фильтрация "Мероприятия на площадке" идёт по building_id,
  поэтому события не "уходят" из одной площадки и не "появляются" в другой.

Что делает скрипт:
- Для is_actual событий, у которых building_id == 1 (или NULL), пытается вычислить правильный building_id
  по тексту title (services/building_hints.py).
- Если inferred in (2, 3) и отличается от текущего — обновляет building_id.

Запуск (нужно локальное .env с DATABASE_URL):
  python scripts/fix_building_id_by_title_hints.py
  python scripts/fix_building_id_by_title_hints.py --dry-run  # ничего не меняет
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

import asyncpg
from dotenv import load_dotenv


async def main(dry_run: bool) -> None:
    # Чтобы работал импорт `services.*` при запуске `python scripts/...`
    ROOT = Path(__file__).resolve().parent.parent
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    from services.building_hints import detect_building_id

    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL not set in .env")

    conn = await asyncpg.connect(database_url, server_settings={"client_encoding": "UTF8"})
    try:
        rows = await conn.fetch(
            """
            SELECT id, building_id, title
            FROM events
            WHERE is_actual = TRUE
              AND (building_id IS NULL OR building_id = 1)
              AND title IS NOT NULL
            """
        )

        updated = 0
        candidates = 0
        unchanged = 0

        for r in rows:
            candidates += 1
            current = r["building_id"] or 1
            inferred = detect_building_id(r["title"] or "")
            if inferred is None or inferred == current:
                unchanged += 1
                continue
            # Важно: обновляем только если это точно МВИ/Ползунова (2/3),
            # чтобы не менять что-то "непонятное".
            if inferred not in (2, 3):
                unchanged += 1
                continue

            if not dry_run:
                await conn.execute(
                    "UPDATE events SET building_id = $1 WHERE id = $2", inferred, r["id"]
                )
            updated += 1

        if dry_run:
            print(
                f"Dry-run done. candidates={candidates} unchanged={unchanged} would_update={updated}"
            )
        else:
            print(f"Update done. candidates={candidates} unchanged={unchanged} updated={updated}")

    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(dry_run=args.dry_run))
