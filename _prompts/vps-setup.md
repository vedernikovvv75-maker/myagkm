# Установка на VPS: PostgreSQL и бот

Выполняйте команды **в SSH-сессии на VPS** (root@185.125.218.93).

---

## 1. Обновление и установка PostgreSQL

```bash
apt update && apt install -y postgresql postgresql-contrib
```

Проверка статуса:

```bash
systemctl status postgresql
```

---

## 2. Создание БД и пользователя для бота

```bash
sudo -u postgres psql -c "CREATE USER bot_user WITH PASSWORD 'ВАШ_ПАРОЛЬ';"
sudo -u postgres psql -c "CREATE DATABASE bot_db OWNER bot_user;"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE bot_db TO bot_user;"
```

Подставьте свой пароль вместо `ВАШ_ПАРОЛЬ`. Эти данные потом пропишете в `.env` (или EnvExample) локально.

---

## 3. Бот на VPS

**Вариант А.** Бот уже есть на сервере — найдите папку, например:

```bash
find /home -maxdepth 4 -type d -name "*bot*" 2>/dev/null
find /var -maxdepth 4 -type d -name "*bot*" 2>/dev/null
```

Затем с **локального ПК** (PowerShell в `D:\vibe-coding\myagkm`) скачайте бота с VPS:

```powershell
scp -r root@185.125.218.93:/путь/к/боту/* .
```

**Вариант Б.** Клонировать бота из Git на VPS:

```bash
apt install -y git
cd /opt   # или /var/www, /home — куда привычнее
git clone https://URL_ВАШЕГО_РЕПОЗИТОРИЯ.git myagkm-bot
```

Потом с ПК скачать в `D:\vibe-coding\myagkm`:

```powershell
scp -r root@185.125.218.93:/opt/myagkm-bot/* .
```

---

## 4. Разрешить подключение к PostgreSQL снаружи (если нужно)

По умолчанию PostgreSQL слушает только localhost. Если бот будет подключаться к БД с вашего ПК:

```bash
# На VPS: отредактировать конфиг
nano /etc/postgresql/*/main/postgresql.conf
# Найти listen_addresses и выставить: listen_addresses = '*'

nano /etc/postgresql/*/main/pg_hba.conf
# Добавить строку (подставьте свой IP или 0.0.0.0/0 для любого):
# host    bot_db    bot_user    0.0.0.0/0    md5

systemctl restart postgresql
```

И откройте порт 5432 в файрволе (ufw):

```bash
ufw allow 5432/tcp && ufw reload
```

---

## Ошибка подключения к Telegram API

Если при запуске бота появляется **TelegramNetworkError** или **SSL handshake is taking longer than 60 seconds**:

- **Локально (ПК):** часто из‑за блокировок или нестабильной сети. Варианты: включите VPN и запустите бота снова; или задайте в .env прокси (TELEGRAM_PROXY_URL=http://127.0.0.1:ПОРТ для локального VPN/прокси) и установите `pip install aiohttp-socks`.
- **На VPS:** проверьте, что сервер может достучаться до api.telegram.org:443 (`curl -I https://api.telegram.org`). Если VPS в РФ, исходящий доступ к Telegram может быть ограничен — используйте VPS в другой стране или прокси.

---

Сначала выполните шаги 1 и 2 на VPS. Напишите, где сейчас лежит бот (путь на VPS или ссылка на репозиторий) — подскажу точные команды для скачивания в `D:\vibe-coding\myagkm`.
