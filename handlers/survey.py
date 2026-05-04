"""
Museum visitor feedback: outbound link from `SURVEY_URL` in `.env` (шаблон без URL в коде).
"""

import os

from aiogram import F, Router
from aiogram.types import Message

from handlers.keyboards import back_to_main, survey_button

router = Router(name="survey")

@router.message(F.text == "Я уже был / сейчас в музее")
async def survey_link(message: Message) -> None:
    url = (os.getenv("SURVEY_URL") or "").strip()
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
