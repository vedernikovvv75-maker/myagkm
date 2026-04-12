# План: YandexGPT в диалоге, запись в interactions/ai_responses и прогрева

Кратко: какой обработчик добавить, что писать в БД и как вызывать начисление баллов.

---

## 1. Обработчик «свободного» текста (вопрос к боту)

**Файл:** `handlers/ai_chat.py` (новый).

**Логика:**
- Обрабатывать только **текстовые сообщения**, которые **не совпали** с кнопками главного меню (Афиша, Планирую визит, Я школьный педагог, Анкета, В главное меню). Иначе пользователь нажал кнопку и её обрабатывают существующие роутеры.
- Варианты реализации:
  - **A)** Отдельный роутер с фильтром `F.text` и проверкой «текст не в списке кнопок»; подключить **последним**, чтобы сначала срабатывали команды и хендлеры афиши/визита/педагога/анкеты.
  - **B)** В каждом из существующих роутеров не обрабатывать «чужой» текст, тогда непойманные сообщения можно обработать одним общим Message-хендлером в конце (обработчик «всё остальное»).

**Рекомендация:** A — роутер `ai_chat_router`, фильтр по типу контента (текст) и исключение известных кнопок. Подключить в `main.py` после остальных: `dp.include_router(ai_chat_router)`.

**Шаги внутри хендлера:**
1. `get_or_create_user(tg_id, ...)` — как в start.
2. Нормализовать текст запроса (strip, обрезка по длине для сохранения в БД, например до 2000 символов).
3. Вызвать сервис YandexGPT (см. ниже): получить ответ, при этом использовать кэш `ai_responses` по хешу запроса.
4. Записать в **ai_responses**: если по `query_hash` записи ещё нет — вставить `(query_hash, query_text, response_text, created_at)`.
5. Записать в **interactions** одну запись: `user_id` (id из users), `interaction_type = 'ai_question'`, `content_id = NULL`, `metadata = {"query_hash": "..."}` при желании.
6. Вызвать **add_progress(user_id, 'ai_question')** — если в POINTS заложены баллы за вопрос к AI.
7. Ответить пользователю текстом ответа модели (и при необходимости подсказкой «Задайте ещё вопрос» или кнопкой «В главное меню»).
8. Обработка ошибок: если YandexGPT недоступен — сообщение вида «Сейчас не могу ответить, попробуйте позже» и не падать.

---

## 2. Что писать в таблицы

### interactions

| Поле | Значение |
|------|----------|
| `user_id` | `users.id` (внутренний id по tg_id) |
| `interaction_type` | `'ai_question'` для вопроса к YandexGPT; в будущем: `'announcement_click'`, `'quiz_correct'`, `'scheduled_post'` и т.д. |
| `content_id` | NULL для ai_question (или id события/квиза, если тип привязан к контенту) |
| `metadata` | JSONB, опционально: `{"query_hash": "..."}` для связи с ai_responses |

Для клика по анонсу в афише: при нажатии «подробнее» по мероприятию вызывать запись в interactions с `interaction_type = 'announcement_click'`, `content_id = event_id`, при желании в metadata — `is_near_weekend`.

### ai_responses

| Поле | Значение |
|------|----------|
| `query_hash` | Уникальный ключ (например SHA256 от нормализованного запроса), чтобы не дублировать вызовы YandexGPT |
| `query_text` | Исходный текст запроса |
| `response_text` | Ответ модели |
| `created_at` | NOW() |

Логика: перед вызовом API проверить `SELECT response_text FROM ai_responses WHERE query_hash = $1`; если есть — вернуть из кэша; если нет — вызвать YandexGPT, вставить строку, вернуть ответ.

---

## 3. Сервис прогрева (add_progress)

**Файл:** `services/progress_service.py` (новый) или `db/progress.py`.

**Константы баллов (POINTS)** — по POSTGRES_AND_LEADS_RULES, пример:

- `ai_question`: 1 или 2 (на ваш выбор)
- `quiz_correct`: 2, `quiz_wrong`: 1
- `announcement_click`: 2, `announcement_click_near_weekend`: 4
- `survey`: 5, `reminder_set`: 3, `saved_event`: 2, `booked_tour`: 4
- и т.д.

