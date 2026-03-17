param(
    [string]$RequestText = ""
)

$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$pythonExe = Join-Path $appRoot ".venv\Scripts\python.exe"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found. Create .venv under .\starrail_radar first."
    exit 1
}

if (-not $RequestText) {
    $RequestText = Read-Host "Enter your sentiment analysis request"
}

Push-Location $appRoot
try {
    & $pythonExe -m starrail_radar.scripts.run_analysis_assistant $RequestText
} finally {
    Pop-Location
}
