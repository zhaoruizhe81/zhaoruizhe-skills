# Only terminate the explicitly designated test process. Never follow a
# respawn or stop another PacketTracer process to make a global count zero.
[CmdletBinding(PositionalBinding=$false)]
param(
    [Alias('TestProcessId')][int]$ProcessId,
    [switch]$Force,
    [ValidateRange(1, 20)][int]$WaitSec = 5
)
$ErrorActionPreference = 'Stop'
if ($ProcessId -le 0 -or -not $Force) { 'ERR=REQUIRE -ProcessId <test PID> -Force'; exit 1 }
try {
    $target = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $target) { throw "NO-PROCESS PID=$ProcessId" }
    # Hold the process handle across validation, termination and wait.
    $null = $target.Handle
    if ($target.ProcessName -ine 'PacketTracer' -or $target.HasExited) { throw "NOT-PT PID=$ProcessId" }
    $target.Kill()
    if (-not $target.WaitForExit($WaitSec * 1000)) { throw "TIMEOUT PID=$ProcessId" }
    "STOPPED PID=$ProcessId"
} catch { "ERR=$($_.Exception.Message)"; exit 2 }
exit 0