**Функция:** `add_progress(user_id: int, interaction_type: str)` или `add_progress(user_id: int, points: int)`.

- Вариант 1: `add_progress(user_id, interaction_type)` — внутри по POINTS[interaction_type] получаем баллы, затем обновляем `users`: `progress_index = LEAST(100, progress_index + points)`, пересчитываем `segment` по порогам (cold/warm/hot). Сегмент regular выставляется отдельно (после визита).
- Вариант 2: вызывающая сторона сама передаёт баллы. Удобнее для гибкости — тип взаимодействия может давать разные баллы в зависимости от context (например near_weekend).

**Обновление segment:** в config уже есть пороги (COLD_MAX, WARM_MAX). Функция в db: `update_user_progress(user_id, delta_points)` — увеличить progress_index, выставить segment по segment_from_index(progress_index). В users хранится segment (TEXT); при наличии таблицы segments — обновить segment_id по score.

**Где вызывать add_progress:**
- В новом хендлере ai_chat — после успешного ответа YandexGPT, с типом `'ai_question'`.
- В handlers/afisha.py — при переходе к карточке мероприятия (callback с event_id): запись в interactions + `add_progress(..., 'announcement_click')` или `'announcement_click_near_weekend'` в зависимости от события.
- В будущем: при ответе на квиз, при прохождении анкеты, при установке напоминания и т.д.

---

## 4. Слой БД

**Новый файл или расширение существующих:**

- **interactions:** `insert_interaction(pool, user_id, interaction_type, content_id=None, metadata=None)`.
- **ai_responses:**  
  - `get_cached_response(pool, query_hash) -> str | None`  
  - `save_response(pool, query_hash, query_text, response_text)` — INSERT с ON CONFLICT (query_hash) DO NOTHING или UPDATE.
- **users / progress:**  
  - `add_progress(pool, user_id, points)` или через отдельный модуль progress: увеличить progress_index, пересчитать segment (см. config.segment_from_index), UPDATE users SET progress_index = ..., segment = ... WHERE id = $1.

Таблицу `segments` (справочник min/max) при наличии — использовать для получения segment по баллам; при отсутствии — достаточно CHECK в users и расчёт в коде (config.COLD_MAX, WARM_MAX).

---

## 5. Интеграция YandexGPT

**Файл:** `services/yandex_gpt.py` (новый).

- Вход: текст запроса, опционально системный промпт (контекст музея).
- Выход: строка ответа.
- Зависимости: HTTP-клиент (aiohttp или requests), в .env — ключ API и идентификатор каталога/модели (см. документацию Yandex Cloud).
- В EnvExample добавить переменные, например:  
  `YANDEX_GPT_API_KEY=`, `YANDEX_FOLDER_ID=` (или как в актуальном API).

Вызов из ai_chat: сначала проверка кэша ai_responses по query_hash; при отсутствии — вызов `yandex_gpt.get_response(query_text)`, сохранение в ai_responses, возврат ответа.

---

## 6. Порядок внедрения

1. **БД:** функции `insert_interaction`, `get_cached_response`, `save_response`, `add_progress` (и при необходимости миграция для segment_id в users, если ещё нет).
2. **progress_service:** константы POINTS, вызов db.add_progress из сервиса или прямо из db.
3. **services/yandex_gpt.py:** вызов API, обработка ошибок.
4. **handlers/ai_chat.py:** роутер с фильтром «текст и не кнопка»; get_or_create_user → кэш/API → save ai_responses → insert_interaction → add_progress → ответ пользователю.
5. **main.py:** подключить ai_chat_router последним.
6. **Опционально:** в handlers/afisha.py при показе карточки мероприятия — insert_interaction(..., 'announcement_click', content_id=event_id) и add_progress с учётом is_near_weekend.

После этого сообщения для «прогрева» будут фиксироваться в interactions, ответы YandexGPT — в ai_responses, баллы — в users.progress_index и segment.
