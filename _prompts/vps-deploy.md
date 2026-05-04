# Деплой бота АГКМ на VPS (PostgreSQL + бот)

**Новый бот с нуля (токен BotFather, .env, чеклист):** см. [_prompts/NEW_BOT_CHECKLIST.md](NEW_BOT_CHECKLIST.md).

Один раз настраиваете сервер, затем обновляете бота через `scp` или git pull.

**VPS:** задайте свой хост (например `root@YOUR_VPS_IP`); не храните реальный IP/домен в публичном репозитории.

---

## 1. PostgreSQL: установка и база

Выполнить **на VPS** по SSH:

```bash
apt update && apt install -y postgresql postgresql-contrib
systemctl enable postgresql && systemctl start postgresql
```

Создать пользователя и базу (пароль и имя БД — на ваш выбор, ниже пример `myagkm`):

```bash
sudo -u postgres psql -c "CREATE USER myagkm WITH PASSWORD 'ВАШ_НАДЁЖНЫЙ_ПАРОЛЬ';"
sudo -u postgres psql -c "CREATE DATABASE myagkm OWNER myagkm;"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE myagkm TO myagkm;"
```

Бот подключается к БД с этого же сервера по `127.0.0.1:5432`. Доступ снаружи не открываем — не трогаем `listen_addresses` и pg_hba.

---

## 2. Python и каталог бота на VPS

```bash
apt install -y python3 python3-pip python3-venv
mkdir -p /opt/myagkm-bot
cd /opt/myagkm-bot
```

Дальше либо клонируете из Git, либо копируете проект с ПК (см. шаг 3).

---

## 3. Копирование проекта с ПК на VPS

С **локального ПК** (PowerShell, корень клона репозитория на ПК).

Перед деплоем один раз задайте SSH-хост (не сохраняйте боевой хост/IP внутри файлов репозитория):

```powershell
$env:MYAGKM_VPS = "user@YOUR_VPS_IP_OR_HOSTNAME"
```

### Рекомендуется: код + БД (миграции) + рестарт бота + парсер афиши

```powershell
.\scripts\deploy-vps-full.ps1
```

На VPS по SSH выполняется: `pip install -r requirements.txt` → `python scripts/init_schema.py` (схема и все миграции из `sql/`) → опционально `apply_migration_events_link_title_date_unique.py` (игнорируется ошибка, если уже применено) → `systemctl restart myagkm-bot` → `run_parse_afisha.py`.

### Только файлы (без команд на сервере)

```powershell
.\scripts\deploy-to-vps.ps1
```

Скрипт копирует в `/opt/myagkm-bot/`: `config.py`, `main.py`, `requirements.txt`, `EnvExample`, `static_server.py`, `static`, каталоги `db`, `handlers`, `scripts`, `services`, `sql`, `texts`. Файлы `.env` и `.venv` не отправляются — `.env` создаёте на VPS в шаге 5.

**Деплой кода + парсер афиши** (без `init_schema` и без `pip`; если нужна полная цепочка — используйте `deploy-vps-full.ps1`):

```powershell
.\scripts\deploy-and-parse-afisha.ps1
```

Вручную (если не используете скрипт):

```powershell
scp -r config.py db handlers main.py scripts services sql texts EnvExample requirements.txt root@YOUR_VPS_IP:/opt/myagkm-bot/
```

---

## 4. Виртуальное окружение и зависимости на VPS

На VPS:

```bash
cd /opt/myagkm-bot
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 5. Файл .env на VPS

```bash
nano /opt/myagkm-bot/.env
```

Минимум (подставьте свои значения):

```env
BOT_TOKEN=ваш_токен_от_BotFather
DATABASE_URL=postgresql://myagkm:ВАШ_НАДЁЖНЫЙ_ПАРОЛЬ@127.0.0.1:5432/myagkm
TZ=Asia/Barnaul
```

Остальные переменные — по желанию (SURVEY_URL и т.д.). **TELEGRAM_PROXY:** если с VPS до `api.telegram.org` нет стабильного доступа (типично для РФ), задайте рабочий прокси на этом сервере или внешний доступный адрес — иначе бот будет падать или обрывать long polling. Для парсера афиши при блокировках сайта — **AFISHA_PROXY**. Резерв списка tpost: **AFISHA_TPOST_URLS**.

---

## 6. Применение схемы БД (таблицы и миграции)

На VPS, в каталоге проекта с включённым venv:

```bash
cd /opt/myagkm-bot
source .venv/bin/activate
python scripts/init_schema.py
```

Должно вывести список выполняемых sql-файлов и в конце `Done.`. При ошибках — проверить DATABASE_URL и что пользователь `myagkm` имеет права на БД `myagkm`.

---

## 7. Запуск бота как systemd-сервиса

Создать unit-файл:

```bash
nano /etc/systemd/system/myagkm-bot.service
```

Содержимое:

```ini
[Unit]
Description=Telegram bot AGKM (myagkm)
After=network.target postgresql.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/myagkm-bot
Environment=PATH=/opt/myagkm-bot/.venv/bin:/usr/bin
ExecStart=/opt/myagkm-bot/.venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Включить и запустить:

```bash
systemctl daemon-reload
systemctl enable myagkm-bot
systemctl start myagkm-bot
systemctl status myagkm-bot
```

Логи: `journalctl -u myagkm-bot -f`.

---

## 8. Парсер афиши: результаты на VPS

