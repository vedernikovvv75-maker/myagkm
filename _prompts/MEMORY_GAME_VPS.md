# Игра «Мемори» на VPS

Как вывести игру мемори на VPS 185.125.218.93, чтобы кнопка в боте открывала Web App или ссылку на игру.

---

## 1. Что уже есть

- Код и статика (`static/memory/`, картинки) попадают на VPS при деплое (`.\deploy-to-vps.ps1`).
- Сервер статики запускается **внутри процесса бота** при старте (`main.py` → `static_server.py`), слушает порт из `MEMORY_SERVER_PORT` (по умолчанию 8080).
- Чтобы игра была доступна снаружи, нужно: пробросить порт из контейнера на хост, прописать `MEMORY_GAME_URL` в `.env` на VPS и при необходимости открыть порт в фаерволе.

---

## 2. Проброс порта из Docker

Внутри контейнера бот слушает статику на порту **8080** (или на `MEMORY_SERVER_PORT` из `.env`). Нужно пробросить его на хост, например на **8081**.

**Если контейнер запускается через `docker run`**, добавьте маппинг портов:

```bash
docker run -d \
  --name myagkm-bot \
  -p 8081:8080 \
  # ... остальные флаги (volume, env, сеть и т.д.)
```

**Если используется Docker Compose**, в секции сервиса бота добавьте:

```yaml
ports:
  - "8081:8080"
```

Пример полного файла — см. `docker-compose.vps.example.yml`. После изменения перезапустите контейнер:

```bash
docker restart myagkm-bot
# или
docker compose -f docker-compose.vps.yml up -d --force-recreate bot
```

Проверка с самого VPS:

```bash
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8081/memory/index.html
# Должно вернуть 200
```

---

## 3. Переменные в `.env` на VPS

В `/opt/myagkm-bot/.env` на VPS должны быть заданы:

```env
# Порт внутри контейнера (оставьте 8080, если не меняли в коде)
MEMORY_SERVER_PORT=8080

# Публичная ссылка на игру для кнопки в боте
# Вариант А — по IP и порту (HTTP). Кнопка будет обычной ссылкой; в Telegram откроется браузер.
MEMORY_GAME_URL=http://185.125.218.93:8081/memory/

# Вариант Б — через домен с HTTPS (для Web App в Telegram обязателен HTTPS)
# MEMORY_GAME_URL=https://ваш-домен.ru/memory/
```

После правок перезапустите бота: `docker restart myagkm-bot`.

---

## 4. Фаервол

Если на VPS включён ufw или firewalld, откройте порт 8081:

```bash
# ufw
sudo ufw allow 8081/tcp
sudo ufw reload

# firewalld
sudo firewall-cmd --add-port=8081/tcp --permanent
sudo firewall-cmd --reload
```

Проверка с вашего ПК: откройте в браузере `http://185.125.218.93:8081/memory/` — должна загрузиться игра.

---

## 5. HTTPS для Web App (по желанию)

Telegram Web App открывает мини-приложение только по **HTTPS**. Если задать `MEMORY_GAME_URL=http://...`, кнопка будет обычной ссылкой (откроется браузер), игра всё равно будет работать.

Чтобы кнопка открывала игру как Web App внутри Telegram:

1. Настройте домен на VPS (A-запись на 185.125.218.93).
2. Поставьте nginx (или Caddy) с SSL (например Let's Encrypt).
3. Настройте проксирование, например в nginx:

```nginx
server {
    listen 443 ssl;
    server_name ваш-домен.ru;
    # ssl_certificate и ssl_certificate_key — из certbot или своего серта

    location /memory/ {
        proxy_pass http://127.0.0.1:8081/memory/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

4. В `.env` на VPS укажите: `MEMORY_GAME_URL=https://ваш-домен.ru/memory/`.

---

## 6. Диагностика на VPS

Скрипт `scripts/check_memory_vps.sh` проверяет порт контейнера, ответ сервера статики и фаервол. Запуск на VPS:

```bash
cd /opt/myagkm-bot
bash scripts/check_memory_vps.sh
```

---

## 7. Статика в контейнере (если контейнер не монтирует каталог с хоста)

Если образ не монтирует `/opt/myagkm-bot/static` с хоста, после деплоя или перезапуска контейнера папка с игрой в контейнере может быть пустой — карточки не загрузятся. Тогда на VPS выполните (хост уже должен иметь актуальную статику после `deploy-to-vps.ps1`):

```bash
docker exec myagkm-bot mkdir -p /opt/myagkm-bot/static/memory/images
docker cp /opt/myagkm-bot/static/memory/. myagkm-bot:/opt/myagkm-bot/static/memory/
docker cp /opt/myagkm-bot/static/memory/images/. myagkm-bot:/opt/myagkm-bot/static/memory/images/
```

Проверка: `docker exec myagkm-bot ls /opt/myagkm-bot/static/memory/images/` — должны быть `rubashka.jpg`, `memory1.jpg` и т.д.

Чтобы не копировать вручную при каждом деплое, при запуске контейнера можно смонтировать каталог: `-v /opt/myagkm-bot/static:/opt/myagkm-bot/static`.

---

## 8. Краткий чеклист

| Шаг | Действие |
|-----|----------|
| 1 | В конфигурации Docker пробросить порт: `8081:8080`. |
| 2 | В `.env` на VPS задать `MEMORY_GAME_URL=http://185.125.218.93:8081/memory/` (или HTTPS-URL при наличии домена). |
| 3 | Открыть порт 8081 в фаерволе (если используется). |
| 4 | Перезапустить контейнер: `docker restart myagkm-bot`. |
| 5 | Если карточки не грузятся — скопировать статику в контейнер (см. раздел 7). |
| 6 | Проверить в браузере: `http://185.125.218.93:8081/memory/`. |
| 7 | В боте нажать «Игра мемори» — должна открыться игра. |

Подробнее про файлы и логику игры — в `MEMORY_GAME_INFO.md`.
