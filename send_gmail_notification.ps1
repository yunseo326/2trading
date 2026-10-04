[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [bool]$Success,
    [Parameter(Mandatory = $true)]
    [datetime]$StartedAt,
    [Parameter(Mandatory = $true)]
    [datetime]$FinishedAt,
    [int]$ExitCode = 0,
    [string]$LogPath = "",
    [string]$DashboardUrl = "https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html",
    [switch]$TestMessage
)

$ErrorActionPreference = "Stop"
$configDir = Join-Path $env:LOCALAPPDATA "2trading"
$configPath = Join-Path $configDir "gmail_config.json"
$credentialPath = Join-Path $configDir "gmail_credential.xml"

if (-not (Test-Path -LiteralPath $configPath)) {
    throw "Gmail config not found: $configPath"
}
if (-not (Test-Path -LiteralPath $credentialPath)) {
    throw "Gmail credential not found: $credentialPath"
}

$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
$credential = Import-Clixml -LiteralPath $credentialPath
$plainPassword = $credential.GetNetworkCredential().Password
$dateLabel = $FinishedAt.ToString("yyyy-MM-dd")
$duration = New-TimeSpan -Start $StartedAt -End $FinishedAt

if ($TestMessage) {
    $subject = "[Best5] Gmail notification test"
    $statusLabel = "TEST OK"
}
elseif ($Success) {
    $subject = "[Best5] Daily update completed $dateLabel"
    $statusLabel = "SUCCESS"
}
else {
    $subject = "[Best5] Daily update failed $dateLabel"
    $statusLabel = "FAILED"
}

$logTail = ""
if ($LogPath -and (Test-Path -LiteralPath $LogPath)) {
    $logTail = (Get-Content -LiteralPath $LogPath -Tail 30 -ErrorAction SilentlyContinue) -join [Environment]::NewLine
}

$bodyLines = @(
    "Best5 dashboard daily update",
    "",
    "Status: $statusLabel",
    "Started: $($StartedAt.ToString('yyyy-MM-dd HH:mm:ss'))",
    "Finished: $($FinishedAt.ToString('yyyy-MM-dd HH:mm:ss'))",
    "Duration: $([math]::Round($duration.TotalMinutes, 1)) minutes",
    "Exit code: $ExitCode",
    "Dashboard: $DashboardUrl",
    "Log file: $LogPath"
)
if ($logTail) {
    $bodyLines += @("", "Last 30 log lines", "-----------------", $logTail)
}
$body = $bodyLines -join [Environment]::NewLine

$message = New-Object System.Net.Mail.MailMessage
$smtp = New-Object System.Net.Mail.SmtpClient("smtp.gmail.com", 587)
try {
    $message.From = New-Object System.Net.Mail.MailAddress([string]$config.sender)
    $message.To.Add([string]$config.recipient)
    $message.Subject = $subject
    $message.SubjectEncoding = [System.Text.Encoding]::UTF8
    $message.Body = $body
    $message.BodyEncoding = [System.Text.Encoding]::UTF8
    $message.IsBodyHtml = $false

    $smtp.EnableSsl = $true
    $smtp.UseDefaultCredentials = $false
    $smtp.Credentials = New-Object System.Net.NetworkCredential($credential.UserName, $plainPassword)
    $smtp.Send($message)
}
finally {
    $message.Dispose()
    $smtp.Dispose()
    $plainPassword = $null
}

Write-Output "Gmail notification sent to $($config.recipient)"
