$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"

$projectRoot = $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$gitDirectory = "C:\Users\SAMSUNG\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\git\cmd"
if (Test-Path (Join-Path $gitDirectory "git.exe")) { $env:PATH = "$gitDirectory;$env:PATH" }
$logDir = Join-Path $projectRoot "logs/daily_update"
$statusPath = Join-Path $projectRoot "results/scheduled_update_status.json"
$priceQualityPath = Join-Path $projectRoot "results/daily_price_quality.json"
$latestReportPath = Join-Path $logDir "latest_status.md"
$startedAt = Get-Date
$stamp = $startedAt.ToString("yyyy-MM-dd_HH-mm-ss")
$logPath = Join-Path $logDir ("daily_update_{0}.log" -f $stamp)

New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Write-LatestStatusReport {
    param(
        [Parameter(Mandatory = $true)]
        [System.Collections.IDictionary]$Status,
        [Parameter(Mandatory = $true)]
        [string]$OutputPath,
        [Parameter(Mandatory = $true)]
        [string]$QualityPath
    )

    $quality = $null
    $qualityReadError = $null
    if ($Status.finished_at -and (Test-Path -LiteralPath $QualityPath)) {
        try {
            $quality = Get-Content -LiteralPath $QualityPath -Raw -Encoding utf8 | ConvertFrom-Json
        }
        catch {
            $qualityReadError = $_.Exception.Message
        }
    }
    $statusLabel = if ($null -eq $Status.finished_at) {
        "RUNNING"
    }
    elseif ($Status.success -and $quality -and $quality.issues.Count -gt 0) {
        "PARTIAL_SUCCESS"
    }
    elseif ($Status.success) {
        "SUCCESS"
    }
    else {
        "FAILED"
    }
    $lines = [System.Collections.Generic.List[string]]::new()
    $lines.Add("# Best5 일일 갱신 상태")
    $lines.Add("")
    $lines.Add("- 상태: **$statusLabel**")
    $lines.Add("- 시작: $($Status.started_at)")
    $lines.Add("- 종료: $(if ($Status.finished_at) { $Status.finished_at } else { '-' })")
    $lines.Add("- 종료 코드: $(if ($null -ne $Status.exit_code) { $Status.exit_code } else { '-' })")
    $lines.Add("- 신규 데이터 없음: $($Status.no_op)")
    $lines.Add("- 대시보드: $($Status.dashboard_url)")
    $lines.Add("- 실행 로그: $($Status.log_path)")
    $lines.Add("- 가격 품질: $QualityPath")

    if ($quality) {
            $lines.Add("")
            $lines.Add("## 가격 데이터 점검")
            $lines.Add("")
            $lines.Add("- 예상 거래일: $($quality.expected_market_date)")
            $lines.Add("- 완전한 종목: $($quality.complete_count)/$($quality.universe_count)")
            $lines.Add("- 누락 또는 지연: $($quality.issues.Count)종목")
            foreach ($issue in $quality.issues) {
                $latest = if ($issue.latest_date) { $issue.latest_date } else { "-" }
                $lines.Add("- $($issue.ticker): $($issue.reason) (최신 $latest) $($issue.detail)")
            }
    }
    elseif ($qualityReadError) {
        $lines.Add("")
        $lines.Add("가격 품질 파일 판독 실패: $qualityReadError")
    }

    $lines.Add("")
    $lines.Add("## 실행 로그 마지막 80줄")
    $lines.Add("")
    $lines.Add('```text')
    if (Test-Path -LiteralPath $Status.log_path) {
        foreach ($line in (Get-Content -LiteralPath $Status.log_path -Tail 80 -Encoding utf8 -ErrorAction SilentlyContinue)) {
            $lines.Add([string]$line)
        }
    }
    else {
        $lines.Add("아직 로그 파일이 생성되지 않았습니다.")
    }
    $lines.Add('```')
    $lines | Set-Content -LiteralPath $OutputPath -Encoding utf8
}

$status = [ordered]@{
    started_at = $startedAt.ToString("o")
    finished_at = $null
    success = $false
    exit_code = $null
    log_path = $logPath
    dashboard_url = "https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html"
    notification_enabled = $false
    notification_sent = $false
    notification_error = $null
    latest_report_path = $latestReportPath
    no_op = $false
}

# PC 종료나 세션 종료가 발생해도 미완료 상태가 남도록 시작 시점에 먼저 기록한다.
$status | ConvertTo-Json | Set-Content -Path $statusPath -Encoding utf8
Write-LatestStatusReport -Status $status -OutputPath $latestReportPath -QualityPath $priceQualityPath

try {
    Push-Location $projectRoot
    & $pythonExe "daily_one_click.py" "--mode" "incremental" *>> $logPath
    $status.exit_code = $LASTEXITCODE
    $status.success = ($LASTEXITCODE -eq 0)
    if (Test-Path -LiteralPath $logPath) {
        $status.no_op = [bool](Select-String -LiteralPath $logPath -SimpleMatch "[NOOP]" -Quiet)
    }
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
}

$status | ConvertTo-Json | Set-Content -Path $statusPath -Encoding utf8
Write-LatestStatusReport -Status $status -OutputPath $latestReportPath -QualityPath $priceQualityPath

exit [int](-not $status.success)

