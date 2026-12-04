param(
    [ValidateRange(5, 3600)]
    [int]$Interval = 30
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $pythonw) {
    $python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
    if (-not $python) {
        throw "Python was not found. Install Python 3.10+ and enable Add python.exe to PATH."
    }
    $pythonw = Join-Path (Split-Path -Parent $python) "pythonw.exe"
}
if (-not (Test-Path $pythonw)) {
    throw "pythonw.exe was not found next to python.exe."
}

$dataDir = Join-Path $env:LOCALAPPDATA "StepCodeCreditMonitor"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$logFile = Join-Path $dataDir "watch.log"
$script = Join-Path $scriptDir "stepcode-credit-monitor.py"

& $pythonw $script watch --interval $Interval --quiet *>> $logFile
exit $LASTEXITCODE
