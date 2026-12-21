# Match native windows, including device windows not reported by MainWindowTitle.
param(
    [Parameter(Mandatory)][string]$Like,
    [ValidateRange(0, 20000)][int]$SettleMs = 700,
    [ValidateRange(0, 25)][int]$RetrySec = 5
)
$ErrorActionPreference = 'Stop'
try {
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    $target = Find-PtWindow $Like $RetrySec
    Set-PtForeground $target $SettleMs
    Assert-PtWindow $target $Like -Foreground
    Write-PtWindow $target
} catch { "ERR=$($_.Exception.Message)"; exit 1 }
exit 0
