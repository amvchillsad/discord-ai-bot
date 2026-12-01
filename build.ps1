# Сборка discord_ai_bot.exe в один файл.
# Запуск из папки проекта: powershell -ExecutionPolicy Bypass -File build.ps1
#
# Внимание: если exe сейчас запущен, перезаписать его не получится —
# закройте приложение.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$spec = Join-Path $root "discord_ai_bot.spec"
$exe = Join-Path $root "dist\discord_ai_bot.exe"

Push-Location $root

try {
    Write-Host "Собираем..." -ForegroundColor Cyan

    python -m PyInstaller --noconfirm --clean $spec

    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller завершился с кодом $LASTEXITCODE"
    }

    if (-not (Test-Path $exe)) {
        throw "Сборка прошла, но файл не найден: $exe"
    }

    $size = [math]::Round((Get-Item $exe).Length / 1MB, 1)

    Write-Host "Готово: $exe ($size МБ)" -ForegroundColor Green
}

catch {
    Write-Host "Ошибка сборки: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

finally {
    Pop-Location
}
