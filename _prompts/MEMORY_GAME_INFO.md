# Игра «Мемори» — структура и файлы

Краткая сводка для отладки: какие файлы за что отвечают и как данные идут от бота к Web App и обратно.

---

## 1. Роль файлов

| Файл / каталог | Назначение |
|----------------|------------|
| **handlers/memory.py** | Обработчики в боте: кнопка «Игра мемори» (`callback_data="memory_game"` / `"play_game"`), формирование ссылки из `MEMORY_GAME_URL`, ответ на данные из Web App (`F.web_app_data`). Логика: если URL задан и начинается с `https://` — кнопка как Web App (`WebAppInfo`), иначе — обычная URL-кнопка. Принимает от игры JSON `{ result: "won"|"played", moves: N }`, начисляет прогрев и шаг квеста. |
| **static_server.py** | HTTP-сервер статики при старте бота. Порт из конфига `memory_server_port` (по умолчанию 8080). Маршруты: `GET /memory/` → редирект на `/memory/index.html`, `GET /memory/images.json` — список имён картинок для пар (без рубашки), `GET /memory/images-data.json` — те же картинки в base64 (уменьшенные). Раздаёт каталог `static/memory/` по пути `/memory/`. Запуск/остановка вызываются из `main.py` при старте/остановке бота. |
| **static/memory/index.html** | Страница игры: разметка, стили, подключение `game.js` и `telegram-web-app.js`. Сетка 4×4, карточки, оверлей победы, safe-area под вырез экрана. Предполагается открытие как Telegram Web App по `MEMORY_GAME_URL`. |
| **static/memory/game.js** | Вся игровая логика: загрузка списка картинок через `GET .../memory/images.json`, формирование 8 пар из случайных имён, переворот карт, подсчёт ходов, при победе/первой найденной паре вызов `Telegram.WebApp.sendData(JSON.stringify({ result: "won"|"played", moves: moves }))`. Fallback: при отсутствии картинок — эмодзи-заглушки; при ошибке загрузки — сообщение «Откройте в браузере». |
| **static/memory/images/** | Каталог с картинками: `rubashka.jpg` — рубашка карточки; `memory1.jpg`, `memory2.jpg`, … — лицевые изображения для пар (нужно минимум 8 разных файлов). В `images.json` попадают все файлы с расширением изображения, кроме имен начинающихся с `rubashka`. |
| **static/memory/images/README.txt** | Подсказка: что класть в папку (рубашка, memory1…), рекомендации по размеру/сжатию. |
| **config.py** | `memory_server_port` — порт сервера статики; сам `MEMORY_GAME_URL` читается из окружения в `handlers/memory.py` через `os.getenv("MEMORY_GAME_URL")`. |
| **main.py** | При старте вызывает `start_static_server(port=config.memory_server_port)`; при остановке — `stop_static_server()`. |
| **EnvExample / .env** | `MEMORY_SERVER_PORT` — порт (если не задан, 8080). `MEMORY_GAME_URL` — полная ссылка на игру для кнопки в боте (например `https://your-domain.com/memory/` или `https://.../memory/index.html`). Без `MEMORY_GAME_URL` бот не показывает ссылку на игру, только текст «заходите в музей». |
| **db/content.py** | `get_memory_game_by_id`, `get_random_memory_game` — работа с таблицей `memory_games` (id, name, cards JSONB, difficulty, exhibition_id). В текущей реализации Web App **не использует** эту таблицу: картинки берутся только из `static/memory/images/` через `images.json`. Таблица может использоваться планировщиком/рассылками (scheduler_service). |
| **sql/schema.sql** | Определение таблицы `memory_games`. |
| **handlers/keyboards.py** | Кнопка «🎮 Игра мемори» с `callback_data="memory_game"` в меню. |

---

## 2. Поток данных

1. **Пользователь нажимает «Игра мемори»**  
   → `handlers/memory.py`: `play_memory_start` читает `MEMORY_GAME_URL`, формирует кнопку (Web App или URL) и отправляет текст про игру и выставку.

2. **Открытие игры**  
   Пользователь открывает ссылку (в WebView Telegram или в браузере). Загружаются `index.html` и `game.js`.  
   `game.js` запрашивает `GET /memory/images.json` (относительно текущего origin), получает `{ "images": ["memory1.jpg", ...] }`, выбирает 8 пар, подставляет в карточки. Картинки запрашиваются по путям вида `.../memory/images/rubashka.jpg`, `.../memory/images/memory1.jpg` и т.д. — раздаёт их тот же `static_server` (каталог `static/memory/`).

3. **После победы или первой пары**  
   `game.js` вызывает `Telegram.WebApp.sendData(JSON.stringify({ result: "won"|"played", moves: N }))`.  
   Бот получает это в `handlers/memory.py` в обработчике `F.web_app_data` → парсит JSON, пишет в `interactions`, начисляет прогрев (`ProgressService.add_for_interaction`), при `result === "won"` вызывает `ContentService.complete_step(user_id, "memory")` для квеста и отправляет ответ пользователю.

---

## 3. Частые причины проблем (для нейросети / отладки)

- **Игра не открывается, «нет запланированных мероприятий» и т.п.**  
  Это не про мемори; мемори — отдельная кнопка и отдельный URL. Проверять надо: `MEMORY_GAME_URL` в .env, доступность по этому URL страницы `/memory/index.html` и статики.

- **Кнопка «Играть в мемори» не открывает Web App / открывается пусто**  
  Проверить: 1) `MEMORY_GAME_URL` задан и начинается с `https://` (для Web App обязателен HTTPS); 2) по этому URL реально отдаётся `index.html` и `game.js`; 3) в Telegram Web App открывается только по HTTPS с валидным сертификатом.

- **Картинки не загружаются, сетка пустая или эмодзи**  
  Проверить: 1) сервер статики запущен (`static_server` в том же процессе, что и бот); 2) в `static/memory/images/` есть `rubashka.jpg` и минимум 8 файлов типа `memory1.jpg` (или имена, которые возвращает `images.json`); 3) запрос к `.../memory/images.json` возвращает JSON с массивом `images`; 4) CORS/сеть: если игра открыта с другого домена, нужны заголовки или прокси (в коде есть только `OPTIONS` для префлайта).

- **Порт 8080 занят (winerror 10013)**  
  В .env задать `MEMORY_SERVER_PORT=8081` (или другой свободный порт). Тогда статика будет на этом порту; `MEMORY_GAME_URL` должен указывать на тот же хост и этот порт (например `https://example.com:8081/memory/` или через reverse proxy без порта в URL).

- **Данные из игры не приходят в бота (нет ответа «Спасибо за игру!»)**  
  Web App отправляет данные только из контекста Telegram (WebView). Если пользователь открыл ссылку в обычном браузере, `Telegram.WebApp.sendData` недоступен или не отправит данные боту. Проверить: вызов `sendData` в `game.js`, обработчик `F.web_app_data` в `handlers/memory.py`, что бот действительно тот же, от которого открыта игра.

- **Таблица `memory_games`**  
  Сейчас фронт игры не обращается к БД и не использует `memory_games`. Картинки и набор пар задаются только файлами в `static/memory/images/` и ответом `images.json`. Если нужно «игры из БД» — это отдельная доработка (другой API и логика в `game.js`/бэкенде).

---

## 4. Переменные окружения

| Переменная | Назначение |
|------------|------------|
| `MEMORY_GAME_URL` | Ссылка на игру для кнопки в боте. Если пусто — кнопки ссылки нет, только текст «заходите в музей». Для Web App должен быть HTTPS. |
| `MEMORY_SERVER_PORT` | Порт, на котором поднимается сервер статики (по умолчанию 8080). |

Указания по заполнению — в `EnvExample` и в правиле про `.env` (не искать/не создавать `.env`, заполнять вручную).
