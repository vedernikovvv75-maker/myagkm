# Запуск нового бота АГКМ с нуля

Краткий порядок: **Telegram → PostgreSQL → код → `.env` → схема БД → systemd → парсер афиши**.

Подробный деплой на VPS: [_prompts/vps-deploy.md](vps-deploy.md).

---

## 1. Новый бот в Telegram

1. Открой [@BotFather](https://t.me/BotFather) → `/newbot` → имя и username.
2. Скопируй **токен** (`123456:ABC...`) — его положишь в `BOT_TOKEN` в `.env`.
3. По желанию: `/setdescription`, `/setuserpic`, **Menu Button** (если используешь мини-приложения — отдельно в коде/настройках).

Старый токен при смене бота **отзывается** в BotFather — на VPS обнови только `.env` и перезапусти сервис.

---

## 2. Сервер (VPS)

- **Python 3.10+** предпочтительно (на 3.9 возможны нюансы с аннотациями в зависимостях). Проверка: `python3 --version`.
- Каталог проекта, например: `/opt/myagkm-bot`.
- Виртуальное окружение: `python3 -m venv .venv` → `pip install -r requirements.txt`.

---

## 3. PostgreSQL

Создай пользователя и БД (пример — см. `vps-deploy.md` §1). В `.env`:

```env
DATABASE_URL=postgresql://USER:PASSWORD@127.0.0.1:5432/DBNAME
```

Для **нового бота на той же БД** достаточно сменить `BOT_TOKEN` (таблицы общие). Для **полностью отдельного контура** — отдельная база и отдельный `DATABASE_URL`.

---

## 4. Файл `.env` на сервере

Скопируй с локального шаблона поля из `EnvExample`. Минимум:

| Переменная | Назначение |
|------------|------------|
| `BOT_TOKEN` | токен от BotFather |
| `DATABASE_URL` | PostgreSQL |
| `TZ` | например `Asia/Barnaul` |

**Сеть и Telegram (важно для РФ и части хостингов):**

- Если `curl -I https://api.telegram.org` с VPS **таймаут** — нужен рабочий **`TELEGRAM_PROXY`** (SOCKS/HTTP), доступный **с этого сервера** (не `127.0.0.1` с твоего ПК, если прокси не запущен на VPS).
- Для SOCKS: в venv должен быть `aiohttp-socks` (уже в `requirements.txt`).

Опционально: `MEMORY_SERVER_PORT`, ключи YandexGPT, `AFISHA_PROXY`, `AFISHA_TELEGRAM_CHANNELS` — см. `EnvExample`.

---

## 5. Схема базы

```bash
cd /opt/myagkm-bot && source .venv/bin/activate
python scripts/init_schema.py
```

Должно закончиться `Done.`

---

## 6. Запуск как сервис (systemd)

Unit-файл и команды — в `vps-deploy.md` §7. Проверка:

```bash
systemctl restart myagkm-bot
systemctl status myagkm-bot --no-pager
journalctl -u myagkm-bot -n 40 --no-pager
```

В логах ожидается: `Связь с Telegram API OK` и `Start polling`.

---

## 7. Афиша и напоминания

- Один раз и по cron: `python scripts/run_parse_afisha.py` (нужен `DATABASE_URL`, при блокировках — `AFISHA_PROXY`).
- Напоминания: `scripts/send_reminders.py` по расписанию (см. `vps-deploy.md`).

---

## 8. Деплой кода с ПК

Из корня проекта (Windows PowerShell):

```powershell
.\scripts\deploy-vps-full.ps1
```

Нужен рабочий **SSH/SCP** до VPS (лучше ключ без пароля).

---

## Частые ошибки

| Симптом | Что проверить |
|---------|----------------|
| `BOT_TOKEN not set` | `.env` в каталоге бота, перезапуск сервиса |
| Нет доступа к `api.telegram.org` | прокси, другой регион VPS, firewall |
| `Прокси недоступен` | в `.env` указан `127.0.0.1`, но на VPS ничего не слушает порт |
| Ошибки подключения к БД | `DATABASE_URL`, запущен ли PostgreSQL, права пользователя |
