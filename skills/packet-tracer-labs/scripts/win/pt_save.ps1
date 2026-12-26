# A title match alone cannot prove a save. Pin the main window before Ctrl+S,
# then require a stable, nonempty file with a new timestamp or different bytes.
param(
    [Parameter(Mandatory)][string]$Path,
    [ValidateRange(0, 20000)][int]$SettleMs = 2500,
    [int]$ExpectedProcessId,
    [long]$ExpectedHandle
)
$ErrorActionPreference = 'Stop'

function Assert-SaveTarget($Expected, [switch]$Foreground, [switch]$WhileSaving) {
    $windows = @(Get-PtWindows)
    $main = Get-PtMain $windows $Expected
    if (-not $main) { throw 'NOWINDOW' }
    if (-not (Test-PtTitle $main.Title $full)) { throw "WRONG-PROJECT PATH=$full TITLE=[$($main.Title)]" }
    if ($WhileSaving -and $windows.Count -gt 1) {
        # The progress server has its own PT PID. Any other visible window
        # still fails immediately, even alongside a legitimate progress bar.
        $windows = @($windows | Where-Object { -not (Test-PtSaveProgress $_) })
        if ($windows.Count -eq 1) { return }
    }
    Assert-PtClear $windows $main
    if ($Foreground -and [PtCtl.Native]::GetForegroundWindow() -ne $main.Handle) { throw 'NOT-FOREGROUND' }
    return $main
}

function Get-FileState([string]$FilePath) {
    # Hold a read-only share while hashing so a concurrent writer cannot leave
    # us with a digest of a half-written file and a different file's timestamp.
    $stream = [IO.File]::Open($FilePath, 'Open', 'Read', 'Read')
    try {
        $hash = (Get-FileHash -InputStream $stream -Algorithm SHA256).Hash
        $stamp = [IO.File]::GetLastWriteTimeUtc($FilePath)
        return [pscustomobject]@{ Hash=$hash; Stamp=$stamp; Size=$stream.Length }
    } finally { $stream.Dispose() }
}

try {
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    $full = Resolve-PtPath $Path
    $target = Assert-SaveTarget (Get-PtOwner $ExpectedProcessId $ExpectedHandle)
    $ws = New-Object -ComObject WScript.Shell
    Set-PtForeground $target 700
    $before = Get-FileState $full
    $null = Assert-SaveTarget $target -Foreground
    $ws.SendKeys('^s')
    Write-PtWindow $target

    $watch = [Diagnostics.Stopwatch]::StartNew()
    $limitMs = [Math]::Min(24000, $SettleMs + 10000)
    $first = $null
    while ($true) {
        Start-Sleep -Milliseconds 200
        $ready = Assert-SaveTarget $target -WhileSaving
        if ($watch.ElapsedMilliseconds -ge $limitMs) { throw "TIMEOUT waiting for save PATH=$full" }
        if (-not $ready) { $first = $null; continue }
        if ($watch.ElapsedMilliseconds -lt $SettleMs) { continue }
        if (-not $first) {
            $first = Get-FileState $full
            $recheckAt = $watch.ElapsedMilliseconds + 350
            continue
        }
        if ($watch.ElapsedMilliseconds -lt $recheckAt) { continue }
        $after = Get-FileState $full
        # A late progress bar invalidates both samples. Require a fresh pair
        # and a fully clear, enabled main window after the final read.
        if (Assert-SaveTarget $target -WhileSaving) { break }
        $first = $null
    }
    if ($after.Size -eq 0 -or $first.Stamp -ne $after.Stamp -or $first.Hash -ne $after.Hash) { throw 'UNSTABLE-FILE' }
    "SIZE=$($after.Size)"
    "MTIME=$($after.Stamp.ToLocalTime().ToString('HH:mm:ss'))"
    $changed = $after.Stamp -gt $before.Stamp -or $after.Hash -ne $before.Hash
    "CHANGED=$changed"
    if (-not $changed) { 'ERR=UNCHANGED'; exit 3 }
} catch { "ERR=$($_.Exception.Message)"; exit 1 }
exit 0
