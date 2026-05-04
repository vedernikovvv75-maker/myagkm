# Полный деплой на VPS: код + зависимости + init_schema (БД/миграции) + restart бота + парсер афиши.
# Запуск из корня проекта:  .\scripts\deploy-vps-full.ps1
#
# Требования на VPS: уже созданы /opt/myagkm-bot, .venv, .env (BOT_TOKEN, DATABASE_URL), PostgreSQL, unit myagkm-bot.
# См. _prompts/vps-deploy.md
#
# $env:MYAGKM_VPS = "root@your-server.example"

$ErrorActionPreference = "Stop"
if (-not $env:MYAGKM_VPS -or -not $env:MYAGKM_VPS.Trim()) {
    Write-Error 'Задайте $env:MYAGKM_VPS перед запуском.'
    exit 1
}
$VPS = $env:MYAGKM_VPS.Trim()
$REMOTE_DIR = "/opt/myagkm-bot"

$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path "$projectRoot\main.py")) {
    $projectRoot = (Get-Location).Path
}
if (-not (Test-Path "$projectRoot\main.py")) {
    Write-Error 'Run from project root: .\scripts\deploy-vps-full.ps1'
}

Write-Host '=== 1/2 Copy files to VPS ===' -ForegroundColor Cyan
& "$PSScriptRoot\deploy-to-vps.ps1"

Write-Host ""
Write-Host '=== 2/2 VPS: pip, init_schema, restart bot, parse afisha ===' -ForegroundColor Cyan
# apply_migration_* — догон для старых БД; || true — не рвёт цепочку при повторном применении
ssh $VPS "bash -lc 'set -e; cd $REMOTE_DIR; .venv/bin/pip install -q -r requirements.txt; .venv/bin/python scripts/init_schema.py; (.venv/bin/python scripts/apply_migration_events_link_title_date_unique.py || true); systemctl restart myagkm-bot; .venv/bin/python scripts/run_parse_afisha.py; systemctl is-active myagkm-bot'"

Write-Host ""
Write-Host 'Готово. Логи бота на VPS: journalctl -u myagkm-bot -f' -ForegroundColor Green
