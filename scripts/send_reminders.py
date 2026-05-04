"""
Отправка напоминаний о мероприятиях: выборка из user_event_reminders с попаданием в окно
«за день» (22–26 ч до начала) или «за 3 часа» (2–4 ч до начала), отправка в Telegram и сброс флага.
Запуск: python scripts/send_reminders.py
Рекомендуется cron каждые 10–15 мин, например: */15 * * * * cd /opt/myagkm-bot && .venv/bin/python scripts/send_reminders.py
Требуется: .env с BOT_TOKEN, DATABASE_URL.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode

from db.pool import close_pool, init_pool
from db.reminders import (
    format_reminder_message,
    get_due_reminders,
    mark_reminder_sent,
)


async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    database_url = os.getenv("DATABASE_URL")
    if not token or not database_url:
        print("BOT_TOKEN и DATABASE_URL должны быть заданы в .env")
        return

    await init_pool()
    proxy = os.getenv("TELEGRAM_PROXY", "").strip() or None
    session = AiohttpSession(proxy=proxy, timeout=30) if proxy else AiohttpSession(timeout=30)
    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )

    try:
        due = await get_due_reminders()
        sent = 0
        for item in due:
            msg_1d = (
                format_reminder_message(
                    item["title"],
                    item["start_date"],
                    item["time_info"],
                    item["building_id"],
                    "1d",
                )
                if item["send_1d"]
                else None
            )
            msg_3h = (
                format_reminder_message(
                    item["title"],
                    item["start_date"],
                    item["time_info"],
                    item["building_id"],
                    "3h",
                )
                if item["send_3h"]
                else None
            )
            try:
                if msg_1d:
                    await bot.send_message(chat_id=item["tg_id"], text=msg_1d)
                    await mark_reminder_sent(item["id"], sent_1d=True)
                    sent += 1
                if msg_3h:
                    await bot.send_message(chat_id=item["tg_id"], text=msg_3h)
                    await mark_reminder_sent(item["id"], sent_3h=True)
                    sent += 1
            except Exception as e:
                print(f"Ошибка отправки tg_id={item['tg_id']} reminder_id={item['id']}: {e}")
        if sent:
            print(f"Отправлено напоминаний: {sent}")
    finally:
        await bot.session.close()
        await close_pool()


if __name__ == "__main__":
    asyncio.run(main())
