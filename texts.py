"""
Тексты бота: приветствие, расписание таблицей (HTML красный/зелёный), программы для педагогов.
"""
import re
from datetime import date
from typing import Optional, Tuple

from config import (
    TIMEZONE,
    WEEKDAY_NOMINATIVE,
    WEEKDAY_GENITIVE,
    MONTH_GENITIVE,
    BUILDING_ADDRESSES,
)

# Номера в списках мероприятий: 1️⃣…🔟, затем 1️⃣1️⃣, 1️⃣2️⃣, …
_EMOJI_NUM_1_TO_10 = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")
_KEYCAP_0_9 = ("0️⃣", "1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣")


def event_list_number_badge(zero_based_index: int) -> str:
    """Эмодзи-номер пункта в списке: 1–10 как одна пиктограмма, 11+ — склейка цифр (напр. 1️⃣1️⃣)."""
    n = zero_based_index + 1
    if n < 1:
        return "❔"
    if n <= 10:
        return _EMOJI_NUM_1_TO_10[n - 1]
    return "".join(_KEYCAP_0_9[int(ch)] for ch in str(n))


def get_welcome_greeting(first_name: str) -> str:
    """Короткое приветствие (первый пузырь при /start)."""
    name = (first_name or "").strip() or "друг"
    return f"Привет, {name}! 👋\n\nЯ бот краеведческого музея."


def get_welcome_body() -> str:
    """Второй пузырь при /start: дата, режим работы, разделы."""
    now = date.today()
    weekday_i = now.weekday()  # 0=пн, 6=вс
    day_name = WEEKDAY_NOMINATIVE[weekday_i + 1] if weekday_i < 6 else WEEKDAY_NOMINATIVE[0]
    num = now.day
    month = MONTH_GENITIVE[now.month]

    last_wednesday = _last_wednesday_of_month(now.year, now.month)
    is_sanitary_wednesday = weekday_i == 2 and now == last_wednesday

    # Фраза про выходные пн–вт: только в пн, вт, сб, вс (в ср/чт/пт не дублируем — в блоке ниже уже «Пн, вт — выходные»).
    if is_sanitary_wednesday:
        closed_phrase = "В последнюю среду месяца музей не работает (санитарный день)."
    elif weekday_i in (0, 1, 5, 6):  # пн, вт, сб, вс
        closed_phrase = "В понедельник и вторник музей не работает."
    else:
        closed_phrase = ""

    # В пн/вт музей закрыт — заголовок «Когда открыты:»; в остальные дни — про свободное посещение
    if weekday_i in (0, 1):
        open_heading = "Когда открыты:"
    else:
        open_heading = "Для свободного посещения открыты:"

    after_date = f"{closed_phrase}\n\n" if closed_phrase else "\n"

    return f"""Сегодня {day_name}, {num} {month}.
{after_date}{open_heading}

🏛️ <b>Постоянные экспозиции</b> (пр. Красноармейский, 28):
ср, пт–вс 9:30–17:30; чт 11:00–19:00.
Пн, вт — выходные.

🎖️ <b>Музей военной истории</b> (пр. Комсомольский, 73Б):
ср, пт–вс 9:30–17:30; чт 11:00–19:00.
Пн, вт — выходные.

🖼️ <b>Выставочная площадка</b> (ул. Ползунова, 39):
ср–вс 11:00–19:00.
Пн, вт — выходные.

Выберите раздел ниже 👇"""


def get_welcome_text() -> str:
    """Полный приветственный текст (для обратной совместимости, например из других модулей)."""
    return get_welcome_greeting("") + "\n\n" + get_welcome_body()


def get_consent_notice() -> str:
    """Краткое напоминание о согласии при использовании бота."""
    return "Нажимая кнопки меню, вы соглашаетесь с условиями использования бота. Подробнее: /pers"


