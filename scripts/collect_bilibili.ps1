param(
    [string]$Keyword = "",
    [string]$CampaignName = "",
    [string]$EventKey = "",
    [int]$MaxPages = 1,
    [int]$MaxVideos = 5,
    [int]$CommentsPerVideo = 20,
    [int]$MaxReplyPages = 2,
    [switch]$ResetDb
)

$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$appRoot = Join-Path $projectRoot "starrail_radar"
$pythonExe = Join-Path $appRoot ".venv\Scripts\python.exe"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found. Create .venv under .\starrail_radar first."
    exit 1
}

if (-not $Keyword) {
    $Keyword = Read-Host "Enter Bilibili collection keyword"
}

Push-Location $appRoot
try {
    $cmdArgs = @(
        "-m", "starrail_radar.scripts.collect_bilibili_keyword",
        "--keyword", $Keyword,
        "--campaign-name", $CampaignName,
        "--event-key", $EventKey,
        "--max-pages", $MaxPages,
        "--max-videos", $MaxVideos,
        "--comments-per-video", $CommentsPerVideo,
        "--max-reply-pages", $MaxReplyPages
    )
    if ($ResetDb) {
        $cmdArgs += "--reset-db"
    }
    & $pythonExe @cmdArgs
} finally {
    Pop-Location
}
