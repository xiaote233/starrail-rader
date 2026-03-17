param(
    [string]$ConfigPath = ""
)

$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$pythonExe = Join-Path $appRoot ".venv\Scripts\python.exe"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found. Create .venv under .\starrail_radar first."
    exit 1
}

if (-not $ConfigPath) {
    $ConfigPath = Read-Host "Enter batch collection config path"
}
$resolvedConfigPath = (Resolve-Path $ConfigPath).Path

Push-Location $appRoot
try {
    & $pythonExe -m starrail_radar.scripts.collect_batch --config $resolvedConfigPath
} finally {
    Pop-Location
}
