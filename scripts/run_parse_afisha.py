"""
Парсинг афиши с myagkm.ru и запись в БД.
Использование: python scripts/run_parse_afisha.py
Требуется: .env с DATABASE_URL; опционально AFISHA_TPOST_URLS, AFISHA_TELEGRAM_CHANNELS, AFISHA_PROXY.

Полное обновление афиши (сначала снять is_actual со всех строк, затем парсинг как обычно):
  AFISHA_FULL_REFRESH=1 python scripts/run_parse_afisha.py
  или: python scripts/run_parse_afisha.py --full-refresh
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Добавляем корень проекта в path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg
from aiohttp import ClientResponseError, ClientSession

from services.afisha_parser import (
    deactivate_implausible_event_times,
    extract_tpost_urls_from_afisha,
    fetch_page,
    fetch_tpost_urls_from_telegram_channels,
    fetch_tpost_urls_via_tilda_feed,
    parse_tpost_html,
    save_events,
    update_is_near_weekend,
)

# Страница афиши — канонический источник списка tpost-ссылок (правило: /afisha + все гиперссылки в контенте)
AFISHA_PAGE_URL = "https://myagkm.ru/afisha"

# URL по умолчанию, если со страницы /afisha не удалось извлечь ссылки (примеры обязательных источников)
DEFAULT_TPOST_URLS = [
    "https://myagkm.ru/tpost/safr0djm31-afisha-vihodnih-21-i-22-marta",
    "https://myagkm.ru/tpost/apok9kkos1-21-marta-v1200-interaktivnaya-programma",
    "https://myagkm.ru/tpost/yocpiby8z1-21-marta-v-1300-tvorcheskaya-vstrecha-do",
    "https://myagkm.ru/tpost/m46y2rbi41-21-marta-v-1500-kontsert-pedagogov-barna",
    "https://myagkm.ru/tpost/xan2bdr431-afisha-programm-semya-v-muzee",
    "https://myagkm.ru/tpost/nk1jv56sp1-pushkinskaya-karta-v-muzee-voennoi-istor",
    "https://myagkm.ru/tpost/6dm5eo0mo1-lektorii-k-300-letiyu-gornogo-dela-na-al",
    "https://myagkm.ru/tpost/k3nnir2z11-kvest-progulka-po-muzeyu",
]


def get_tpost_urls_fallback() -> list[str]:
    """Список из .env или дефолтный (используется, если с /afisha не извлекли ссылки)."""
    urls_str = os.getenv("AFISHA_TPOST_URLS", "").strip()
    if urls_str:
        return [u.strip() for u in urls_str.split(",") if u.strip()]
    return DEFAULT_TPOST_URLS


def _env_opt(name: str) -> str | None:
    v = os.getenv(name, "").strip()
    return v or None


def _want_full_refresh() -> bool:
    if any(a in ("--full-refresh", "--refresh") for a in sys.argv[1:]):
        return True
    v = os.getenv("AFISHA_FULL_REFRESH", "").strip().lower()
    return v in ("1", "true", "yes", "on")


async def get_tpost_urls(session: ClientSession, proxy: str | None) -> tuple[list[str], str]:
    """
    Источники (по приоритету):
    1) Публичный API ленты Tilda (параметры из HTML /afisha или из .env AFISHA_TILDA_*).
    2) Любые ссылки /tpost/ в HTML.
    3) Публичные ленты Telegram-каналов (t.me/s/…): ссылки myagkm.ru/tpost/ в постах.
    4) AFISHA_TPOST_URLS или DEFAULT_TPOST_URLS.
    Возвращает (список URL, метка источника для лога).
    """
    try:
        html = await fetch_page(session, AFISHA_PAGE_URL, proxy=proxy)
    except Exception:
        return (get_tpost_urls_fallback(), "ошибка загрузки /afisha → список по умолчанию / .env")

    feed_urls = await fetch_tpost_urls_via_tilda_feed(
        session,
        html,
        proxy=proxy,
        feeduid=_env_opt("AFISHA_TILDA_FEEDUID"),
        recid=_env_opt("AFISHA_TILDA_RECID"),
        root_zone=_env_opt("AFISHA_TILDA_ROOT_ZONE"),
    )
    anchor_urls = extract_tpost_urls_from_afisha(html)
    seen: set[str] = set()
    merged: list[str] = []
    for u in feed_urls + anchor_urls:
        if u not in seen:
            seen.add(u)
            merged.append(u)

    if feed_urls and anchor_urls:
        base_src = "лента Tilda (API) + ссылки в HTML /afisha"
    elif feed_urls:
        base_src = "лента Tilda (API)"
    elif anchor_urls:
        base_src = "ссылки в HTML /afisha"
    else:
        base_src = ""

    tg_urls: list[str] = []
    try:
        tg_urls = await fetch_tpost_urls_from_telegram_channels(session, proxy=proxy)
    except Exception:
        tg_urls = []
    tg_added = 0
    for u in tg_urls:
        if u not in seen:
            seen.add(u)
            merged.append(u)
            tg_added += 1

    if merged:
        parts: list[str] = []
        if base_src:
            parts.append(base_src)
        else:
            parts.append("только посты Telegram-каналов (t.me/s)")
        if tg_added and base_src:
            parts.append(f"+ {tg_added} tpost из Telegram")
        elif tg_urls and base_src and not tg_added:
            parts.append("Telegram (дубликаты tpost)")
        src = "; ".join(parts)
        return (merged, src)

    return (get_tpost_urls_fallback(), "список по умолчанию / .env (на /afisha не найдено tpost)")


async def main() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL не задан. Заполните .env")
        raise SystemExit(1)

    pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=2,
        server_settings={"client_encoding": "UTF8"},
    )
    if _want_full_refresh():
        status = await pool.execute("UPDATE events SET is_actual = FALSE")
        print(f"Полное обновление афиши: {status} — затем парсинг сайта и Telegram.")

    # Прокси только если задан AFISHA_PROXY
    proxy = os.getenv("AFISHA_PROXY", "").strip() or None
    total_saved = 0
    async with ClientSession() as session:
        urls, url_source = await get_tpost_urls(session, proxy)
        print(f"Парсинг {len(urls)} URL — источник: {url_source}")
        for url in urls:
            try:
                html = await fetch_page(session, url, proxy=proxy)
                events = parse_tpost_html(html, url)
                if events:
                    n = await save_events(pool, events)
                    total_saved += n
                    print(f"  {url}: {n} событий")
                else:
                    print(f"  {url}: 0 событий (или исключён)")
            except ClientResponseError as e:
                if e.status == 404:
                    print(
                        f"  {url}: 404 (страница не найдена — укажите реальные URL в .env AFISHA_TPOST_URLS)"
                    )
                else:
                    print(f"  {url}: ошибка — {e.status} {e}")
            except Exception as e:
                print(f"  {url}: ошибка — {e}")

    n_off = await deactivate_implausible_event_times(pool)
    if n_off:
        print(f"Снят флаг is_actual у {n_off} записей: время не целый час (:00).")
    await update_is_near_weekend(pool)
    await pool.close()
    print(f"Готово. Всего сохранено/обновлено: {total_saved}")


if __name__ == "__main__":
    asyncio.run(main())
