[CmdletBinding()]
param(
    [string]$Sender,
    [string]$Recipient,
    [switch]$SkipTest
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$notifierPath = Join-Path $projectRoot "send_gmail_notification.ps1"
$configDir = Join-Path $env:LOCALAPPDATA "2trading"
$configPath = Join-Path $configDir "gmail_config.json"
$credentialPath = Join-Path $configDir "gmail_credential.xml"

Write-Host "Use the 16-digit app password created in Gmail 2-Step Verification."
Write-Host "Do not enter your regular Gmail password."
Write-Host ""

if ([string]::IsNullOrWhiteSpace($Sender)) {
    $Sender = Read-Host "Sender Gmail address"
}
if ($Sender -notmatch "^[^@\s]+@[^@\s]+\.[^@\s]+$") {
    throw "Enter a valid Gmail address."
}

if ([string]::IsNullOrWhiteSpace($Recipient)) {
    $Recipient = Read-Host "Recipient address (press Enter to use the sender address)"
}
if ([string]::IsNullOrWhiteSpace($Recipient)) {
    $Recipient = $Sender
}
if ($Recipient -notmatch "^[^@\s]+@[^@\s]+\.[^@\s]+$") {
    throw "Enter a valid recipient address."
}

$appPassword = Read-Host "16-digit Gmail app password" -AsSecureString
if ($appPassword.Length -eq 0) {
    throw "The app password is empty."
}

New-Item -ItemType Directory -Path $configDir -Force | Out-Null
$credential = New-Object System.Management.Automation.PSCredential($Sender, $appPassword)
$credential | Export-Clixml -LiteralPath $credentialPath -Force
[ordered]@{
    sender = $Sender
    recipient = $Recipient
    configured_at = (Get-Date).ToString("o")
} | ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding utf8

Write-Host "Configuration saved: $configDir"
Write-Host "The app password is encrypted for the current Windows user."

if (-not $SkipTest) {
    Write-Host "Sending a test email..."
    $now = Get-Date
    & $notifierPath -Success $true -StartedAt $now -FinishedAt (Get-Date) -ExitCode 0 -LogPath "configuration test" -TestMessage
    Write-Host "Test email sent. Check your inbox."
}
