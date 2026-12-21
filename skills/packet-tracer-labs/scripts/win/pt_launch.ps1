# Start one unambiguous version. PT 9 drops file arguments, so open separately.
param(
    [string]$Preferred = '9.0.1',
    [ValidateRange(1, 25)][int]$WaitSec = 24
)
$ErrorActionPreference = 'Stop'

function Find-PtExe([string]$Version) {
    if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "BAD-VERSION expected major.minor.patch, got '$Version'" }
    $roots = Get-ChildItem -LiteralPath $env:ProgramFiles -Directory -Filter 'Cisco Packet Tracer*'
    $candidates = @(foreach ($root in $roots) {
        $file = Get-Item -LiteralPath (Join-Path $root.FullName 'bin\PacketTracer.exe') -ErrorAction SilentlyContinue
        if ($file -isnot [IO.FileInfo]) { continue }
        # Prefer the binary's version. Some installers only version the directory.
        $release = [regex]::Match([string]$file.VersionInfo.ProductVersion, '^\s*(\d+\.\d+\.\d+)(?:\.\d+)?(?:\s.*)?$').Groups[1].Value
        $folder = [regex]::Match($root.Name, '^Cisco Packet Tracer (\d+\.\d+\.\d+)(?:\.\d+)?$').Groups[1].Value
        if ($release -and $folder -and $release -ne $folder) { continue }
        if ($release -eq $Version -or (-not $release -and $folder -eq $Version)) { $file.FullName }
    })
    if ($candidates.Count -eq 0) { throw "NO-EXE VERSION=$Version" }
    if ($candidates.Count -gt 1) { throw "AMBIGUOUS VERSION=$Version COUNT=$($candidates.Count)" }
    return $candidates[0]
}

try {
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    $exe = Find-PtExe $Preferred
    $existing = @(Get-Process -Name PacketTracer -ErrorAction SilentlyContinue)
    if ($existing.Count) {
        # A slow cold start can surface a failure after the first call timed out.
        Assert-PtStartup @(Get-PtWindows)
        throw "ALREADY-RUNNING PID=$($existing.Id -join ',')"
    }

    # A GUI child inheriting the MCP output pipes would hold the request open.
    $process = Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe) `
        -RedirectStandardOutput (Join-Path $PSScriptRoot 'pt.out.log') `
        -RedirectStandardError (Join-Path $PSScriptRoot 'pt.err.log') -PassThru
    "EXE=$exe"
    "PID=$($process.Id)"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $candidate = $null
    while ($true) {
        if ($process.HasExited) { throw "PROCESS-EXITED PID=$($process.Id)" }
        $windows = @(Get-PtWindows)
        Assert-PtStartup $windows $process.Id
        $main = Get-PtMain $windows $candidate
        if ($main) {
            if ($main.ProcessId -ne $process.Id) { throw "WRONG-PROCESS PID=$($main.ProcessId)" }
            if ($candidate -and $windows.Count -eq 1 -and [PtCtl.Native]::IsWindowEnabled($main.Handle)) {
                "COUNT=$(@(Get-Process -Name PacketTracer).Count)"
                "HWND=$($main.Handle)"
                "TITLE=$($main.Title)"
                exit 0
            }
            $candidate = $main
        }
        # Include a final snapshot at the deadline instead of reporting stale titles.
        if ($watch.Elapsed.TotalSeconds -ge $WaitSec) { break }
        Start-Sleep -Milliseconds 350
    }
    throw "NOWINDOW PID=$($process.Id) TITLES=[$($windows.Title -join ' | ')]"
} catch { "ERR=$($_.Exception.Message)"; exit 1 }
