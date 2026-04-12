# Правила PostgreSQL и персонализация лидов

Документ описывает правила формирования схемы и миграций PostgreSQL в проекте, а также модель и персонализацию лидов (пользователей бота): сегменты, прогрева, подбор контента и рассылки.

---

## 1. Правила формирования PostgreSQL

### 1.1 Именование

- **Таблицы и колонки** — в `snake_case`.
- **Первичный ключ** — колонка `id` (BIGSERIAL или BIGINT).
- **Внешние ключи** — суффикс `_id` или по смыслу: `user_id`, `segment_id`, `content_id`, `scheduled_post_id` и т.д.

### 1.2 Типы данных

| Назначение        | Тип PostgreSQL   |
|-------------------|-------------------|
| Идентификаторы    | BIGINT, BIGSERIAL |
| Счётчики, порядок | INTEGER, SMALLINT |
| Текст             | TEXT              |
| Даты и время      | DATE, TIMESTAMP, TIME |
| Флаги             | BOOLEAN           |
| Списки, массивы   | TEXT[], JSONB     |

**Кодировка клиента:** UTF-8. Задаётся при подключении в `scripts/init_schema.py`: `server_settings={"client_encoding": "UTF8"}`.

### 1.3 Целостность

- **Внешние ключи:** всегда с явным `ON DELETE` — `CASCADE` (удаление родителя удаляет дочерние записи) или `SET NULL` (обнуление ссылки).
- **Ограничения значений:** для enum-подобных полей — `CHECK`, например `segment IN ('cold', 'warm', 'hot', 'regular')`, `rating >= 1 AND rating <= 5`.

### 1.4 Индексы

- Создавать с `IF NOT EXISTS`.
- Типичные паттерны:
  - по пользователю и времени: `(user_id, created_at DESC)`;
  - по времени отправки с условием: `(send_at) WHERE sent = FALSE`;
  - по массивам: GIN-индекс по `objection_codes` и другим массивам для быстрого поиска по вхождению.

### 1.5 Миграции

- **Файлы:** в каталоге `sql/` — по смыслу именованные (`migration_events_*.sql` и т.д.); порядок явно задан в `scripts/init_schema.py` (`SQL_ORDER`), не обязательно `migration_vN.sql`.
- **Порядок применения:** сначала `schema.sql`, затем миграции в порядке списка `SQL_ORDER`.
- **Условные изменения:** для безопасного добавления колонок/изменений использовать блоки `DO $$ ... END $$;` с проверкой через `information_schema.columns` (или `information_schema.tables`).
- **Сиды (начальные данные):** использовать `INSERT ... ON CONFLICT DO NOTHING` (или по ключу) там, где нужна идемпотентность.

### 1.6 Применение схемы с нуля

```bash
python scripts/init_schema.py
```

Скрипт последовательно выполняет все файлы из `SQL_ORDER` в каталоге `sql/`, затем опциональные сиды из `SEED_OPTIONAL`. Требуется заданный в `.env` `DATABASE_URL`.

### 1.7 Основные таблицы и назначение

| Таблица | Назначение |
|---------|------------|
| `users` | Пользователи бота (лиды): tg_id, прогрева, сегмент, интересы, напоминания |
| `interactions` | События взаимодействия (клики, квизы, рассылки и т.д.) |
| `segments` | Справочник сегментов: cold, warm, hot, regular (min/max баллы) |
| `scheduled_posts` | Запланированные посты рассылки (сегмент, тип, время, вариант A/B) |
| `events` | Мероприятия (афиша), парсинг с канала |
| `quizzes` | Квизы; привязка к выставкам и возражениям (objection_codes) |
| `reviews` | Отзывы; теги и objection_codes для подбора |
| `memory_games` | Игры «Мемори» по выставкам |
| `visits` | Визиты в музей (связка офлайн с user_id) |
| `user_goals` | Микроконверсии: booked_tour, saved_event, got_pdf_route и т.д. |
| `post_deliveries` | Логи доставки рассылок и кликов (для конверсий и A/B) |
| `content_items`, `content_series`, `user_series_progress` | Нормализованный контент и серии (квесты, линейки) |
| `quest_steps`, `user_quest_progress`, `user_quest_bonus` | Квест «14 дней», шаги и бонусы |
| `buildings`, `opening_hours`, `schedule_exceptions` | Расписание зданий музея |
| `user_event_reminders` | Напоминания пользователей о мероприятиях: одна запись на пару (user_id, event_id), флаги remind_1d и remind_3h. При нажатии кнопки «Напомнить за день» / «Напомнить за три часа» — upsert по (user_id, event_id) с установкой соответствующего флага. Фоновый процесс по расписанию выбирает записи с напоминанием «к отправке» (начало события через ~24 ч или ~3 ч в часовом поясе музея), отправляет сообщение в Telegram и сбрасывает флаг. |
| `post_visit_feedback` | Отзывы после визита |
| `parsed_schedule_posts` | Сырые посты парсера о расписании |
| `ai_responses` | Кэш ответов YandexGPT |
| `surveys` | Анкеты пользователей |

### 1.8 Таблица user_event_reminders (напоминания о мероприятиях)

- **Колонки:** `user_id` (FK → users.id), `event_id` (FK → events.id), `remind_1d` BOOLEAN, `remind_3h` BOOLEAN, `created_at`.
- **Один ряд на пару (user_id, event_id):** при нажатии «Напомнить за день» или «Напомнить за три часа» выполнять upsert (INSERT при отсутствии, UPDATE флагов при наличии). Рекомендуется UNIQUE(user_id, event_id) для ON CONFLICT.
- **Отправка:** внешний скрипт или задача по расписанию (cron каждые 10–15 мин): выборка записей, у которых начало события в `events` (по дате и time_info в часовом поясе музея) через ~24 ч при remind_1d = TRUE или через ~3 ч при remind_3h = TRUE; отправка сообщения пользователю по users.tg_id; обновление флага в FALSE.