Результаты парсинга пишутся в PostgreSQL на VPS (таблица `events`). Варианты:

**С ПК: деплой и сразу обновить афишу на VPS**

```powershell
.\scripts\deploy-and-parse-afisha.ps1
```

**Вручную на VPS**

```bash
cd /opt/myagkm-bot && source .venv/bin/activate
python scripts/run_parse_afisha.py
```

**По расписанию на VPS — каждый день в 6:00 МСК** (новые карточки на /afisha подгружаются через JS, парсим известные страницы tpost по списку):

```bash
crontab -e
```

Добавить в начало файла часовой пояс и строку задания (6:00 по Москве):

```
TZ=Europe/Moscow
0 6 * * * cd /opt/myagkm-bot && .venv/bin/python scripts/run_parse_afisha.py >> /var/log/myagkm-afisha.log 2>&1
```

В `.env` на VPS при необходимости задайте **AFISHA_TPOST_URLS** (URL страниц tpost через запятую); иначе используется встроенный список `DEFAULT_TPOST_URLS`.

**Отправка напоминаний о мероприятиях** (за день / за 3 часа): скрипт `scripts/send_reminders.py` выбирает записи из `user_event_reminders` с попаданием в окно времени и отправляет сообщения в Telegram. Рекомендуется запускать по cron каждые 10–15 минут, например:

```
*/15 * * * * cd /opt/myagkm-bot && .venv/bin/python scripts/send_reminders.py >> /var/log/myagkm-reminders.log 2>&1
```

Требуются `BOT_TOKEN` и `DATABASE_URL` в `.env`. Миграция `migration_user_event_reminders_unique.sql` (UNIQUE по user_id, event_id) применяется при выполнении `python scripts/init_schema.py`.

Если парсер выдаёт ошибку *«there is no unique or exclusion constraint matching the ON CONFLICT specification»*, на VPS выполните один раз:

```bash
cd /opt/myagkm-bot && .venv/bin/python scripts/apply_migration_events_link_title_date_unique.py
```

Скрипт `deploy-and-parse-afisha.ps1` с ПК теперь сам применяет эту миграцию перед парсингом.

---

## Краткий чеклист

| Шаг | Где | Действие |
|-----|-----|----------|
| 1 | VPS | apt install postgresql, создать пользователя и БД |
| 2 | VPS | python3, venv, mkdir /opt/myagkm-bot |
| 3 | ПК | `deploy-vps-full.ps1` или `deploy-to-vps.ps1` → `/opt/myagkm-bot` |
| 4 | VPS | pip install -r requirements.txt |
| 5 | VPS | Создать .env с BOT_TOKEN и DATABASE_URL |
| 6 | VPS | python scripts/init_schema.py |
| 7 | VPS | systemd unit, systemctl enable --now myagkm-bot |
| 8 | VPS | По желанию: cron для run_parse_afisha.py |

---

## Обновление бота (после правок в коде)

**Полный цикл (код + миграции БД + рестарт + афиша):**

```powershell
.\scripts\deploy-vps-full.ps1
```

Только код на сервер (дальше вручную на VPS — pip, init_schema, restart):

```powershell
.\scripts\deploy-to-vps.ps1
```

Только код + парсер афиши (без `init_schema`):

```powershell
.\scripts\deploy-and-parse-afisha.ps1
```

На VPS вручную после `deploy-to-vps.ps1`:

```bash
cd /opt/myagkm-bot && source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_schema.py
systemctl restart myagkm-bot
```

Если добавлялись новые миграции в `sql/` — снова выполнить `python scripts/init_schema.py` (или просто `deploy-vps-full.ps1` с ПК).

**Обновление только миграций и init_schema (без полного деплоя):** чтобы не появлялся запрос `mv: overwrite?`, копируйте файлы сразу в нужные каталоги. С ПК (PowerShell, из корня проекта):

```powershell
scp sql/migration_dedupe_events_link.sql root@YOUR_VPS_IP:/opt/myagkm-bot/sql/
scp scripts/init_schema.py root@YOUR_VPS_IP:/opt/myagkm-bot/scripts/
```

Подставьте свои новые `.sql` из `sql/` при необходимости. Затем на VPS:

```bash
cd /opt/myagkm-bot && source .venv/bin/activate && python scripts/init_schema.py
```

---

## Бот не заводится: что проверить

На VPS выполните и пришлите вывод (или скрин):

```bash
systemctl status myagkm-bot
journalctl -u myagkm-bot -n 80 --no-pager
```

Проверки по шагам:

1. **Сервис есть и включён:** `systemctl is-enabled myagkm-bot` → `enabled`.
2. **Файл .env на месте:** `ls -la /opt/myagkm-bot/.env` — должен существовать, внутри `BOT_TOKEN` и `DATABASE_URL`.
3. **PostgreSQL запущен:** `systemctl status postgresql` → active.
4. **Схема БД применена:** `cd /opt/myagkm-bot && .venv/bin/python scripts/init_schema.py` — без ошибок, в конце `Done.`
5. **Запуск вручную (без systemd):**  
   `cd /opt/myagkm-bot && .venv/bin/python main.py`  
   Смотрите текст ошибки в терминале (Ctrl+C для остановки).

Частые причины: не создан `.env`; неверный `DATABASE_URL` (хост/пароль/имя БД); не выполнен `init_schema.py`; в unit-файле неверный путь к `python` или к каталогу.
