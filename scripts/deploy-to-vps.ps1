# Копирование бота на VPS (без .env и .venv). Запуск: из корня проекта  .\scripts\deploy-to-vps.ps1
# Перед первым запуском: на VPS выполнить шаги 1–2 из _prompts/vps-deploy.md (PostgreSQL, mkdir /opt/myagkm-bot)
#
# Не храните реальный хост/IP репозиторием. Перед запуском задайте:
#   $env:MYAGKM_VPS = "root@your-server.example"

$ErrorActionPreference = "Stop"
if (-not $env:MYAGKM_VPS -or -not $env:MYAGKM_VPS.Trim()) {
    Write-Error 'Задайте $env:MYAGKM_VPS (например user@hostname). Реальный VPS не коммитьте в файлы.'
    exit 1
}
$VPS = $env:MYAGKM_VPS.Trim()
$REMOTE_DIR = "/opt/myagkm-bot"

# Корень проекта = родитель каталога scripts
$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path "$projectRoot\main.py")) {
    $projectRoot = (Get-Location).Path
}
if (-not (Test-Path "$projectRoot\main.py")) {
    Write-Error "Запустите из корня репозитория: .\scripts\deploy-to-vps.ps1"
}

Push-Location $projectRoot
try {
    $items = @(
        "config.py", "main.py", "requirements.txt", "EnvExample", "texts.py",
        "static_server.py", "static",
        "db", "handlers", "scripts", "services", "sql"
    )
    Write-Host "Upload to ${VPS}:${REMOTE_DIR}/"
    scp -r @items "${VPS}:${REMOTE_DIR}/"
    Write-Host "Done. Дальше на VPS: pip + init_schema + restart — см. _prompts/vps-deploy.md"
    Write-Host "Или с ПК одной командой:  .\scripts\deploy-vps-full.ps1"
} finally {
    Pop-Location
}
