param(
    [ValidateRange(5, 3600)]
    [int]$Interval = 30
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $scriptDir "stepcode-credit-monitor.py"
$notify = Join-Path $scriptDir "notify.ps1"
$runner = Join-Path $scriptDir "run-watch.ps1"
$taskName = "StepCodeCreditMonitorWatch"

foreach ($required in @($script, $notify, $runner)) {
    if (-not (Test-Path $required)) {
        throw "Required file is missing: $required"
    }
}

$python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $python) {
    throw "Python was not found. Install Python 3.10+ and enable Add python.exe to PATH."
}

Write-Host "Running read-only doctor check..."
& $python $script doctor
if ($LASTEXITCODE -ne 0) {
    throw "Doctor check failed. Log in to the Step Code desktop app, then run doctor manually."
}

$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -Interval {1}' -f $runner, $Interval
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments -WorkingDirectory $scriptDir
$user = "$env:USERDOMAIN\$env:USERNAME"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Description "Unofficial Step Code credit campaign monitor. Uses the current user's local login state only." `
    -Force | Out-Null

Start-ScheduledTask -TaskName $taskName
Write-Host "Installed scheduled task: $taskName"
Write-Host "Poll interval: $Interval seconds"
Write-Host "Log: $env:LOCALAPPDATA\StepCodeCreditMonitor\watch.log"
