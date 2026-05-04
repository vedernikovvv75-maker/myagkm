# Конфигурация бота АГКМ. Использовать load_dotenv() при старте приложения.
import os
from datetime import timedelta, timezone

# Часовой пояс музея (+7, Asia/Barnaul). На Windows без tzdata используем фиксированный offset.
try:
    from zoneinfo import ZoneInfo

    _tz_name = os.getenv("TZ", "Asia/Barnaul")
    TIMEZONE = ZoneInfo(_tz_name)
except Exception:
    TIMEZONE = timezone(timedelta(hours=7))

# Скрытие мероприятия из афиши за N часов до начала
EVENT_HIDE_HOURS_BEFORE_START = 1.0

# Адреса зданий (id совпадает с seed_buildings_schedule)
BUILDING_ADDRESSES = {
    1: "пр. Красноармейский, 28",
    2: "пр. Комсомольский, 73Б",
    3: "ул. Ползунова, 39",
}

# Дни недели для приветствия (родительный падеж: «в понедельник»)
WEEKDAY_GENITIVE = [
    "воскресенье",
    "понедельник",
    "вторник",
    "среду",
    "четверг",
    "пятницу",
    "субботу",
]
# Именительный: понедельник, вторник, ...
WEEKDAY_NOMINATIVE = [
    "воскресенье",
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
]

# Месяцы в родительном падеже (1-based)
MONTH_GENITIVE = [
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
