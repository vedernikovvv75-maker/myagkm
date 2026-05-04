"""
Fetcher/parser for museum event pages (Tilda, tpost URLs, Telegram channel HTML).

Persists normalized rows via asyncpg according to `_prompts/AFISHA_RULES.md`.

Парсер афиши: tpost/Tilda/HTML + `t.me/s/…`. Список URL из лент и контента страниц.
"""

import json
import os
import re
import time
from datetime import date
from typing import Any
from urllib.parse import urljoin

import aiohttp
import asyncpg
from bs4 import BeautifulSoup

from services.building_hints import detect_building_id as _detect_building_id

# Страницы с этими фразами не парсятся вообще (нет мероприятий)
EXCLUDE_PAGE_ENTIRELY = [
    "график работы",
    "режим работы",
    "мартовские праздники",
    "санитарный день",
    "вниманию посетителей",
]
# Заголовки-контейнеры: страницу парсим (извлекаем события из текста), но не добавляем сам заголовок как одно мероприятие
CONTAINER_KEYWORDS = [
    "афиша выходных",
    "афиша на выходные",
    "афиша программ",
]
EXCLUDE_KEYWORDS = (
    EXCLUDE_PAGE_ENTIRELY + CONTAINER_KEYWORDS
)  # для обратной совместимости и fallback

# Тип мероприятия по подстрокам в заголовке/тексте
EVENT_TYPE_PATTERNS = [
    (["семья в музее", "для детей", "детск"], "family"),
    (["300 лет", "горное дело", "горного дела", "горнозавод", "лекторий", "лекци"], "lecture_300"),
    (["мастер-класс"], "master_class"),
    (["программа", "флориография"], "program"),
    (["выставка", "экспозиция"], "exhibition"),
]

