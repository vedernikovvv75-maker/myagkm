"""
Подсказки площадки музея по тексту (название мероприятия, строка афиши).
Используются парсером афиши и отображением адреса (исправление старых записей в БД).
"""
import re
import unicodedata
from typing import Dict, Optional, Tuple

# Порядок: сначала Ползунова, МВИ, главный корпус
_BUILDING_DETECTION_ORDER: Tuple[int, ...] = (3, 2, 1)

BUILDING_HINTS: Dict[int, Tuple[str, ...]] = {
    1: ("красноармейский", "постоянные экспозиции"),
    2: (
        "комсомольский",
        "военной истории",
        "музей военной",
        "73б",
        "73 б",
        "всё для фронта",
        "все для фронта",
        "всё для победы",
        "все для победы",
        "за нашу советскую родину",
        "за нашу советскую",
    ),
    3: (
        "ползунова",
        "ползунов",
        "выставочн",
        "по выставке",
        "экскурсия по выставке",
        "тематическая экскурсия по выставке",
    ),
}


def normalize_text_for_building_hints(text: str) -> str:
    """
    Приводит текст к виду, устойчивому к типографике сайта и Tilda:
    ё→е, кавычки/узкие пробелы, NFKC.
    """
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = t.lower()
    t = t.replace("ё", "е")
    for ch in (
        "\u00ab",
        "\u00bb",
        "\u201c",
        "\u201d",
        "\u201e",
        "\u201a",
        "\u2039",
        "\u203a",
        "'",
        '"',
        "«",
        "»",
    ):
        t = t.replace(ch, " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def detect_building_id(text: str) -> Optional[int]:
    """Определяет building_id по подсказкам или None."""
    t = normalize_text_for_building_hints(text)
    if not t:
        return None
    for building_id in _BUILDING_DETECTION_ORDER:
        hints = BUILDING_HINTS.get(building_id, ())
        if any(h in t for h in hints):
            return building_id
    return None


def effective_building_id_for_display(
    building_id: Optional[int],
    title: Optional[str],
) -> Optional[int]:
    """
    Если в БД ошибочно стоит главный корпус (1), а по названию явно МВИ (2) или Ползунова (3) —
    показываем правильную площадку. Не перетираем уже верные 2/3.
    """
    inferred = detect_building_id(title or "")
    if inferred is None:
        return building_id
    if building_id is None:
        return inferred
    if building_id == 1 and inferred in (2, 3):
        return inferred
    return building_id
