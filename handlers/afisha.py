"""
Ветка «Афиша на неделю»: список с эмодзи → выбор по кнопке → карточка + билеты → «В главное меню».
"""

from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from config import MONTH_GENITIVE, TIMEZONE
from db.events import (
    event_start_datetime,
    format_event_address,
    get_event_by_id,
    get_events_for_week,
)
from db.reminders import get_reminder_event_titles_for_user
from db.users import get_or_create_user
from handlers.keyboards import afisha_events_buttons, back_to_main, event_card_reminders
from services.yandex_gpt import get_recommendation_for_events
from texts import (
    event_list_number_badge,
    format_event_title_html,
    strip_redundant_datetime_from_title,
)

router = Router(name="afisha")


def _event_date_str(ev: dict) -> str:
    d = ev.get("start_date")
    return f"{d.day} {MONTH_GENITIVE[d.month]}" if d else ""


def _event_time_str(ev: dict) -> str:
    return (ev.get("time_info") or "").strip() or "—"


def _event_title_stripped(ev: dict) -> str:
    return strip_redundant_datetime_from_title(ev.get("title") or "")


def _format_event_line(ev: dict, index: int) -> str:
    """Одна строка списка (HTML): эмодзи, дата, время, название с <b>«...»</b>, возраст, адрес с новой строки."""
    e = event_list_number_badge(index)
    date_str = _event_date_str(ev)
    time_str = _event_time_str(ev)
    title_raw = ev.get("title") or ""
    addr = format_event_address(ev.get("building_id"), title_raw)
    age = (ev.get("age_rating") or "").strip() or ""
    title_html = format_event_title_html(_event_title_stripped(ev))
    age_part = f", {age}" if age else ""
    return f"{e} {date_str}, {time_str} {title_html}{age_part}\n({addr})"


def _format_event_card(ev: dict) -> str:
    """Карточка мероприятия (HTML): дата, время, название с <b>«...»</b>, адрес, возраст, билеты."""
    date_str = _event_date_str(ev)
    time_str = _event_time_str(ev)
    title_raw = ev.get("title") or ""
    addr = format_event_address(ev.get("building_id"), title_raw)
    age = (ev.get("age_rating") or "").strip()
    title_html = format_event_title_html(_event_title_stripped(ev))
    lines = [
        f"<b>{date_str}, {time_str}</b> {title_html}\n(<b>{addr}</b>){f', {age}' if age else ''}".rstrip(
            " ,"
        )
    ]
    if ev.get("ticket_url"):
        lines.append(f"🎫 Билеты: {ev['ticket_url']}")
    return "\n".join(lines)


def _build_events_summary(events_list: list, max_chars: int = 800) -> str:
    """Краткое описание списка мероприятий для промпта рекомендации."""
    parts = []
    for ev in events_list[:15]:
        parts.append(f"{_event_date_str(ev)}, {_event_time_str(ev)} — {_event_title_stripped(ev)}")
    s = "\n".join(parts)
    return s[:max_chars] + "…" if len(s) > max_chars else s


@router.message(F.text == "Афиша на неделю")
async def afisha_week(message: Message) -> None:
    events = await get_events_for_week()
    if not events:
        await message.answer(
            "На эту неделю мероприятий пока нет. Загляните позже или выберите «Спланировать визит».",
            reply_markup=back_to_main(),
        )
        return
    events_list = [dict(ev) for ev in events]

    user_row = await get_or_create_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    user_id = user_row["id"]
    reminder_titles = await get_reminder_event_titles_for_user(user_id)
    user_context = (
        "подписан на напоминания: " + "; ".join(reminder_titles[:5])
        if reminder_titles
        else "новый посетитель"
    )
    events_summary = _build_events_summary(events_list)
    recommendation = await get_recommendation_for_events(user_context, events_summary)
    if recommendation and recommendation.strip():
        await message.answer(
            "Рекомендуем для вас:\n\n" + recommendation.strip(),
            parse_mode="HTML",
        )

    lines = [_format_event_line(ev, i) for i, ev in enumerate(events_list)]
    text = "Афиша на неделю:\n\n" + "\n\n".join(lines) + "\n\nВыберите номер ниже 👇"
    await message.answer(
        text,
        reply_markup=afisha_events_buttons(events_list),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("afisha_"))
async def afisha_choose_event(callback: CallbackQuery) -> None:
    eid = callback.data.replace("afisha_", "")
    try:
        event_id = int(eid)
    except ValueError:
        await callback.answer()
        return
    await callback.answer()  # отвечаем сразу, чтобы не сработал timeout (query is too old)
    ev = await get_event_by_id(event_id)
    if not ev:
        await callback.message.answer("Мероприятие не найдено.")
        return
    ev_dict = dict(ev)
    start_dt = event_start_datetime(ev_dict)
    now = datetime.now(TIMEZONE)
    show_1d = False
    show_3h = False
    if start_dt:
        delta = start_dt - now
        show_1d = delta >= timedelta(hours=24)
        show_3h = delta >= timedelta(hours=3)
    card_text = "Выбрано мероприятие:\n\n" + _format_event_card(ev_dict)
    await callback.message.answer(
        card_text,
        reply_markup=event_card_reminders(event_id, show_remind_1d=show_1d, show_remind_3h=show_3h),
        parse_mode="HTML",
    )
