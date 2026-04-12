# Схема: как YandexGPT обрабатывает лидов

Визуализация в стиле досок — колонки = этапы, карточки = шаги. Код: `handlers/fallback.py`, `services/yandex_gpt.py`, `db/interactions.py`.

---

## Доска: путь сообщения лида

```
┌─────────────────┐    ┌─────────────────────────┐    ┌──────────────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  1. ВХОД        │ →  │  2. ЛИД В БД            │ →  │  3. КОНТЕКСТ + ИНТЕНТ     │ →  │  4. YANDEX GPT   │ →  │  5. ОТВЕТ + ЛОГ  │
└─────────────────┘    └─────────────────────────┘    └──────────────────────────┘    └─────────────────┘    └─────────────────┘
```

---

### Колонка 1 — ВХОД

| Карточка | Описание |
|----------|----------|
| **Текст от пользователя** | Любое текстовое сообщение в боте (не команда, не callback). |
| **Роутер** | `fallback_router` подключён **последним** в `main.py` → сюда попадает только то, что не обработали Афиша, Планирую визит, Педагог, Анкета. |
| **Условие** | `F.text` — только непустой текст после strip. |

---

### Колонка 2 — ЛИД В БД

| Карточка | Описание |
|----------|----------|
| **get_user_by_tg_id(tg_id)** | Ищем пользователя по Telegram ID. |
| **Если нет** | `get_or_create_user(tg_id, username, first_name)` → создаём лида, потом снова получаем `user_row`. |
| **Если user_row всё ещё нет** | Идём сразу в **YandexGPT без контекста** (просто `get_completion(text)`), отвечаем, выходим — в interactions не пишем (нет user_id). |
| **Если есть** | Берём `user_id`, `segment`, запрашиваем напоминания → переходим в колонку 3. |

---

### Колонка 3 — КОНТЕКСТ + ИНТЕНТ + ИНТЕРЕСЫ

| Карточка | Описание |
|----------|----------|
| **Контекст для системы** | `_build_context_for_system(segment, reminder_titles)` → строка вида: «сегмент cold. подписан на напоминания: Лекция; Выставка.» |
| **Intent** | `get_intent(text)` — один вызов YandexGPT с промптом «определи намерение» → одно слово: `question_schedule`, `question_exhibition`, `want_booking`, `complaint`, `chitchat`, `other`. |
| **log_interaction(user_id, intent \| "other", metadata={raw_text})** | Пишем в `interactions` тип намерения. |
| **Интересы** | `get_interests_from_text(text)` — ещё один вызов YandexGPT → JSON `{topics, visit_date, visit_type}`. |
| **log_interaction(user_id, "interests_extracted", metadata=interests)** | Если интересы извлечены — вторая запись в `interactions`. |

---

### Колонка 4 — YANDEX GPT (ответ пользователю)

| Карточка | Описание |
|----------|----------|
| **get_completion(text, context_for_system=context_str)** | Основной запрос: системный промпт = бот музея + контекст лида (сегмент, напоминания) + CTA-инструкция. |
| **Внутри** | `_completion_request(system, user_text)` → POST в `llm.api.cloud.yandex.net`, модель из env (например yandexgpt / yandexgpt-lite). |
| **Ключи** | `YANDEX_GPT_API_KEY`, `YANDEX_GPT_FOLDER_ID` — если нет, возвращается `None`. |
| **Результат** | Текст ответа или `None` (ошибка / нет ключей). |

---

### Колонка 5 — ОТВЕТ И ЛОГИРОВАНИЕ

| Карточка | Описание |
|----------|----------|
| **Если reply есть** | Обрезка до 4096 символов для Telegram, затем `log_interaction(user_id, "gpt_reply_shown", metadata={length})`, потом `message.answer(reply, main_menu())`. |
| **Если reply нет** | `message.answer(FALLBACK_REPLY, main_menu())` — «Я понимаю только кнопки меню…» без записи gpt_reply_shown. |

---

## Сводная схема вызовов YandexGPT по одному сообщению лида

Для **одного** входящего текста от известного лида возможны **до 3 запросов** к API:

```
                    текст пользователя
                           │
           ┌───────────────┼───────────────┐
           ▼               ▼               ▼
    get_intent()   get_interests_from_text()   get_completion()
    (intent)       (topics, visit_date,       (ответ с контекстом
                   visit_type)                 лида + CTA)
           │               │               │
           ▼               ▼               ▼
    log_interaction   log_interaction   log_interaction
    (intent)          (interests_       (gpt_reply_shown)
                       extracted)
```

Порядок в коде: сначала intent → interests → completion; логирование — после каждого шага.

---

## Где ещё используется YandexGPT (не fallback)

| Место | Функция | Назначение |
|-------|---------|------------|
| **plan_visit / afisha** | `get_recommendation_for_events(user_context, events_summary)` | Персональная рекомендация 1–2 мероприятий из списка по контексту пользователя. |
| **Рассылки (скрипты)** | `generate_broadcast_text(segment, event_title, event_description)` | Короткий текст поста для рассылки по сегменту и мероприятию. |

---

## Таблицы БД, задействованные в потоке

| Таблица | Роль |
|---------|------|
| **users** | Лид: tg_id, segment, id для связей. |
| **interactions** | События: intent, interests_extracted, gpt_reply_shown (и др. типы в других хендлерах). |
| **reminders** (через get_reminder_event_titles_for_user) | Названия событий для напоминаний → попадают в контекст системного промпта. |

Кэш **ai_responses** (по query_hash) в текущей реализации fallback **не используется** — каждый запрос идёт в API; при желании кэш можно добавить по плану из `YANDEXGPT_AND_PROGRESS_PLAN.md`.
