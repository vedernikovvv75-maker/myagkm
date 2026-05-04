"""
Yandex GPT completion client (aiohttp): intent/snippet helpers for the fallback handler.

Env: ``YANDEX_GPT_API_KEY``, ``YANDEX_GPT_FOLDER_ID`` (filled after ``load_dotenv()`` in ``main.py``).

Вызов REST API Яндекс Foundation Models для ответов бота-помощника музея.
"""

import json
import logging
import os
import re

import aiohttp

logger = logging.getLogger(__name__)

COMPLETION_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
DEFAULT_MODEL = "yandexgpt"
MAX_TOKENS = 1500
TEMPERATURE = 0.6

# Системный промпт: бот музея, короткие ответы
SYSTEM_PROMPT = (
    "Ты — голосовой помощник бота Алтайского государственного краеведческого музея (АГКМ). "
    "Отвечай кратко и по делу. Если вопрос не про музей — вежливо предложи использовать кнопки меню "
    "или задать вопрос о музее, экспозициях, режиме работы, мероприятиях."
)

# Инструкция CTA для fallback-ответов
CTA_INSTRUCTION = (
    " После ответа на вопрос, если уместно, в одном предложении предложи действие: "
    "подписаться на напоминание о мероприятии, перейти в «Спланировать визит», посмотреть афишу."
)

VALID_INTENTS = frozenset(
    {
        "question_schedule",
        "question_exhibition",
        "want_booking",
        "complaint",
        "chitchat",
        "other",
    }
)

INTENT_PROMPT = """Определи намерение пользователя по сообщению.
Варианты: question_schedule, question_exhibition, want_booking, complaint, chitchat, other.
Ответь только одним словом из списка."""

INTERESTS_PROMPT = """Из сообщения извлеки: темы интереса (история, природа, дети, мероприятия, экскурсии — только из этого списка или пусто), ориентировочную дату визита (если упомянута), тип визита (семья, школа, один — или null).
Ответь строго в формате JSON, без комментариев: {"topics": [], "visit_date": null, "visit_type": null}."""


async def _completion_request(
    system_text: str, user_text: str, max_tokens: int = MAX_TOKENS
) -> str | None:
    """Общий запрос к YandexGPT completion API. Возвращает текст ответа или None."""
    api_key = (os.getenv("YANDEX_GPT_API_KEY") or "").strip()
    folder_id = (os.getenv("YANDEX_GPT_FOLDER_ID") or "").strip()
    if not api_key or not folder_id:
        logger.debug("YandexGPT: YANDEX_GPT_API_KEY или YANDEX_GPT_FOLDER_ID не заданы")
        return None

    model_uri = f"gpt://{folder_id}/{DEFAULT_MODEL}/latest"
    payload = {
        "modelUri": model_uri,
        "completionOptions": {
            "stream": False,
            "temperature": TEMPERATURE,
            "maxTokens": max_tokens,
        },
        "messages": [
            {"role": "system", "text": system_text},
            {"role": "user", "text": user_text},
        ],
    }
    headers = {
        "Authorization": f"Api-Key {api_key}",
        "x-folder-id": folder_id,
        "Content-Type": "application/json",
    }
    timeout = aiohttp.ClientTimeout(total=60)

    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(COMPLETION_URL, json=payload, headers=headers) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    logger.warning("YandexGPT API error %s: %s", resp.status, text[:500])
                    return None
                data = await resp.json()
    except Exception as e:
        logger.exception("YandexGPT request failed: %s", e)
        return None

    try:
        result = data.get("result") or {}
        alternatives = result.get("alternatives") or []
        if not alternatives:
            return None
        msg = alternatives[0].get("message") or {}
        return (msg.get("text") or "").strip()
    except (KeyError, TypeError):
        return None


async def get_completion(user_text: str, context_for_system: str | None = None) -> str | None:
    """
    Отправляет запрос в YandexGPT, возвращает текст ответа или None при ошибке/отсутствии ключей.
    Если передан context_for_system, он добавляется в системный промпт (контекст лида + инструкция CTA).
    """
    system = SYSTEM_PROMPT
    if context_for_system:
        system += "\n\nКонтекст по пользователю: " + context_for_system
        system += CTA_INSTRUCTION
    return await _completion_request(system, user_text)


async def get_intent(user_text: str) -> str | None:
    """Определяет намерение пользователя. Возвращает код из VALID_INTENTS или other/None."""
    reply = await _completion_request(INTENT_PROMPT, user_text, max_tokens=50)
    if not reply:
        return None
    word = reply.strip().lower().split()[0] if reply.strip() else ""
    # убрать пунктуацию в конце
    word = re.sub(r"[.,;:!?]+$", "", word)
    return word if word in VALID_INTENTS else "other"


async def get_interests_from_text(user_text: str) -> dict | None:
    """Извлекает из текста интересы (topics, visit_date, visit_type). Возвращает dict или None."""
    reply = await _completion_request(INTERESTS_PROMPT, user_text, max_tokens=300)
    if not reply:
        return None
    reply = reply.strip()
    # попытка извлечь JSON из ответа (модель может обернуть в markdown)
    m = re.search(r"\{[^{}]*\}", reply)
    if m:
        reply = m.group(0)
    try:
        data = json.loads(reply)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return None


async def get_recommendation_for_events(user_context: str, events_summary: str) -> str | None:
    """Персональная рекомендация 1–2 мероприятий из списка по контексту пользователя."""
    system_rec = "Ты помощник музея АГКМ. Дай короткую персональную рекомендацию по мероприятиям."
    user_msg = (
        f"Пользователь: {user_context}\n\n"
        f"Список мероприятий:\n{events_summary}\n\n"
        "Напиши одно-два предложения, рекомендующих 1–2 мероприятия из списка с учётом интересов. "
        "Без лишних слов, только рекомендация."
    )
    return await _completion_request(system_rec, user_msg, max_tokens=400)


async def generate_broadcast_text(
    segment: str, event_title: str, event_description: str = ""
) -> str | None:
    """Генерирует короткий текст рассылки по сегменту и мероприятию (для скриптов/scheduled_posts)."""
    user_msg = (
        f"Напиши одно-два предложения для рассылки в Telegram о мероприятии музея АГКМ.\n"
        f"Название: {event_title}\n"
        f"Описание: {event_description or '—'}\n"
        f"Сегмент получателей: {segment}. Тон: тёплый, без навязчивости. Только текст поста."
    )
    return await _completion_request(SYSTEM_PROMPT, user_msg, max_tokens=300)
