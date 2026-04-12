from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import CommandStart, Command

from texts import get_welcome_greeting, get_welcome_body, get_consent_notice, get_pers_text
from handlers.keyboards import main_menu
from db.users import get_or_create_user

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await get_or_create_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
    )
    first_name = (message.from_user.first_name or "").strip()
    await message.answer(get_welcome_greeting(first_name), parse_mode="HTML")
    await message.answer(
        get_welcome_body(),
        reply_markup=main_menu(),
        parse_mode="HTML",
    )
    await message.answer(get_consent_notice(), parse_mode="HTML")


@router.message(Command("pers"))
async def cmd_pers(message: Message) -> None:
    """Команда /pers — информация о защите персональных данных."""
    await message.answer(get_pers_text(), parse_mode="HTML")


@router.message(F.text == "В главное меню")
async def back_to_main(message: Message) -> None:
    await message.answer("В главное меню 👇", reply_markup=main_menu(), parse_mode="HTML")
