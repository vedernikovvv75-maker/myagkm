# Деплой только изменённых файлов (приветствие пн/вт/сб/вс, адреса МВИ, клавиатура площадок, напоминания).
# Запуск из корня проекта:  .\scripts\deploy-incremental-welcome-and-addresses.ps1
#
# На VPS после копирования:  systemctl restart myagkm-bot
# Опционально правка БД:      .venv/bin/python scripts/fix_mvi_zaly_building_id.py

# $env:MYAGKM_VPS = "root@your-server.example"

$ErrorActionPreference = "Stop"
if (-not $env:MYAGKM_VPS -or -not $env:MYAGKM_VPS.Trim()) {
    Write-Error 'Задайте $env:MYAGKM_VPS перед запуском.'
    exit 1
}
$VPS = $env:MYAGKM_VPS.Trim()
$REMOTE = "/opt/myagkm-bot"

$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path "$projectRoot\main.py")) {
    Write-Error "Запустите из корня проекта (myagkm)."
}

$files = @(
    @{ Local = "texts.py"; RemoteDir = "" }
    @{ Local = "services\building_hints.py"; RemoteDir = "services" }
    @{ Local = "services\afisha_parser.py"; RemoteDir = "services" }
    @{ Local = "db\events.py"; RemoteDir = "db" }
    @{ Local = "db\reminders.py"; RemoteDir = "db" }
    @{ Local = "handlers\afisha.py"; RemoteDir = "handlers" }
    @{ Local = "handlers\plan_visit.py"; RemoteDir = "handlers" }
    @{ Local = "handlers\keyboards.py"; RemoteDir = "handlers" }
    @{ Local = "scripts\fix_building_id_by_title_hints.py"; RemoteDir = "scripts" }
    @{ Local = "scripts\fix_mvi_zaly_building_id.py"; RemoteDir = "scripts" }
    @{ Local = "_prompts\AFISHA_RULES.md"; RemoteDir = "_prompts" }
)

Write-Host "Upload changed files to ${VPS}:${REMOTE}/" -ForegroundColor Cyan
# Каталог для промптов на VPS (если ещё не создавали)
ssh $VPS "mkdir -p $REMOTE/_prompts"
Push-Location $projectRoot
try {
    foreach ($f in $files) {
        $src = Join-Path $projectRoot $f.Local
        if (-not (Test-Path $src)) {
            Write-Warning "Skip (not found): $($f.Local)"
            continue
        }
        $dest = if ($f.RemoteDir) { "${REMOTE}/$($f.RemoteDir)/" } else { "${REMOTE}/" }
        Write-Host "  $($f.Local) -> $dest"
        scp $src "${VPS}:$dest"
    }
    Write-Host ""
    Write-Host "Done. На VPS: systemctl restart myagkm-bot" -ForegroundColor Green
    Write-Host "Опционально: cd $REMOTE && .venv/bin/python scripts/fix_mvi_zaly_building_id.py" -ForegroundColor DarkGray
} finally {
    Pop-Location
}
