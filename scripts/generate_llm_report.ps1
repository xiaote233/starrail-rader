$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$pythonExe = Join-Path $appRoot ".venv\Scripts\python.exe"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found. Run: cd .\starrail_radar ; python -m venv .venv"
    exit 1
}

Push-Location $appRoot
try {
    & $pythonExe -m starrail_radar.scripts.generate_llm_report
} finally {
    Pop-Location
}
