"""
Ветка «Спланировать визит»: выбор площадки (1️⃣2️⃣3️⃣) → расписание (таблица) + описание →
при наличии мероприятий: список и карточка с напоминаниями; иначе «Информировать о мероприятиях».
"""

import logging
from datetime import date, datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from config import MONTH_GENITIVE, TIMEZONE
from db.buildings import get_opening_hours_for_building
from db.events import (
    event_start_datetime,
    format_event_address,
    get_event_by_id,
    get_events_by_building,
)
from db.reminders import get_reminder_event_titles_for_user, upsert_reminder
from db.users import get_or_create_user
from handlers.keyboards import (
    back_to_main,
    event_card_reminders,
    inform_about_events_button,
    plan_events_buttons,
    plan_visit_venues,
)
from services.yandex_gpt import get_recommendation_for_events
from texts import (
    PLACE_1_DESCRIPTION,
    PLACE_2_DESCRIPTION,
    PLACE_3_DESCRIPTION,
    event_list_number_badge,
    format_event_title_html,
    format_schedule_table,
    is_last_wednesday_of_month,
    strip_redundant_datetime_from_title,
)

router = Router(name="plan_visit")
logger = logging.getLogger(__name__)

PLACE_DESCRIPTIONS = {
    1: PLACE_1_DESCRIPTION,
    2: PLACE_2_DESCRIPTION,
    3: PLACE_3_DESCRIPTION,
}

# Порядок пн–вс для таблицы (соответствует get_opening_hours_for_building)
DAY_LABELS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def _format_event_line(ev: dict, index: int) -> str:
    """Одна строка списка (HTML): эмодзи, дата, время, название с <b>«...»</b>, возраст, адрес с новой строки."""
    e = event_list_number_badge(index)
    d = ev.get("start_date")
    date_str = f"{d.day} {MONTH_GENITIVE[d.month]}" if d else ""
    time_str = (ev.get("time_info") or "").strip() or "—"
    title_raw = ev.get("title") or ""
    addr = format_event_address(ev.get("building_id"), title_raw)
    age = (ev.get("age_rating") or "").strip() or ""
    title = strip_redundant_datetime_from_title(title_raw)
    title_html = format_event_title_html(title)
    age_part = f", {age}" if age else ""
    return f"{e} {date_str}, {time_str} {title_html}{age_part}\n({addr})"


def _format_event_card(ev: dict) -> str:
    """Карточка мероприятия (HTML): дата, время, название с <b>«...»</b>, адрес, возраст, билеты."""
    d = ev.get("start_date")
    date_str = f"{d.day} {MONTH_GENITIVE[d.month]}" if d else ""
    time_str = (ev.get("time_info") or "").strip() or "—"
    title_raw = ev.get("title") or ""
    addr = format_event_address(ev.get("building_id"), title_raw)
    age = (ev.get("age_rating") or "").strip()
    title = strip_redundant_datetime_from_title(title_raw)
    title_html = format_event_title_html(title)
    lines = [
        f"<b>{date_str}, {time_str}</b> {title_html}\n(<b>{addr}</b>){f', {age}' if age else ''}".rstrip(
            " ,"
        )
    ]
    if ev.get("ticket_url"):
        lines.append(f"🎫 Билеты: {ev['ticket_url']}")
    return "\n".join(lines)


def _build_events_summary_plan(events_list: list, max_chars: int = 800) -> str:
    """Краткое описание списка мероприятий для промпта рекомендации (площадка)."""
    parts = []
    for ev in events_list[:15]:
        d = ev.get("start_date")
        date_str = f"{d.day} {MONTH_GENITIVE[d.month]}" if d else ""
        time_str = (ev.get("time_info") or "").strip() or "—"
        title = strip_redundant_datetime_from_title(ev.get("title") or "")
        parts.append(f"{date_str}, {time_str} — {title}")
    s = "\n".join(parts)
    return s[:max_chars] + "…" if len(s) > max_chars else s


@router.message(F.text == "Спланировать визит")
async def plan_visit_start(message: Message) -> None:
    await message.answer(
        "Выберите площадку:\n\n"
        "1️⃣ Постоянные экспозиции (пр. Красноармейский, 28)\n"
        "2️⃣ Музей военной истории (пр. Комсомольский, 73Б)\n"
        "3️⃣ Выставочные залы (ул. Ползунова, 39)\n\n"
        "Выберите номер ниже 👇",
        reply_markup=plan_visit_venues(),
    )


