# Архитектура Telegram Museum Assistant

Краткая схема потоков данных и компонентов.

```mermaid
flowchart LR
  subgraph tg [Telegram]
    User[User]
  end
  subgraph bot [Процесс бота]
    Handlers[handlers routers]
    Services[services]
    DBLayer[db layer]
    Static[static_server mem]
  end
  subgraph data [Внешние системы]
    PG[(PostgreSQL)]
    Site[Site Tilda tg channels]
    LLM[Yandex GPT optional]
  end
  User --> Handlers
  Handlers --> Services
  Handlers --> DBLayer
  Services --> PG
  Services --> Site
  Handlers --> LLM
  Handlers --> Static
```

## Слои

1. **`handlers/`** — маршрутизация по тексту и callback, ответы пользователю, клавиатуры. Fallback с произвольным текстом ведёт в `services/yandex_gpt`, если заданы ключи.
2. **`services/`** — парсинг афиши (`afisha_parser`), эвристики зданий (`building_hints`), вызовы LLM (`yandex_gpt`).
3. **`db/`** — пул `asyncpg`, запросы к событиям, пользователям, напоминаниям и т.д. Схема и миграции в `sql/`.
4. **`static_server.py`** — лёгкий aiohttp-сервер: раздача `static/mem/` по префиксу `/mem/` (игра «Мемори»), списки изображений в JSON.

## Основные сценарии (по файлам роутеров)

| Роутер | Назначение |
|--------|------------|
| `handlers/start.py` | `/start`, приветствие, главное меню |
| `handlers/afisha.py` | Афиша на неделю, связка с БД событий |
| `handlers/plan_visit.py` | План визита по зданиям |
| `handlers/teacher.py` | Программы для педагогов |
| `handlers/survey.py` | Ссылка на внешнюю анкету |
| `handlers/fallback.py` | Ответ или LLM для необработанного текста |

## Конфигурация

Переменные окружения через `.env` (шаблон `EnvExample`): токен бота, `DATABASE_URL`, прокси к Telegram при блокировках, параметры порта для статики игры (`MEMORY_SERVER_PORT`), опционально Yandex Cloud для GPT.
