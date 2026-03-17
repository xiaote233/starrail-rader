param(
    [string]$Keyword = "",
    [string]$CampaignName = "",
    [string]$EventKey = "",
    [int]$MaxPosts = 5,
    [int]$CommentsPerPost = 10,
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
    $Keyword = Read-Host "Enter Miyoushe collection keyword"
}

Push-Location $appRoot
try {
    $cmdArgs = @(
        "-m", "starrail_radar.scripts.collect_miyoushe_keyword",
        "--keyword", $Keyword,
        "--campaign-name", $CampaignName,
        "--event-key", $EventKey,
        "--max-posts", $MaxPosts,
        "--comments-per-post", $CommentsPerPost,
        "--max-reply-pages", $MaxReplyPages
    )
    if ($ResetDb) {
        $cmdArgs += "--reset-db"
    }
    & $pythonExe @cmdArgs
} finally {
    Pop-Location
}