@router.callback_query(F.data.startswith("plan_") & ~F.data.startswith("plan_ev_"))
async def plan_choose_venue(callback: CallbackQuery) -> None:
    if callback.data == "plan_1":
        building_id = 1
    elif callback.data == "plan_2":
        building_id = 2
    elif callback.data == "plan_3":
        building_id = 3
    else:
        await callback.answer()
        return
    await callback.answer()  # сразу, чтобы не сработал timeout (query is too old)

    hours = await get_opening_hours_for_building(building_id)
    rows = [dict(r) for r in hours]
    sanitary = is_last_wednesday_of_month(date.today())
    schedule_text = format_schedule_table(rows, DAY_LABELS, is_sanitary_wednesday=sanitary)
    desc = PLACE_DESCRIPTIONS.get(building_id, "")

    text = f"<b>Расписание</b>\n\n{schedule_text}\n\n{desc}"
    await callback.message.answer(text, parse_mode="HTML")

    events = await get_events_by_building(building_id)
    if not events:
        await callback.message.answer(
            "На этой площадке на текущую неделю афиши (как в разделе «Афиша на неделю») запланированных мероприятий нет.",
            reply_markup=inform_about_events_button(),
        )
        await callback.message.answer("В главное меню 👇", reply_markup=back_to_main())
    else:
        events_list = [dict(ev) for ev in events]
        user_row = await get_or_create_user(
            tg_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
        )
        user_id = user_row["id"]
        reminder_titles = await get_reminder_event_titles_for_user(user_id)
        user_context = (
            "подписан на напоминания: " + "; ".join(reminder_titles[:5])
            if reminder_titles
            else "новый посетитель"
        )
        events_summary = _build_events_summary_plan(events_list)
        recommendation = await get_recommendation_for_events(user_context, events_summary)
        if recommendation and recommendation.strip():
            await callback.message.answer(
                "Рекомендуем для вас:\n\n" + recommendation.strip(),
                parse_mode="HTML",
            )
        lines = [_format_event_line(ev, i) for i, ev in enumerate(events_list)]
        await callback.message.answer(
            "Мероприятия на площадке (текущая неделя афиши):\n\n"
            + "\n".join(lines)
            + "\n\nВыберите номер ниже 👇",
            reply_markup=plan_events_buttons(events_list),
            parse_mode="HTML",
        )
        await callback.message.answer("Или вернитесь в меню:", reply_markup=back_to_main())


@router.callback_query(F.data.startswith("plan_ev_"))
async def plan_choose_event(callback: CallbackQuery) -> None:
    eid = callback.data.replace("plan_ev_", "")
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
    await callback.message.answer(
        _format_event_card(ev_dict),
        reply_markup=event_card_reminders(event_id, show_remind_1d=show_1d, show_remind_3h=show_3h),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "inform_events")
async def inform_events_subscribe(callback: CallbackQuery) -> None:
    # Заглушка: подписка на уведомления (можно привязать к БД позже)
    await callback.answer("Спасибо! Мы сообщим о новых мероприятиях.", show_alert=True)


@router.callback_query(F.data.startswith("remind_"))
async def set_reminder(callback: CallbackQuery) -> None:
    """Запись в user_event_reminders при нажатии «Напомнить за день» / «Напомнить за три часа»."""
    parts = callback.data.split("_")
    if len(parts) < 3:
        await callback.answer()
        return
    try:
        kind = parts[1]  # 1d или 3h
        event_id = int(parts[2])
    except (IndexError, ValueError):
        await callback.answer()
        return
    remind_1d = kind == "1d"
    remind_3h = kind == "3h"
    if not (remind_1d or remind_3h):
        await callback.answer()
        return
    # Важно: сначала отвечаем на callback, чтобы Telegram убрал "часики",
    # а уже затем делаем запись в БД (она может занимать время).
    await callback.answer("Напоминание установлено.", show_alert=True)
    try:
        user_row = await get_or_create_user(
            tg_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
        )
        user_id = user_row["id"]
        await upsert_reminder(
            user_id=user_id, event_id=event_id, remind_1d=remind_1d, remind_3h=remind_3h
        )
    except Exception:
        logger.exception(
            "Failed to save reminder (tg_id=%s event_id=%s kind=%s)",
            callback.from_user.id,
            event_id,
            kind,
        )
        # Пользователю уже показали popup. Если сохранение не удалось — сообщим отдельным сообщением.
        await callback.message.answer("Не удалось сохранить напоминание. Попробуйте ещё раз позже.")


@router.callback_query(F.data == "main_menu")
async def inline_back_to_main(callback: CallbackQuery) -> None:
    from handlers.keyboards import main_menu

    await callback.message.answer("В главное меню 👇", reply_markup=main_menu())
    await callback.answer()
