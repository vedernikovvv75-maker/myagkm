"""Ветка «Я школьный педагог»: список программ + телефон, кнопка «В главное меню»."""

from aiogram import F, Router
from aiogram.types import Message

from handlers.keyboards import back_to_main
from texts import TEACHER_PROGRAMS

router = Router(name="teacher")


@router.message(F.text == "Я школьный педагог")
async def teacher_programs(message: Message) -> None:
    await message.answer(
        TEACHER_PROGRAMS,
        reply_markup=back_to_main(),
    )