MONTH_GENITIVE_RU = [
    "",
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


def _normalize_time(s: str) -> str:
    """12.00 -> 12:00, 14.00 -> 14:00."""
    s = s.strip().replace(".", ":")
    if re.match(r"^\d{1,2}:\d{2}$", s):
        return s
    return s


def _is_museum_plausible_event_time(time_str: str) -> bool:
    """
    В афише АГКМ время начала всегда целый час: 12:00, 13:00 (минуты 00).
    :15, :28, :30 и т.п. — как правило ошибка парсинга или время публикации на сайте (Tilda).
    """
    t = _normalize_time(time_str)
    m = re.match(r"^(\d{1,2}):(\d{2})$", t)
    if not m:
        return True
    return int(m.group(2)) == 0


def _is_publication_metadata_line(line: str) -> bool:
    """Служебные строки: дата публикации, «обновлено», короткая строка только со временем сайта."""
    s = line.strip()
    low = s.lower()
    months = "|".join(MONTH_GENITIVE_RU[1:])
    if re.search(
        r"(обновлен|опубликован|добавлен|размещён|размещен|время\s+публикации|дата\s+публикации)",
        low,
    ) and re.search(r"\d{1,2}[.:]\d{2}", s):
        return True
    # «19 марта 2026» / «19 марта 2026 г.» — типичный хвост tpost без текста события
    if re.match(rf"^\d{{1,2}}\s+({months})\s+\d{{4}}\s*(?:года?)?\.?\s*$", s, re.I):
        return True
    # Только дата/дата+время в формате сайта, без текста события
    if re.match(r"^\d{1,2}\.\d{1,2}\.\d{4}(\s+\d{1,2}:\d{2})?\s*$", s):
        return True
    # одна строка только «15:28» (часто следом после даты публикации)
    if re.match(r"^\d{1,2}:\d{2}\s*$", s) and not _is_museum_plausible_event_time(s):
        return True
    return False


def _resolve_event_building_id(
    event_title: str,
    source_line: str,
    page_building_hint: int | None,
) -> int:
    """
    Площадка для одной строки мероприятия: сначала явные слова в названии/строке,
    иначе подсказка со страницы (для одиночных карточек tpost), иначе главный корпус (1).
    Для контейнеров («афиша выходных») page_building_hint=None — общий адрес в шапке/подвале
    не применяется ко всем строкам.
    """
    chunk = f"{event_title or ''} {source_line or ''}"
    bid = _detect_building_id(chunk)
    if bid is not None:
        return bid
    if page_building_hint is not None:
        return page_building_hint
    return 1


def _detect_event_type(title: str, text: str) -> str:
    combined = (title + " " + text).lower()
    for hints, etype in EVENT_TYPE_PATTERNS:
        if any(h in combined for h in hints):
            return etype
    return "event"


def _detect_age_rating(text: str) -> str | None:
    m = re.search(r"\b(0\+|6\+|12\+|16\+|18\+)\b", text, re.I)
    return m.group(1) if m else None


def _detect_pushkin(text: str) -> bool:
    return bool(re.search(r"пушкинск(ая|ой)\s+карт|по\s+ПК|\(ПК\)", text, re.I))


def _find_ticket_url(soup: BeautifulSoup, base_url: str) -> str | None:
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if any(x in href for x in ("clck.ru", "kassir", "ticket", "vmuzey", "vmusee")):
            return href if href.startswith("http") else urljoin(base_url, href)
    return None


def _parse_russian_date(day: int, month: int, year: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _extract_lecture_series_time(text: str) -> str | None:
    """Из заголовка вида «с 7 февраля по 12 декабря в 14:00» извлекает время 14:00 для программы лекций."""
    m = re.search(
        r"с\s+\d{1,2}\s+\S+\s+по\s+\d{1,2}\s+\S+\s+в\s+(\d{1,2})[.:](\d{2})",
        text,
        re.I,
    )
    if m:
        return _normalize_time(f"{m.group(1)}:{m.group(2)}")
    m = re.search(r"\bв\s+(\d{1,2})[.:](\d{2})\b", text, re.I)
    if m:
        return _normalize_time(f"{m.group(1)}:{m.group(2)}")
    return None


def _extract_dates_and_events_from_text(
    text: str,
    title: str,
    link: str,
    page_building_hint: int | None,
    event_type: str,
    age_rating: str | None,
    ticket_url: str | None,
    is_pushkin: bool,
    year: int,
) -> list[dict[str, Any]]:
    """Разбирает текст страницы: даты (N марта, Суббота 14 марта, 14 и 15 марта), строки с временем и названием. Возвращает список событий."""
    events = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    current_dates: list[date] = []  # накопленные даты для следующих строк
    # Время для серии лекций («с X по Y в 14:00» + строки «N месяца – Название»)
    default_lecture_time: str | None = None
    if "программа лекций" in text.lower() or "лекторий" in title.lower():
        default_lecture_time = _extract_lecture_series_time(text)
        if default_lecture_time and not _is_museum_plausible_event_time(default_lecture_time):
            default_lecture_time = None

    # Паттерны дат
    re_single_day = re.compile(
        r"^(?:понедельник|вторник|среда|четверг|пятница|суббота|воскресенье)?\s*,?\s*(\d{1,2})\s+("
        + "|".join(MONTH_GENITIVE_RU[1:])
        + r")",
        re.I,
    )
    re_two_days = re.compile(
        r"(\d{1,2})\s+и\s+(\d{1,2})\s+(" + "|".join(MONTH_GENITIVE_RU[1:]) + r")",
        re.I,
    )
    # Строка «7 февраля – «Название лекции»» (программа лектория)
    re_date_dash_title = re.compile(
        r"^\s*\*?\s*(\d{1,2})\s+(" + "|".join(MONTH_GENITIVE_RU[1:]) + r")\s+[–\-]\s+(.+)",
        re.I,
    )

    for line in lines:
        if _is_publication_metadata_line(line):
            continue

        # Программа лекций: «7 февраля – «Название лекции»» — одно событие на дату с общим временем из заголовка
        m_lecture = re_date_dash_title.search(line)
        if m_lecture and default_lecture_time:
            d, mon, name_part = (
                int(m_lecture.group(1)),
                m_lecture.group(2),
                m_lecture.group(3).strip(),
            )
            month = MONTH_GENITIVE_RU.index(mon) if mon in MONTH_GENITIVE_RU else 0
            if month:
                dt = _parse_russian_date(d, month, year)
                if dt:
                    # Убираем кавычки и лишнее из названия («...» или лектор – ...)
                    lecture_title = re.sub(
                        r"^[«\"']?(.+?)[»\"']?\s*(?:\(лектор.*\))?\s*$", r"\1", name_part
                    ).strip()
                    if not lecture_title:
                        lecture_title = title
                    ev_bid = _resolve_event_building_id(lecture_title, line, page_building_hint)
                    events.append(
                        {
                            "title": lecture_title,
                            "start_date": dt,
                            "end_date": None,
                            "time_info": default_lecture_time,
                            "link": link,
                            "building_id": ev_bid,
                            "event_type": event_type,
                            "age_rating": age_rating,
                            "ticket_url": ticket_url,
                            "is_pushkin_card": is_pushkin,
                        }
                    )
            continue

        # Два дня: "14 и 15 марта"
        m2 = re_two_days.search(line)
        if m2:
            d1, d2, mon = int(m2.group(1)), int(m2.group(2)), m2.group(3)
            month = MONTH_GENITIVE_RU.index(mon) if mon in MONTH_GENITIVE_RU else 0
            if month:
                current_dates = []
                for d in (d1, d2):
                    dt = _parse_russian_date(d, month, year)
                    if dt:
                        current_dates.append(dt)
            continue

        # Строка "N марта в HH:MM" — проверяем ДО "N марта", чтобы время из заголовка не терялось
        # (иначе "21 марта в 15:00 Концерт..." даёт только дату, а время подхватывается с другой строки, напр. 16:45)
        m_in = re.search(
            r"(\d{1,2})\s+(" + "|".join(MONTH_GENITIVE_RU[1:]) + r")\s+в\s+(\d{1,2}[.:]\d{2})",
            line,
            re.I,
        )
        if m_in:
            d, mon, t = int(m_in.group(1)), m_in.group(2), _normalize_time(m_in.group(3))
            month = MONTH_GENITIVE_RU.index(mon) if mon in MONTH_GENITIVE_RU else 0
            if month and _is_museum_plausible_event_time(t):
                dt = _parse_russian_date(d, month, year)
                if dt:
                    ev_bid = _resolve_event_building_id(title, line, page_building_hint)
                    events.append(
                        {
                            "title": title,
                            "start_date": dt,
                            "end_date": None,
                            "time_info": t,
                            "link": link,
                            "building_id": ev_bid,
                            "event_type": event_type,
                            "age_rating": age_rating,
                            "ticket_url": ticket_url,
                            "is_pushkin_card": is_pushkin,
                        }
                    )
            continue

        # Один день: "7 марта" или "Суббота, 14 марта"
        m1 = re_single_day.search(line)
        if m1:
            d, mon = int(m1.group(1)), m1.group(2)
            month = MONTH_GENITIVE_RU.index(mon) if mon in MONTH_GENITIVE_RU else 0
            if month:
                dt = _parse_russian_date(d, month, year)
                if dt:
                    current_dates = [dt]
            continue

        # Строка с временем и названием: "12:00 Название" / "В 14:00 Название" / "11.00 и 14.00 Название"
        time_matches = list(
            re.finditer(r"(?:в\s+)?(\d{1,2}[.:]\d{2})(?:\s+и\s+(\d{1,2}[.:]\d{2}))?", line, re.I)
        )
        if time_matches and current_dates:
            rest = line
            for tm in time_matches:
                t1 = _normalize_time(tm.group(1))
                t2 = _normalize_time(tm.group(2)) if tm.group(2) else None
                if not _is_museum_plausible_event_time(t1):
                    continue
                if t2 and not _is_museum_plausible_event_time(t2):
                    t2 = None
                # Название — всё после последнего времени на этой строке
                name_part = rest[tm.end() :].strip()
                if not name_part:
                    name_part = title
                for d in current_dates:
                    ev_bid = _resolve_event_building_id(
                        name_part or title, line, page_building_hint
                    )
                    events.append(
                        {
                            "title": name_part or title,
                            "start_date": d,
                            "end_date": None,
                            "time_info": t1,
                            "link": link,
                            "building_id": ev_bid,
                            "event_type": event_type,
                            "age_rating": age_rating,
                            "ticket_url": ticket_url,
                            "is_pushkin_card": is_pushkin,
                        }
                    )
                    if t2:
                        events.append(
                            {
                                "title": name_part or title,
                                "start_date": d,
                                "end_date": None,
                                "time_info": t2,
                                "link": link + "#" + t2,
                                "building_id": ev_bid,
                                "event_type": event_type,
                                "age_rating": age_rating,
                                "ticket_url": ticket_url,
                                "is_pushkin_card": is_pushkin,
                            }
                        )
            continue

    if not events and title and not any(kw in (title + text).lower() for kw in EXCLUDE_KEYWORDS):
        # Одно событие без конкретной даты (только заголовок)
        ev_bid = _resolve_event_building_id(title, title + "\n" + text, page_building_hint)
        events.append(
            {
                "title": title,
                "start_date": None,
                "end_date": None,
                "time_info": None,
                "link": link,
                "building_id": ev_bid,
                "event_type": event_type,
                "age_rating": age_rating,
                "ticket_url": ticket_url,
                "is_pushkin_card": is_pushkin,
            }
        )
    return events


# User-Agent браузера — без него некоторые серверы/прокси обрывают соединение (WinError 1236 и др.)
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


async def fetch_page(session: aiohttp.ClientSession, url: str, proxy: str | None = None) -> str:
    """Загружает HTML страницы."""
    kwargs = {"timeout": aiohttp.ClientTimeout(total=30), "headers": DEFAULT_HEADERS}
    if proxy:
        kwargs["proxy"] = proxy
    async with session.get(url, **kwargs) as resp:
        resp.raise_for_status()
        return await resp.text()


def extract_tpost_urls_from_afisha(html: str, base_url: str = "https://myagkm.ru") -> list[str]:
    """
    Извлекает из HTML страницы /afisha все ссылки на tpost (https://myagkm.ru/tpost/...).
    Правило: источники парсинга = страница /afisha + все гиперссылки в её контенте.
    Дополнительно: сырой поиск URL в HTML (на случай JSON/атрибутов без <a>).
    """
    soup = BeautifulSoup(html, "html.parser")
    seen: set[str] = set()
    result: list[str] = []

    def add_url(full: str) -> None:
        full = full.split("#")[0].split("?")[0].rstrip("/")
        if "myagkm.ru/tpost/" in full and full not in seen:
            seen.add(full)
            result.append(full)

    for a in soup.find_all("a", href=True):
        href = (a["href"] or "").strip()
        if not href or (not href.startswith("/") and "myagkm.ru" not in href):
            continue
        full = urljoin(base_url, href)
        if "myagkm.ru/tpost/" in full:
            add_url(full)

    for m in re.findall(r"https://myagkm\.ru/tpost/[a-zA-Z0-9\-]+", html):
        add_url(m)

    return result


def normalize_telegram_channel_username(part: str) -> str:
    """@kraeved4sky, t.me/agkm1823 или полный URL → короткий username канала."""
    s = (part or "").strip()
    if not s:
        return ""
    s = s.lstrip("@")
    low = s.lower()
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if low.startswith(prefix):
            s = s[len(prefix) :]
            break
    s = s.split("/")[0].split("?")[0].strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9_]{4,31}$", s):
        return ""
    return s


def get_afisha_telegram_channel_usernames() -> list[str]:
    """
    Каналы музея: из публичных постов t.me/s/<user> подтягиваются ссылки myagkm.ru/tpost/...

    AFISHA_TELEGRAM_CHANNELS — список через запятую (username без @).
    Если переменная не задана — по умолчанию agkm1823, kraeved4sky.
    Отключить парсинг каналов: AFISHA_TELEGRAM_CHANNELS=- (или 0, false, no, off).
    """
    raw = os.getenv("AFISHA_TELEGRAM_CHANNELS", "").strip()
    if raw.lower() in ("-", "false", "0", "no", "off"):
        return []
    if raw:
        out: list[str] = []
        for p in raw.split(","):
            u = normalize_telegram_channel_username(p)
            if u and u not in out:
                out.append(u)
        return out
    return ["agkm1823", "kraeved4sky"]


def _telegram_channel_next_before(html: str, username: str) -> str | None:
    """Параметр ?before= для предыдущей страницы ленты t.me/s/<username>."""
    soup = BeautifulSoup(html, "html.parser")
    prev = soup.find("link", rel="prev")
    if prev and prev.get("href"):
        m = re.search(r"before=(\d+)", prev["href"])
        if m:
            return m.group(1)
    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if "before=" not in href:
            continue
        if f"/s/{username}" in href or href.startswith("?before="):
            m = re.search(r"before=(\d+)", href)
            if m:
                return m.group(1)
    m = re.search(rf"https://t\.me/s/{re.escape(username)}\?before=(\d+)", html)
    return m.group(1) if m else None


async def fetch_tpost_urls_from_telegram_channels(
    session: aiohttp.ClientSession,
    *,
    proxy: str | None = None,
    usernames: list[str] | None = None,
) -> list[str]:
    """
    Собирает URL карточек tpost из публичной веб-ленты Telegram-каналов.
    Источник: https://t.me/s/<username> (без Bot API и без входа в канал).
    """
    names = usernames if usernames is not None else get_afisha_telegram_channel_usernames()
    if not names:
        return []
    try:
        max_pages = int(os.getenv("AFISHA_TELEGRAM_PAGES", "5") or "5")
    except ValueError:
        max_pages = 5
    max_pages = max(1, min(max_pages, 30))

    seen: set[str] = set()
    collected: list[str] = []

    for uname in names:
        before: str | None = None
        for _ in range(max_pages):
            url = f"https://t.me/s/{uname}"
            if before:
                url = f"{url}?before={before}"
            try:
                html = await fetch_page(session, url, proxy=proxy)
            except Exception:
                break
            for u in extract_tpost_urls_from_afisha(html):
                if u not in seen:
                    seen.add(u)
                    collected.append(u)
            nxt = _telegram_channel_next_before(html, uname)
            if not nxt or nxt == before:
                break
            before = nxt

    return collected


def parse_tilda_afisha_feed_meta(html: str) -> dict[str, str] | None:
    """
    Из блока ленты Tilda на /afisha: feeduid, recid ленты, зона API (data-tilda-root-zone).
    """
    root_zone = None
    m = re.search(r'data-tilda-root-zone="([^"]*)"', html)
    if m:
        root_zone = (m.group(1) or "").strip() or None

    recid = None
    m = re.search(r'data-feed-recid="(\d+)"', html)
    if m:
        recid = m.group(1)

    feeduid = None
    m = re.search(r"recid:'(\d+)',feeduid:'(\d+)'", html)
    if m:
        recid = recid or m.group(1)
        feeduid = m.group(2)
    if not feeduid:
        m = re.search(r"feeduid:'(\d+)'", html)
        if m:
            feeduid = m.group(1)

    if not feeduid or not recid:
        return None
    return {"feeduid": feeduid, "recid": recid, "root_zone": root_zone or ""}


def _tilda_feeds_api_host(root_zone: str) -> str:
    """Как в tilda-feed-1.1.min.js: при data-tilda-root-zone → feeds.tildaapi.<zone>, иначе feeds.tildacdn.com."""
    z = (root_zone or "").strip().lower()
    if z:
        return f"feeds.tildaapi.{z}"
    return "feeds.tildacdn.com"


async def fetch_tpost_urls_via_tilda_feed(
    session: aiohttp.ClientSession,
    afisha_html: str,
    proxy: str | None = None,
    *,
    feeduid: str | None = None,
    recid: str | None = None,
    root_zone: str | None = None,
    page_size: int = 60,
) -> list[str]:
    """
    Загружает список карточек афиши через публичный GET /api/getfeed/ (лента Tilda на странице /afisha).
    """
    meta = parse_tilda_afisha_feed_meta(afisha_html)
    if meta:
        feeduid = feeduid or meta["feeduid"]
        recid = recid or meta["recid"]
        if root_zone is None:
            root_zone = meta.get("root_zone") or ""

    if not feeduid or not recid:
        return []

    host = _tilda_feeds_api_host(root_zone or "")
    base = f"https://{host}/api/getfeed/"
    kwargs = {"timeout": aiohttp.ClientTimeout(total=35), "headers": DEFAULT_HEADERS}
    if proxy:
        kwargs["proxy"] = proxy

    collected: list[str] = []
    seen: set[str] = set()
    slice_idx: int | None = None
    total_expected: int | None = None

    for _ in range(15):
        params: dict[str, Any] = {
            "feeduid": feeduid,
            "recid": recid,
            "c": str(int(time.time() * 1000)),
            "size": str(page_size),
            "sort[date]": "desc",
            "filters[date]": "",
        }
        if slice_idx is not None:
            params["slice"] = str(slice_idx)

        async with session.get(base, params=params, **kwargs) as resp:
            resp.raise_for_status()
            text = await resp.text()
        if not text.strip():
            break
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            break
        posts = data.get("posts") or []
        for p in posts:
            u = (p.get("url") or "").strip()
            if not u or "myagkm.ru/tpost/" not in u:
                continue
            u = u.split("#")[0].split("?")[0].rstrip("/")
            if u not in seen:
                seen.add(u)
                collected.append(u)
        total_expected = int(data.get("total") or len(posts))
        if len(collected) >= total_expected or not posts:
            break
        slice_idx = int(data.get("slice") or 0) + 1

    return collected


def parse_tpost_html(html: str, url: str, year: int | None = None) -> list[dict[str, Any]]:
    """Парсит HTML страницы tpost, возвращает список событий (словари для вставки в events)."""
    soup = BeautifulSoup(html, "html.parser")
    year = year or date.today().year
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    # Заголовок — часто h1 или .t-title
    title_el = soup.find("h1") or soup.find(class_=re.compile(r"title|heading", re.I))
    title = title_el.get_text(strip=True) if title_el else ""

    # Страницы расписания/объявлений без мероприятий — не парсим
    text_for_exclude = (title + " " + soup.get_text()).lower()
    if any(kw in text_for_exclude for kw in EXCLUDE_PAGE_ENTIRELY):
        return []

    main_text = soup.get_text(separator="\n", strip=True)
    title_lower = (title or "").lower()
    is_container_page = any(kw in title_lower for kw in CONTAINER_KEYWORDS)
    # На сводных страницах один раз упомянутый адрес главного корпуса не должен назначаться всем строкам.
    page_building_hint = None if is_container_page else _detect_building_id(title + " " + main_text)
    event_type = _detect_event_type(title, main_text)
    age_rating = _detect_age_rating(main_text)
    is_pushkin = _detect_pushkin(main_text)
    ticket_url = _find_ticket_url(soup, url)

    return _extract_dates_and_events_from_text(
        main_text,
        title=title or "Мероприятие",
        link=url,
        page_building_hint=page_building_hint,
        event_type=event_type,
        age_rating=age_rating,
        ticket_url=ticket_url,
        is_pushkin=is_pushkin,
        year=year,
    )


async def save_events(pool: asyncpg.Pool, events: list[dict[str, Any]]) -> int:
    """Сохраняет события в БД. При наличии link — upsert, иначе insert. Возвращает количество обработанных."""
    count = 0
    for ev in events:
        link = ev.get("link")
        row = {
            "title": ev.get("title", ""),
            "start_date": ev.get("start_date"),
            "end_date": ev.get("end_date"),
            "time_info": ev.get("time_info"),
            "link": link,
            "building_id": ev.get("building_id"),
            "event_type": ev.get("event_type", "event"),
            "age_rating": ev.get("age_rating"),
            "ticket_url": ev.get("ticket_url"),
            "is_actual": True,
        }
        is_pc = ev.get("is_pushkin_card", False)
        if link:
            await pool.execute(
                """
                INSERT INTO events (title, description, start_date, end_date, time_info, link, building_id, event_type, age_rating, ticket_url, is_actual, is_pushkin_card)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                ON CONFLICT (link, title, start_date, time_info) WHERE (link IS NOT NULL) DO UPDATE SET
                    description = EXCLUDED.description,
                    end_date = EXCLUDED.end_date,
                    building_id = EXCLUDED.building_id,
                    event_type = EXCLUDED.event_type,
                    age_rating = EXCLUDED.age_rating,
                    ticket_url = EXCLUDED.ticket_url,
                    is_actual = TRUE,
                    is_pushkin_card = EXCLUDED.is_pushkin_card
                """,
                row["title"],
                ev.get("description"),
                row["start_date"],
                row["end_date"],
                row["time_info"],
                row["link"],
                row["building_id"],
                row["event_type"],
                row["age_rating"],
                row["ticket_url"],
                row["is_actual"],
                is_pc,
            )
        else:
            await pool.execute(
                """
                INSERT INTO events (title, description, start_date, end_date, time_info, building_id, event_type, age_rating, ticket_url, is_actual, is_pushkin_card)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                """,
                row["title"],
                ev.get("description"),
                row["start_date"],
                row["end_date"],
                row["time_info"],
                row["building_id"],
                row["event_type"],
                row["age_rating"],
                row["ticket_url"],
                row["is_actual"],
                is_pc,
            )
        count += 1
    return count


async def update_is_near_weekend(pool: asyncpg.Pool) -> None:
    """Для записей с is_actual=TRUE выставляет is_near_weekend: True если start_date в ближайшие 7 дней и сб/вс."""
    today = date.today()
    from datetime import timedelta

    end = today + timedelta(days=7)
    await pool.execute(
        """
        UPDATE events SET is_near_weekend = (EXTRACT(DOW FROM start_date) IN (0, 6))
        WHERE is_actual = TRUE AND start_date IS NOT NULL AND start_date >= $1 AND start_date <= $2
        """,
        today,
        end,
    )
    await pool.execute(
        """
        UPDATE events SET is_near_weekend = FALSE
        WHERE is_actual = TRUE AND (start_date IS NULL OR start_date < $1 OR start_date > $2)
        """,
        today,
        end,
    )


async def deactivate_implausible_event_times(pool: asyncpg.Pool) -> int:
    """
    Снимает is_actual с записей, у которых time_info не в формате целого часа (не :00).
    Старые строки в БД не удаляются парсером из-за другого time_info в ON CONFLICT.
    """
    rows = await pool.fetch(
        "SELECT id, time_info FROM events WHERE is_actual = TRUE AND time_info IS NOT NULL AND time_info <> ''"
    )
    bad: list[int] = []
    for r in rows:
        if not _is_museum_plausible_event_time(str(r["time_info"])):
            bad.append(int(r["id"]))
    if not bad:
        return 0
    await pool.execute("UPDATE events SET is_actual = FALSE WHERE id = ANY($1::int[])", bad)
    return len(bad)