def get_pers_text() -> str:
    """Текст о защите персональных данных и использовании их ботом (команда /pers)."""
    return """<b>Защита персональных данных</b>

Бот Алтайского государственного краеведческого музея (АГКМ) обрабатывает данные в соответствии с политикой конфиденциальности музея.

<b>Какие данные использует бот:</b>
• <b>Идентификатор Telegram</b> (tg_id) — для связи вашего аккаунта с записью в базе бота и привязки напоминаний.
• <b>Имя и имя пользователя</b> (first_name, username) — для обращения и учёта в системе (лид).
• <b>Дата и время активности</b> — последний визит в бота (last_activity), дата первого запуска (joined_at).
• <b>Действия в боте</b> — факты нажатий кнопок, просмотра афиши, выбора мероприятий (таблица interactions) для улучшения сервиса и персонализации.
• <b>Напоминания</b> — если вы включаете напоминания о мероприятиях, хранятся выбранные события и время напоминания.
• <b>Ответы анкет</b> — если вы проходите анкету «Я уже был / сейчас в музее», ответы сохраняются для учёта обратной связи.

Данные хранятся на защищённом сервере, не передаются третьим лицам в рекламных целях. Вы можете в любой момент прекратить использование бота (удалить чат или отписаться).

Подробные условия использования и контакты музея — на сайте музея."""


def _escape_html(s: str) -> str:
    """Экранирование для Telegram HTML: & < >."""
    if not s:
        return s
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_event_title_html(title: str) -> str:
    """Название для списка мероприятий: экранирование + выделение «...» тегом <b>."""
    s = _escape_html(title or "")
    return re.sub(r"«([^»]+)»", r"<b>«\1»</b>", s)


def strip_redundant_datetime_from_title(title: str) -> str:
    """Убирает дублирующие «21 марта в 15:00 » из начала названия (дата/время уже в выводе)."""
    if not title or not title.strip():
        return title
    # NBSP и узкие пробелы (часто с Tilda) — как обычный пробел для regex
    s = re.sub(r"[\u00a0\u2007\u2009\u202f]+", " ", title)
    months = "|".join(MONTH_GENITIVE[1:])
    # «в 12:00» и «в12:00» после названия месяца
    s = re.sub(
        r"^\d{1,2}\s+(" + months + r")\s+в\s*\d{1,2}[.:]\d{2}\s+",
        "",
        s,
        flags=re.I,
    ).strip()
    return s


def normalize_time_for_dedupe(time_info: Optional[str]) -> str:
    """Приводит time_info к виду H:MM для сравнения дублей."""
    if not time_info:
        return ""
    t = str(time_info).strip().replace(".", ":")
    m = re.match(r"^(\d{1,2}):(\d{2})", t)
    if m:
        return f"{int(m.group(1))}:{m.group(2)}"
    return t.lower()


def normalize_title_for_dedupe(title: str) -> str:
    """
    Нормализация заголовка для схлопывания дублей (разный ё/е, мусор с датой в начале, суффикс возраста).
    """
    raw = re.sub(r"[\u00a0\u2007\u2009\u202f]+", " ", (title or ""))
    s = strip_redundant_datetime_from_title(raw)
    months = "|".join(MONTH_GENITIVE[1:])
    # Снимаем префикс даты/времени до 3 раз (двойной мусор в title)
    for _ in range(3):
        prev = s
        s = re.sub(
            r"^\d{1,2}\s+(" + months + r")\s+в\s*\d{1,2}[.:]\d{2}\s+",
            "",
            s,
            flags=re.I,
        ).strip()
        if s == prev:
            break
    # хвост возраста: ", 6+" / ", 6+." / " (12+)" / " (6+)." — иначе дубли «Зелёная»/«Зеленая» не схлопнутся
    for _ in range(3):
        prev = s
        s = re.sub(r"\s*,\s*\d+\s*\+\s*\.?", "", s, flags=re.I).strip()
        s = re.sub(r"\s*\(\s*\d+\s*\+\s*\)\s*\.?", "", s, flags=re.I).strip()
        if s == prev:
            break
    s = s.replace("ё", "е").replace("Ё", "Е")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = s.rstrip(".,; ")
    return s


def event_dedupe_fingerprint(title: Optional[str], time_info: Optional[str]) -> Tuple[str, str]:
    """Ключ для дедупликации в выдаче: (нормализованное название, нормализованное время)."""
    return (normalize_title_for_dedupe(title or ""), normalize_time_for_dedupe(time_info))


def _last_wednesday_of_month(year: int, month: int) -> date:
    from calendar import monthrange
    last = date(year, month, monthrange(year, month)[1])
    # от последнего дня отступаем до среды (2)
    while last.weekday() != 2:
        last = date(year, month, last.day - 1)
    return last


