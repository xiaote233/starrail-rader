$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$streamlitExe = Join-Path $appRoot ".venv\Scripts\streamlit.exe"
$dashboardPath = Join-Path $appRoot "app.py"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $streamlitExe)) {
    Write-Error "Virtual environment or streamlit not found. Install requirements in .\starrail_radar first."
    exit 1
}

Push-Location $appRoot
try {
    & $streamlitExe run $dashboardPath
} finally {
    Pop-Location
}
