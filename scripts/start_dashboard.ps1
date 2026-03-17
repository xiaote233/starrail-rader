$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$frontendRoot = Join-Path $appRoot "frontend"
$pythonExe = Join-Path $appRoot ".venv\Scripts\python.exe"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found. Create .venv under .\starrail_radar first."
    exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Error "npm not found in PATH. Install Node.js first."
    exit 1
}

if (-not (Test-Path $frontendRoot)) {
    Write-Error "React frontend not found under .\starrail_radar\frontend."
    exit 1
}

Push-Location $frontendRoot
try {
    if (-not (Test-Path (Join-Path $frontendRoot "node_modules"))) {
        Write-Host "Installing frontend dependencies..."
        & npm install
        if ($LASTEXITCODE -ne 0) {
            throw "npm install failed."
        }
    }

    Write-Host "Building React frontend..."
    & npm run build
    if ($LASTEXITCODE -ne 0) {
        throw "npm run build failed."
    }
}
finally {
    Pop-Location
}

Push-Location $appRoot
try {
    Write-Host "Starting Starrail Radar at http://127.0.0.1:8000 ..."
    & $pythonExe app.py --host 127.0.0.1 --port 8000
}
finally {
    Pop-Location
}
