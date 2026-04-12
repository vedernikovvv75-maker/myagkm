# Очистка старого бота на VPS

Выполнять команды **по SSH на VPS** (например `ssh root@185.125.218.93`).

---

## Вариант 1: Скрипт одной командой

Скопировать скрипт на VPS и запустить:

```bash
# С ПК (PowerShell в каталоге проекта):
scp scripts/vps-cleanup.sh root@185.125.218.93:/tmp/

# На VPS (если скрипт ругается на $'\r' — сначала убрать Windows-переводы строк):
sed -i 's/\r$//' /tmp/vps-cleanup.sh
bash /tmp/vps-cleanup.sh
```

Если бот лежал не в `/opt/myagkm-bot`:

```bash
BOT_DIR=/путь/к/старому/боту bash /tmp/vps-cleanup.sh
```

---

## Вариант 2: Команды вручную

Подставьте свой путь к боту (если не `/opt/myagkm-bot`).

```bash
# 1. Остановить и удалить контейнер Docker (если бот в Docker)
docker stop myagkm-bot 2>/dev/null || true
docker rm myagkm-bot 2>/dev/null || true

# 2. Остановить systemd-сервис (если был)
sudo systemctl stop myagkm-bot   2>/dev/null || true
sudo systemctl disable myagkm-bot 2>/dev/null || true
# или как у вас назывался сервис: myagkm, agkm-bot и т.д.

# 3. Удалить каталог с ботом
sudo rm -rf /opt/myagkm-bot

# 4. (по желанию) Удалить unit-файл сервиса
sudo rm -f /etc/systemd/system/myagkm-bot.service
sudo systemctl daemon-reload
```

---

## База данных и PostgreSQL

Скрипт **не удаляет** PostgreSQL. Если нужно удалить базу и пользователя (чтобы поднять всё с нуля при новом деплое):

```bash
# На VPS — удалить БД и пользователя (подставьте свои имена, если были другие)
sudo -u postgres psql -c "DROP DATABASE IF EXISTS bot_db;"
sudo -u postgres psql -c "DROP USER IF EXISTS bot_user;"
```

Чтобы снять сам PostgreSQL с сервера:

```bash
sudo systemctl stop postgresql
sudo apt remove -y postgresql postgresql-contrib
# опционально: sudo apt purge -y postgresql*  # удалит и конфиги
```

После очистки можно заново задеплоить бота и при необходимости снова установить PostgreSQL и создать БД по шагам из `vps-setup.md`.
