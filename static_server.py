"""
HTTP-сервер для игры «Мемори»: статика из ``static/mem/``.

Маршруты: ``/mem/`` → ``index.html``; ``/mem/images.json``; ``/mem/images-data.json``;
остальное — ``add_static`` под ``/mem/``. С ботом сервер стартует из ``main.py``.
Порт: ``MEMORY_SERVER_PORT`` (8080). Отдельно: ``python static_server.py`` (``load_dotenv()``).
"""

import asyncio
import base64
import io
import logging
import os
from pathlib import Path

from aiohttp import web

try:
    from PIL import Image

    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_runner = None
_site = None

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def _list_mem_face_images_sorted(mem_images_dir: Path) -> list[Path]:
    """Лицевые картинки (не рубашка), по имени файла."""
    if not mem_images_dir.is_dir():
        return []
    paths = [
        p
        for p in mem_images_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in _IMAGE_EXTENSIONS
        and not p.name.lower().startswith("rubashka")
    ]
    paths.sort(key=lambda p: p.name)
    return paths


async def _mem_images_json(request: web.Request) -> web.Response:
    """Список имён файлов картинок из static/mem/images/ (кроме рубашки) для случайного набора в игре."""
    mem_images_dir = _STATIC_DIR / "mem" / "images"
    names = [p.name for p in _list_mem_face_images_sorted(mem_images_dir)]
    return web.json_response({"images": names})


def _resize_image_for_data_url(raw: bytes, max_size: int = 380, quality: int = 82):
    """Уменьшает изображение до max_size по длинной стороне. Возвращает (bytes, mime)."""
    if not _HAS_PIL:
        return raw, "image/jpeg"
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        w, h = img.size
        if max(w, h) <= max_size:
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=quality, optimize=True)
            return buf.getvalue(), "image/jpeg"
        ratio = max_size / max(w, h)
        new_w, new_h = int(w * ratio), int(h * ratio)
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        return raw, None


async def _mem_images_data_json(request: web.Request) -> web.Response:
    """Все лицевые картинки одним ответом в base64 data URL (уменьшенные для мобильного WebView)."""
    mem_images_dir = _STATIC_DIR / "mem" / "images"
    out = []
    mime_by_ext = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    for p in _list_mem_face_images_sorted(mem_images_dir):
        try:
            raw = p.read_bytes()
            small, mime = _resize_image_for_data_url(raw)
            if mime is None:
                mime = mime_by_ext.get(p.suffix.lower(), "image/jpeg")
            b64 = base64.b64encode(small).decode("ascii")
            out.append({"name": p.name, "data": "data:" + mime + ";base64," + b64})
        except Exception as e:
            logger.warning("Не удалось прочитать %s: %s", p.name, e)
    return web.json_response({"images": out})


async def _redirect_mem_root(request: web.Request) -> web.StreamResponse:
    """Редирект /mem/ и /mem -> /mem/index.html."""
    raise web.HTTPFound("/mem/index.html")


async def _options_handler(request: web.Request) -> web.StreamResponse:
    """OPTIONS (CORS preflight): 200."""
    return web.Response(status=200, headers={"Allow": "GET, HEAD, OPTIONS"})


async def start_static_server(port: int = 8080, host: str = "0.0.0.0") -> bool:
    """
    Запускает раздачу игры Мемори по пути /mem.
    Если порт занят, пробует port+1 … port+5.
    Возвращает True, если сервер запущен, False при ошибке.
    """
    global _runner, _site
    mem_dir = _STATIC_DIR / "mem"
    if not mem_dir.is_dir():
        logger.warning("Папка static/mem/ не найдена, раздача игры отключена.")
        return False
    app = web.Application()
    app.router.add_route("OPTIONS", "/mem/", _options_handler)
    app.router.add_route("OPTIONS", "/mem", _options_handler)
    app.router.add_route("OPTIONS", "/mem/index.html", _options_handler)
    app.router.add_get("/mem/", _redirect_mem_root)
    app.router.add_get("/mem", _redirect_mem_root)
    app.router.add_get("/mem/images.json", _mem_images_json)
    app.router.add_get("/mem/images-data.json", _mem_images_data_json)
    app.router.add_static("/mem/", mem_dir, name="mem_static")
    runner = web.AppRunner(app)
    await runner.setup()
    for attempt in range(6):
        try_port = port + attempt
        try:
            site = web.TCPSite(runner, host, try_port)
            await site.start()
        except OSError as e:
            in_use = getattr(e, "winerror", None) == 10048 or getattr(e, "errno", None) == 98
            if in_use and attempt < 5:
                logger.warning("Порт %s занят, пробуем %s…", try_port, try_port + 1)
                continue
            logger.warning("Не удалось запустить сервер статики на порту %s: %s", try_port, e)
            await runner.cleanup()
            return False
        _runner = runner
        _site = site
        if try_port != port:
            logger.info(
                "Игра Мемори (mem): http://%s:%s/mem/ (порт %s был занят)", host, try_port, port
            )
        else:
            logger.info("Игра Мемори: http://%s:%s/mem/", host, try_port)
        return True
    await runner.cleanup()
    return False


async def stop_static_server():
    """Останавливает сервер статики при завершении бота."""
    global _runner, _site
    if _runner is not None:
        await _runner.cleanup()
        _runner = None
        _site = None
        logger.info("Сервер статики (mem) остановлен.")


async def _standalone_main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    port = int(os.getenv("MEMORY_SERVER_PORT", "8080"))
    if not await start_static_server(port=port):
        raise SystemExit(1)
    try:
        await asyncio.sleep(float("inf"))
    except asyncio.CancelledError:
        pass
    finally:
        await stop_static_server()


if __name__ == "__main__":
    try:
        asyncio.run(_standalone_main())
    except KeyboardInterrupt:
        pass
