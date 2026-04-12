"""Ветка «Я уже был / сейчас в музее»: внешняя ссылка на анкету."""
import os
from aiogram import Router, F
from aiogram.types import Message

from handlers.keyboards import survey_button, back_to_main

router = Router(name="survey")

# Анкета Минкультуры (можно переопределить через SURVEY_URL в .env)
SURVEY_URL_DEFAULT = "https://forms.mkrf.ru/e/2579/xTPLeBU7/?ap_orgcode=111006"


@router.message(F.text == "Я уже был / сейчас в музее")
async def survey_link(message: Message) -> None:
    url = (os.getenv("SURVEY_URL") or "").strip() or SURVEY_URL_DEFAULT
    if url:
        await message.answer(
            "Поделитесь впечатлениями — пройдите короткую анкету:",
            reply_markup=survey_button(url),
        )
    else:
        await message.answer(
            "Анкета пока в подготовке. Следите за обновлениями бота!",
            reply_markup=back_to_main(),
        )
