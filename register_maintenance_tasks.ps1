$ErrorActionPreference = "Stop"

$projectRoot = "C:\Users\SAMSUNG\2trading"
$scriptPath = Join-Path $projectRoot "scheduled_maintenance.ps1"
$actionWeekly = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument ('-NoProfile -ExecutionPolicy Bypass -File "{0}" -Mode earnings-refresh' -f $scriptPath) `
    -WorkingDirectory $projectRoot
$weeklyTrigger = New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek Sunday -At "12:00"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 6)

Register-ScheduledTask -TaskName "2trading Best5 Weekly Earnings Refresh" `
    -Action $actionWeekly -Trigger $weeklyTrigger -Settings $settings -Force | Out-Null

# New-ScheduledTaskTrigger에는 '매월 첫째 일요일' 표현이 없어 schtasks의
# MONTHLY/FIRST 조합으로 정확한 달력 규칙을 만든 뒤 공통 설정을 적용한다.
$monthlyCommand = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{0}" -Mode parity' -f $scriptPath
& schtasks.exe /Create /TN "2trading Best5 Monthly Parity Check" /TR $monthlyCommand `
    /SC MONTHLY /MO FIRST /D SUN /ST 14:00 /F | Out-Null
Set-ScheduledTask -TaskName "2trading Best5 Monthly Parity Check" -Settings $settings | Out-Null

Get-ScheduledTask -TaskName "2trading Best5 Weekly Earnings Refresh", "2trading Best5 Monthly Parity Check" |
    Select-Object TaskName, State
