# Invoke a unique enabled UIA element inside one native PT window. -Index is
# zero based and must be explicit to choose among multiple enabled controls.
param(
    [Parameter(Mandatory)][string]$Like,
    [Parameter(Mandatory)][string]$Name,
    [string]$AutoId = '',
    [ValidateSet('invoke','toggle','expand','setvalue','focus','click')][string]$Action = 'invoke',
    [string]$Value = '',
    [ValidateRange(0, 2147483647)][int]$Index = -1,
    [ValidateRange(1, 25)][int]$TimeoutSec = 8,
    [ValidateRange(0, 20000)][int]$GraceMs = 2500
)
$ErrorActionPreference = 'Stop'
$job = $null
try {
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    . (Join-Path $PSScriptRoot 'pt_automation.ps1')
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $target = Find-PtWindow $Like $TimeoutSec
    $job = Start-PtAction $target @{
        Like=$Like; Name=$Name; AutoId=$AutoId; Index=$Index; Action=$Action; Value=$Value
    }
    while (-not $job.State.Acting -and -not $job.Async.IsCompleted) {
        if ($watch.Elapsed.TotalSeconds -ge $TimeoutSec) { throw "TIMEOUT name='$Name'" }
        Start-Sleep -Milliseconds 100
    }
    if (-not $job.Async.AsyncWaitHandle.WaitOne($GraceMs)) {
        "PENDING action=$Action name='$Name' window='$Like'"
        exit 4
    }
    Receive-PtAction $job
} catch { "ERR=$($_.Exception.Message)"; exit 3 }
finally { if ($job) { Stop-PtAction $job } }
exit 0
