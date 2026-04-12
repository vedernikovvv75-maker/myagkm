# Копирование бота на VPS (без .env и .venv). Запуск: из корня проекта  .\scripts\deploy-to-vps.ps1
# Перед первым запуском: на VPS выполнить шаги 1–2 из _prompts/vps-deploy.md (PostgreSQL, mkdir /opt/myagkm-bot)

$ErrorActionPreference = "Stop"
$VPS = "root@185.125.218.93"
$REMOTE_DIR = "/opt/myagkm-bot"

# Корень проекта = родитель каталога scripts
$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path "$projectRoot\main.py")) {
    $projectRoot = (Get-Location).Path
}
if (-not (Test-Path "$projectRoot\main.py")) {
    Write-Error "Запустите из корня проекта (D:\vibe-coding\myagkm):  .\scripts\deploy-to-vps.ps1"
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
