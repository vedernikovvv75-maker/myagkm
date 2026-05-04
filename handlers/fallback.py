"""Обработка произвольного текста: ответ через YandexGPT или подсказка использовать меню."""

from aiogram import F, Router
from aiogram.types import Message

from db.interactions import log_interaction
from db.reminders import get_reminder_event_titles_for_user
from db.users import get_or_create_user, get_user_by_tg_id
from handlers.keyboards import main_menu
from services.yandex_gpt import get_completion, get_intent, get_interests_from_text

router = Router(name="fallback")

# Сообщение, если YandexGPT недоступен или ключи не заданы
FALLBACK_REPLY = (
    "Я понимаю только кнопки меню. Выберите раздел ниже — там афиша, планирование визита, "
    "программы для педагогов и анкета."
)


def _truncate_for_telegram(text: str, max_len: int = 4096) -> str:
    """Telegram лимит на одно сообщение."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def _build_context_for_system(segment: str, reminder_titles: list) -> str:
    """Собирает строку контекста лида для системного промпта."""
    parts = [f"сегмент {segment}"]
    if reminder_titles:
        titles_str = "; ".join(reminder_titles[:5])  # не более 5
        parts.append(f"подписан на напоминания: {titles_str}")
    return ". ".join(parts) + "."


@router.message(F.text)
async def on_any_text(message: Message) -> None:
    """Реагирует на любой текст: контекст лида, intent/interests логирование, ответ YandexGPT с CTA."""
    text = (message.text or "").strip()
    if not text:
        return

    tg_id = message.from_user.id
    user_row = await get_user_by_tg_id(tg_id)
    if not user_row:
        await get_or_create_user(
            tg_id=tg_id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
        )
        user_row = await get_user_by_tg_id(tg_id)
    if not user_row:
        reply = await get_completion(text)
        if reply:
            reply = _truncate_for_telegram(reply)
            await message.answer(reply, reply_markup=main_menu(), parse_mode="HTML")
        else:
            await message.answer(FALLBACK_REPLY, reply_markup=main_menu())
        return

    user_id = user_row["id"]
    segment = user_row.get("segment") or "cold"
    reminder_titles = await get_reminder_event_titles_for_user(user_id)
    context_str = _build_context_for_system(segment, reminder_titles)

    intent = await get_intent(text)
    await log_interaction(
        user_id,
        intent if intent else "other",
        metadata={"raw_text": text[:200]},
    )

    interests = await get_interests_from_text(text)
    if interests:
        await log_interaction(user_id, "interests_extracted", metadata=interests)

    reply = await get_completion(text, context_for_system=context_str)
    if reply:
        reply = _truncate_for_telegram(reply)
        await log_interaction(user_id, "gpt_reply_shown", metadata={"length": len(reply)})
        await message.answer(reply, reply_markup=main_menu(), parse_mode="HTML")
    else:
        await message.answer(FALLBACK_REPLY, reply_markup=main_menu())