def format_schedule_table(
    rows: list,
    day_names: list,
    is_sanitary_wednesday: bool = False,
) -> str:
    """
    rows: список с day_of_week, open_time, close_time, is_closed (порядок пн–вс).
    day_names: подписи пн, вт, ср, чт, пт, сб, вс.
    is_sanitary_wednesday: последняя среда месяца — помечаем эмодзи 🔴.
    В Telegram HTML не поддерживает <span style="color">, используем эмодзи 🔴/🟢.
    """
    lines = []
    for i, r in enumerate(rows):
        day_label = day_names[i] if i < len(day_names) else str(r.get("day_of_week", ""))
        is_closed_row = r.get("is_closed") or (day_label == "ср" and is_sanitary_wednesday)
        if is_closed_row:
            time_str = "выходной" if r.get("is_closed") else "санитарный день"
            mark = "🔴"
        else:
            o = r.get("open_time")
            c = r.get("close_time")
            if o and c:
                time_str = f"{str(o)[:5]}–{str(c)[:5]}"
            else:
                time_str = "—"
            mark = "🟢"
        lines.append(f"{mark} {day_label} — {time_str}")
    return "\n".join(lines)


def is_last_wednesday_of_month(today: date) -> bool:
    """Сегодня — последняя среда месяца?"""
    if today.weekday() != 2:  # не среда
        return False
    from calendar import monthrange
    last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
    while last_day.weekday() != 2:
        last_day = date(today.year, today.month, last_day.day - 1)
    return today == last_day


# Описания площадок для «Спланировать визит»
PLACE_1_DESCRIPTION = """🦌 Раздел постоянной экспозиции <b>«Природа Алтая»</b> демонстрирует наиболее распространённых представителей животного мира Алтая — млекопитающих и птиц. Представленные образцы древесных пород характеризуют лесное богатство края.
🏺 Алтай — регион с интересной и уникальной историей. Раздел <b>«Алтай древний»</b> знакомит с ранними этапами истории человека на Алтае, начиная с эпохи камня вплоть до эпохи Средневековья.
⛏️ XVIII столетие — начало развития горнодобывающей промышленности. В разделе постоянной экспозиции <b>«Алтай — императорская вотчина»</b> представлены основные страницы истории развития техники на рудниках и заводах.
🏪 Раздел <b>«Торговля и предпринимательство на Алтае в конце XIX – начале ХХ вв.»</b> знакомит с жизнью алтайского купечества."""

PLACE_2_DESCRIPTION = """Музей военной истории (пр. Комсомольский, 73Б).

Залы:
1️⃣ <b>«Всё для фронта. Всё для Победы»</b>

2️⃣ <b>«За нашу Советскую Родину»</b>

3️⃣ <b>«СВОи»</b>

Справки по тел.: +7 (3852) 20-51-44."""

PLACE_3_DESCRIPTION = """ул. Ползунова, 39 — выставочная площадка.

1️⃣ Выставка <b>«Одно сплошное телевидение»</b> к 70-летию ТВ в Алтайском крае. 26 февраля – 31 мая

2️⃣ Выставка <b>«Фонды+»</b> с новыми поступлениями (12 марта – 31 мая)

3️⃣ Выставка <b>«На природу со смартфоном»</b>. До 29 марта"""


TEACHER_PROGRAMS = """Мы предлагаем по предварительной записи следующие тематические экскурсии:


1️⃣ <b>«В гостях у купчихи Зубовой»</b> (6+)

2️⃣ <b>«Мастера рудных дел»</b> (6+)

3️⃣ <b>«Как жили люди в каменном веке?»</b> (6+)

4️⃣ <b>«О том, как хороша природа»</b> (6+)

5️⃣ <b>Экскурсия по выставке «Одно сплошное телевидение»</b> (12+)

6️⃣ <b>Обзорная экскурсия по Музею военной истории</b> (12+)

7️⃣ <b>«Знакомьтесь, музей!»</b> (12+)

8️⃣ <b>«Природа Алтая»</b> (12+)

9️⃣ <b>«Из глубины веков»</b> (12+)

🔟 <b>«Алтай — императорская вотчина»</b> (12+)

1️⃣1️⃣ <b>«Удивительный Фролов»</b> (12+)

1️⃣2️⃣ <b>«Торговля и предпринимательство на Алтае»</b> (12+)


📞 Справки по тел.: +7 (3852) 20-51-44"""
