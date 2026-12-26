param([string]$Target='8.2.0')
$ErrorActionPreference='Stop'
. "$PSScriptRoot/pt_windows.ps1"
$session = (Get-Process -Id $PID).SessionId
$issues = @()
$installs = @(foreach ($root in Get-ChildItem -LiteralPath $env:ProgramFiles -Directory -Filter 'Cisco Packet Tracer*') {
    $file = Get-Item -LiteralPath (Join-Path $root.FullName 'bin/PacketTracer.exe') -ErrorAction SilentlyContinue
    if ($file) { [pscustomobject]@{exe=$file.FullName;version=$file.VersionInfo.ProductVersion} }
})
$matching = @($installs | Where-Object { $_.version -match ('^'+[regex]::Escape($Target)+'\.\d+$') })
if ($matching.Count -ne 1) { $issues+='INSTALLATION' }
$interactive = $session -gt 0 -and [Environment]::UserInteractive -and [PtCtl.Native]::GetForegroundWindow() -ne 0
if (!$interactive) { $issues+='NO-INTERACTIVE-DESKTOP' }
$procs = @(Get-Process -Name PacketTracer -ErrorAction SilentlyContinue | ForEach-Object {
    [pscustomobject]@{pid=$_.Id;session=$_.SessionId;exe=$_.Path}
})
$windows = @(foreach ($w in Get-PtWindows) {
    $path=$null
    if ($w.Title.StartsWith('Cisco Packet Tracer - ')) { $path=$w.Title.Substring('Cisco Packet Tracer - '.Length) }
    $dialog=($null -eq $path -and $w.Title -cne 'Cisco Packet Tracer')
    [pscustomobject]@{pid=$w.ProcessId;hwnd=$w.Handle.ToInt64();title=$w.Title;project=$path;dialog=$dialog;
        foreground=($w.Handle -eq [PtCtl.Native]::GetForegroundWindow())}
})
if ($procs.Count) { $issues+='ALREADY-RUNNING' }
if (@($windows | Where-Object {$_.dialog}).Count) { $issues+='DIALOG' }
@{schema=1;target=$Target;installations=$installs;session=$session;interactive=$interactive;processes=$procs;
    windows=$windows;issues=$issues;checked_at=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 5 -Compress
