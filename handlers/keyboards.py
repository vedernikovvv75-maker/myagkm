"""
Клавиатуры бота. При каждом переходе показывается только текущий экран (предыдущие не накапливаются).
"""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from texts import event_list_number_badge


def main_menu() -> ReplyKeyboardMarkup:
    """Главное меню: Афиша на неделю | Спланировать визит | Я школьный педагог | Я уже был / сейчас в музее."""
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text="Афиша на неделю"),
        KeyboardButton(text="Спланировать визит"),
    )
    builder.row(
        KeyboardButton(text="Я школьный педагог"),
        KeyboardButton(text="Я уже был / сейчас в музее"),
    )
    builder.adjust(1)  # по одной кнопке в ряд
    return builder.as_markup(resize_keyboard=True)


def back_to_main() -> ReplyKeyboardMarkup:
    """Одна кнопка «В главное меню»."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="В главное меню")]],
        resize_keyboard=True,
    )


def afisha_events_buttons(events: list, prefix: str = "afisha_") -> InlineKeyboardMarkup:
    """Кнопки 1️⃣…🔟, 1️⃣1️⃣… по номеру мероприятия. callback_data = prefix + str(event_id)."""
    builder = InlineKeyboardBuilder()
    for i, ev in enumerate(events):
        e = event_list_number_badge(i)
        eid = ev.get("id") if isinstance(ev, dict) else ev["id"]
        builder.button(text=e, callback_data=f"{prefix}{eid}")
    builder.adjust(2)  # по 2 в ряд
    return builder.as_markup()


def plan_visit_venues() -> InlineKeyboardMarkup:
    """Выбор площадки: 1️⃣ 2️⃣ 3️⃣ в одном ряду (названия — в тексте сообщения)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1️⃣", callback_data="plan_1"),
                InlineKeyboardButton(text="2️⃣", callback_data="plan_2"),
                InlineKeyboardButton(text="3️⃣", callback_data="plan_3"),
            ]
        ]
    )


def plan_events_buttons(events: list) -> InlineKeyboardMarkup:
    """Мероприятия на площадке для «Спланировать визит». callback_data = plan_ev_<id>."""
    return afisha_events_buttons(events, prefix="plan_ev_")


def inform_about_events_button() -> InlineKeyboardMarkup:
    """Кнопка «Информировать о мероприятиях» (подписка)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Информировать о мероприятиях", callback_data="inform_events"
                )
            ]
        ]
    )


def event_card_reminders(
    event_id: int,
    show_remind_1d: bool = True,
    show_remind_3h: bool = True,
) -> InlineKeyboardMarkup:
    """
    Кнопки карточки мероприятия (без «В главное меню» — используется reply-клавиатура).
    show_remind_1d: показывать «Напомнить за день» (если до начала > 24 ч).
    show_remind_3h: показывать «Напомнить за три часа» (если до начала > 3 ч).
    """
    builder = InlineKeyboardBuilder()
    if show_remind_1d or show_remind_3h:
        row = []
        if show_remind_1d:
            row.append(
                InlineKeyboardButton(
                    text="Напомнить за день", callback_data=f"remind_1d_{event_id}"
                )
            )
        if show_remind_3h:
            row.append(
                InlineKeyboardButton(
                    text="Напомнить за три часа", callback_data=f"remind_3h_{event_id}"
                )
            )
        builder.row(*row)
    return builder.as_markup()


def survey_button(url: str) -> InlineKeyboardMarkup | None:
    """Кнопка-ссылка на анкету. Если url пустой — None."""
    if not url or not url.startswith("http"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Я уже был / сейчас в музее", url=url)]]
    )
