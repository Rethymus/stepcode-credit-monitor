param(
    [switch]$RemoveLogs
)

$ErrorActionPreference = "Stop"
$taskName = "StepCodeCreditMonitorWatch"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue

if ($task) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Host "Removed scheduled task: $taskName"
} else {
    Write-Host "Scheduled task was not installed: $taskName"
}

if ($RemoveLogs) {
    $dataDir = Join-Path $env:LOCALAPPDATA "StepCodeCreditMonitor"
    if (Test-Path $dataDir) {
        Remove-Item -LiteralPath $dataDir -Recurse -Force
        Write-Host "Removed local data directory: $dataDir"
    }
} else {
    Write-Host "Logs were kept. Use -RemoveLogs to delete them."
}
