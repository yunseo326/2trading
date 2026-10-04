param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("earnings-refresh", "parity")]
    [string]$Mode
)

$ErrorActionPreference = "Stop"
$projectRoot = "C:\Users\SAMSUNG\2trading"
$pythonExe = "C:\Users\SAMSUNG\miniconda3\envs\trading\python.exe"
$logDir = Join-Path $projectRoot "logs\maintenance"
$safeMode = $Mode.Replace("-", "_")
$statusPath = Join-Path $projectRoot ("results\scheduled_{0}_status.json" -f $safeMode)
$startedAt = Get-Date
$stamp = $startedAt.ToString("yyyy-MM-dd_HH-mm-ss")
$logPath = Join-Path $logDir ("{0}_{1}.log" -f $safeMode, $stamp)

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$status = [ordered]@{
    mode = $Mode
    started_at = $startedAt.ToString("o")
    finished_at = $null
    success = $false
    exit_code = $null
    log_path = $logPath
}

try {
    Push-Location $projectRoot
    & $pythonExe "daily_one_click.py" "--mode" $Mode *>> $logPath
    $status.exit_code = $LASTEXITCODE
    $status.success = ($LASTEXITCODE -eq 0)
}
catch {
    $status.exit_code = 1
    $status.success = $false
    ("[{0}] ERROR: {1}" -f (Get-Date).ToString("o"), $_.Exception.Message) |
        Out-File -FilePath $logPath -Append -Encoding utf8
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
    $status.finished_at = (Get-Date).ToString("o")
    $status | ConvertTo-Json | Set-Content -Path $statusPath -Encoding utf8
}

exit [int](-not $status.success)