---

## 2. Персонализация лидов

### 2.1 Модель лида (users)

Лид — пользователь бота. В таблице `users` хранятся:

- Идентификация в Telegram: `tg_id`, `username`, `first_name`.
- **Прогрева:** `progress_index` (0–100), `segment` (cold/warm/hot/regular), `segment_id` (FK в `segments`).
- Активность: `last_activity`, `joined_at`.
- Интересы (из анкеты): `is_family`, `likes_history`, `likes_nature`, `likes_events`, `likes_quizzes`.
- Онбординг и согласие: `onboarding_preference`, `privacy_consent_at`.
- Напоминания: `reminders_enabled`, `reminder_time`.
- Для авто-понижения: `last_progress_downgrade_at`.

Связь с визитами — через таблицу `visits` (user_id).

### 2.2 Сегменты

Справочник **segments**: `code`, `name`, `min_score`, `max_score`, `sort_order`.

| Код | Диапазон баллов | Назначение |
|-----|-----------------|------------|
| cold | 0–15 | Холодный |
| warm | 16–30 | Тёплый |
| hot | 31–99 | Горячий |
| regular | 100 | Постоянный (после визита) |

Пороги заданы в `config.py`: `COLD_MAX = 15`, `WARM_MAX = 30`. Метод `Config.segment_from_index(progress_index)` возвращает код сегмента по баллам. В `users` хранятся и текст `segment`, и `segment_id` (ссылка на справочник). При обновлении прогрева сегмент пересчитывается через `db/segments.py` (get_segment_by_score) или fallback в `db/users.py` (_segment_code_by_score).

### 2.3 Прогрева (баллы)

**Начисление:** в `services/progress_service.py` заданы баллы за типы взаимодействий (POINTS), например:

- quiz_correct: 2, quiz_wrong: 1  
- memory_played: 2, memory_won: 3  
- review_view: 1, announcement_click: 2, announcement_click_near_weekend: 4  
- survey: 5, reminder_set: 3, saved_event: 2, booked_tour: 4  
- completed_quest_step: 1, left_feedback: 3, invited_friend: 5 и др.

Вызов `db.add_progress(user_id, points)` увеличивает `progress_index` (не более 100), обновляет `segment_id` и `segment`.

**Авто-понижение:** задача планировщика `run_auto_downgrade`: пользователи без активности более 30 дней теряют 4 балла. Используются `db/users.py`: get_users_inactive_days, apply_progress_downgrade.

### 2.4 Персонализация контента

- **Возражения:** в `services/content_service.py` метод `user_objections(user)` по флагам пользователя (is_family, likes_history, likes_nature, likes_events) формирует список кодов возражений (kids, boring, alone и т.д.). По умолчанию — все коды из OBJECTION_CODES.
- **Квизы:** подбор через `get_quiz(segment_code, objection_codes)`: при наличии objection_codes — get_quizzes_by_objection (в БД у `quizzes` есть колонка `objection_codes` TEXT[]), иначе get_random_quiz_for_segment.
- **Отзывы:** get_reviews — по objection_codes (get_reviews_by_objection) или по тегам (get_reviews_by_tags).
- **События:** фильтрация по времени (часовой пояс афиши, cutoff за час до начала; сменные выставки — до 19:00 в день окончания). Отдельные сценарии: «для детей», «лекторий 300 лет», «Пушкинская карта» — методы ContentService (get_events_for_children_scenario, get_events_lecture300_scenario, get_events_pushkin_scenario).

### 2.5 Рассылки по сегментам

Задача `send_scheduled_posts` в `scheduler_tasks.py`: раз в 3 дня для сегментов cold, warm, hot (без regular) выбираются пользователи, которым не отправляли пост за последние 3 дня — `db.users.get_users_by_segment(segment_code, last_post_before)`.

Контент — ротация по дню (quiz, review, announcement, memory); для сегмента cold вместо memory подставляется review (`services/scheduler_service.py`: pick_post_content, build_teaser). Доставка логируется в `post_deliveries` и в `interactions` (тип scheduled_post).

### 2.6 Визит и сегмент regular

После визита пользователь может быть переведён в сегмент **regular**: `ProgressService.set_segment_regular` → `db.users.set_user_segment(user_id, "regular", progress_index_override=100)`. Отдельная задача — запрос отзыва после визита (`send_post_visit_feedback_requests`), если включено `VISIT_PROMO_AND_SURVEY_ENABLED`.

### 2.7 Микроконверсии и аналитика

- **user_goals:** фиксация целей по кодам (booked_tour, saved_event, got_pdf_route, set_reminder, completed_quest, invited_friend, left_feedback).
- **post_deliveries:** логи доставки рассылок, тип контента и вариант (A/B) для анализа конверсий и A/B-тестов.

---

## Схема: взаимодействие → сегмент → контент и рассылка

```mermaid
flowchart LR
    subgraph interactions [Взаимодействия]
        A[quiz memory review click]
    end
    subgraph progress [Прогрева]
        B[add_progress]
        C[progress_index 0-100]
    end
    subgraph segments [Сегменты]
        D[segments cold warm hot regular]
    end
    subgraph content [Контент и рассылки]
        E[Подбор по сегменту и возражениям]
        F[Рассылка раз в 3 дня по сегменту]
    end
    A --> B
    B --> C
    C --> D
    D --> E
    D --> F
```
