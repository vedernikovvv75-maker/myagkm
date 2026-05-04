"""
Museum Telegram bot: async polling, PostgreSQL pool, static game server, aiogram routers.

Application entry: load_dotenv(); init asyncpg; start HTTP for /mem/ (Memori); register
handlers (afisha, visit planning, teacher flows, survey link, YandexGPT fallback); recover
from Telegram network errors using optional TELEGRAM_PROXY.

Перед запуском: EnvExample → .env (BOT_TOKEN, DATABASE_URL). Если api.telegram.org
недоступен — задайте TELEGRAM_PROXY в .env (VPN/прокси).
"""

import asyncio
import logging
import os

from dotenv import load_dotenv

load_dotenv()

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import ExceptionTypeFilter
from aiogram.types import ErrorEvent

from db.pool import close_pool, init_pool
from handlers import (
    afisha_router,
    fallback_router,
    plan_visit_router,
    start_router,
    survey_router,
    teacher_router,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    from aiohttp_socks import ProxyConnectionError as AiohttpProxyError
except ImportError:
    AiohttpProxyError = None


def _proxy_hint_log(prefix: str, exc: BaseException | None = None) -> None:
    proxy_val = os.getenv("TELEGRAM_PROXY", "").strip()
    extra = f" Детали: {exc}" if exc else ""
    logger.error(
        "%sНет стабильного доступа к api.telegram.org.%s "
        "Из РФ обычно нужен VPN и в .env: TELEGRAM_PROXY=socks5://127.0.0.1:PORT "
        "(или http://127.0.0.1:PORT). Установите: pip install aiohttp-socks. "
        "Сейчас TELEGRAM_PROXY %s.",
        prefix,
        extra,
        "задан" if proxy_val else "не задан",
    )


async def _verify_telegram_api(bot: Bot) -> None:
    """Один запрос к API до polling — падаем сразу с понятной ошибкой, если сеть режет Telegram."""
    try:
        me = await bot.get_me()
        logger.info("Связь с Telegram API OK, бот: @%s", me.username or me.id)
    except TelegramNetworkError as e:
        _proxy_hint_log("", e)
        await bot.session.close()
        raise SystemExit(
            "Не удаётся подключиться к api.telegram.org. "
            "Задайте TELEGRAM_PROXY в .env и перезапустите бота."
        ) from e


async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN not set. Fill .env from EnvExample.")

    await init_pool()
    memory_port = int(os.getenv("MEMORY_SERVER_PORT", "8080"))
    try:
        from static_server import start_static_server

        await start_static_server(port=memory_port)
    except Exception as e:
        logger.warning("Сервер игры Мемори не запущен: %s", e)
    proxy = os.getenv("TELEGRAM_PROXY", "").strip() or None
    # Таймаут запросов к API (сек); при нестабильной сети можно увеличить
    request_timeout = float(os.getenv("TELEGRAM_REQUEST_TIMEOUT", "90"))
    session = (
        AiohttpSession(proxy=proxy, timeout=request_timeout)
        if proxy
        else AiohttpSession(timeout=request_timeout)
    )
    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )
    dp = Dispatcher()

    @dp.errors(ExceptionTypeFilter(TelegramNetworkError))
    async def _on_telegram_network_error(event: ErrorEvent) -> bool:
        """При сбое сети в answer() не ронять процесс; в лог — подсказка про прокси."""
        _proxy_hint_log("[апдейт] ", event.exception)
        return True

    dp.include_router(start_router)
    dp.include_router(afisha_router)
    dp.include_router(plan_visit_router)
    dp.include_router(teacher_router)
    dp.include_router(survey_router)
    dp.include_router(fallback_router)  # последним: любой необработанный текст → YandexGPT

    reconnect_delay = float(os.getenv("BOT_RECONNECT_DELAY", "10"))
    try:
        while True:
            try:
                logger.info("Bot starting...")
                await _verify_telegram_api(bot)
                await dp.start_polling(bot)
            except (asyncio.CancelledError, KeyboardInterrupt):
                logger.info("Bot stopped.")
                break
            except TelegramNetworkError as e:
                msg = str(e).lower()
                is_timeout = "timeout" in msg or "ssl handshake" in msg
                is_conn = (
                    "cannot connect" in msg
                    or "1236" in msg
                    or "clientconnector" in msg
                    or "connection" in msg
                )
                is_disconnect = "server disconnected" in msg or "disconnected" in msg
                if is_disconnect and not is_timeout and not is_conn:
                    logger.warning(
                        "Соединение с Telegram оборвалось. Переподключение через %.0f сек...",
                        reconnect_delay,
                    )
                    await asyncio.sleep(reconnect_delay)
                    continue
                if is_timeout or is_conn:
                    _proxy_hint_log("", e)
                    # Важно: не убиваем процесс. На нестабильных сетях (особенно с Tor/VPN)
                    # единичные сетевые сбои могут случаться часто — лучше подождать и повторить.
                    await close_pool()
                    await asyncio.sleep(reconnect_delay)
                    continue
                logger.warning(
                    "Ошибка сети Telegram: %s. Переподключение через %.0f сек...",
                    e,
                    reconnect_delay,
                )
                await asyncio.sleep(reconnect_delay)
                continue
            except Exception as e:
                err = e
                while err and not (AiohttpProxyError and isinstance(err, AiohttpProxyError)):
                    err = getattr(err, "__cause__", None)
                if err:
                    proxy_val = os.getenv("TELEGRAM_PROXY", "").strip()
                    logger.error(
                        "Прокси недоступен (%s). Очистите TELEGRAM_PROXY в .env или "
                        "запустите прокси.",
                        proxy_val or "не задан",
                    )
                    await close_pool()
                    await bot.session.close()
                    raise SystemExit(
                        "Не удалось подключиться к прокси. Закомментируйте или удалите "
                        "TELEGRAM_PROXY в .env для работы без прокси."
                    ) from e
                raise
            else:
                break
    finally:
        from static_server import stop_static_server

        await stop_static_server()
        await close_pool()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
