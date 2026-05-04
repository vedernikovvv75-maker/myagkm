"""
Служебный скрипт: показывает, откуда берутся URL для парсера афиши.

Основной путь — `python scripts/run_parse_afisha.py`: там же запрос к API ленты Tilda
и слияние с ссылками из HTML /afisha.

Этот скрипт только загружает /afisha и печатает:
- параметры ленты (если распознаны в HTML);
- ссылки /tpost/ из разметки и сырого HTML.
"""

import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.afisha_parser import extract_tpost_urls_from_afisha, parse_tilda_afisha_feed_meta

AFISHA = "https://myagkm.ru/afisha"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def main() -> None:
    req = urllib.request.Request(
        AFISHA, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"}
    )
    html = urllib.request.urlopen(req, timeout=35).read().decode("utf-8", "replace")
    meta = parse_tilda_afisha_feed_meta(html)
    print("Метаданные ленты Tilda (из HTML):", meta or "не найдены")
    urls = extract_tpost_urls_from_afisha(html)
    print(f"Ссылки tpost в HTML (без API): {len(urls)}")
    for u in urls:
        print(u)
    print("\nПолный список карточек — через API при запуске run_parse_afisha.py", flush=True)


if __name__ == "__main__":
    main()
