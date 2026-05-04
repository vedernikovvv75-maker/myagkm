# Деплой кода на VPS и запуск парсера афиши на сервере (результаты пишутся в БД на VPS).
# Запуск: из корня проекта  .\scripts\deploy-and-parse-afisha.ps1
#
# $env:MYAGKM_VPS = "root@your-server.example"

$ErrorActionPreference = "Stop"
if (-not $env:MYAGKM_VPS -or -not $env:MYAGKM_VPS.Trim()) {
    Write-Error 'Задайте $env:MYAGKM_VPS перед запуском (см. deploy-to-vps.ps1).'
    exit 1
}
$VPS = $env:MYAGKM_VPS.Trim()
$REMOTE_DIR = "/opt/myagkm-bot"

$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path "$projectRoot\main.py")) {
    $projectRoot = (Get-Location).Path
}
if (-not (Test-Path "$projectRoot\main.py")) {
    Write-Error "Запустите из корня репозитория: .\scripts\deploy-and-parse-afisha.ps1"
}

# 1) Деплой кода
& "$PSScriptRoot\deploy-to-vps.ps1"

# 2) Применить миграцию индекса для upsert (если ещё не применена)
Write-Host ""
Write-Host "Applying events index migration on VPS (if needed)..."
ssh $VPS "cd $REMOTE_DIR && .venv/bin/python scripts/apply_migration_events_link_title_date_unique.py"

# 3) Запуск парсера на VPS (результаты — в PostgreSQL на VPS)
Write-Host ""
Write-Host "Running parser on VPS (results go to VPS database)..."
ssh $VPS "cd $REMOTE_DIR && .venv/bin/python scripts/run_parse_afisha.py"
Write-Host "Done. Afisha data updated on VPS."
