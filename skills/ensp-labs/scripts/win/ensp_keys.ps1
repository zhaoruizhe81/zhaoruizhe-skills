# Bring eNSP to the foreground and send a hotkey (save / start / stop).
# eNSP only honours Ctrl+S / Ctrl+Alt+A when its window is in the foreground,
# and MCP-driven clicks do not open the right-click menu, so hotkeys are the
# only reliable way to start devices and flush the project to disk.
#
#   powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action save
#   powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action start
#   powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action stop
#   $ProjectTopo = Read-Host 'Path to the open .topo'
#   powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action save -Project $ProjectTopo
#
# Actions: save = Ctrl+S (wait ~6s, then print project file time/size if -Project given)
#          start = Ctrl+A then Ctrl+Alt+A (start every device; ARs need ~2 min)
#          stop  = Ctrl+A then Ctrl+Alt+C
# Exit codes: 0 ok, 2 eNSP not running, 3 could not bring to foreground
param(
    [Parameter(Mandatory = $true)][ValidateSet('save', 'start', 'stop')][string]$Action,
    [string]$Process = 'eNSP_Client',
    [int]$Settle = 6,
    [string]$Project = ''
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class FG { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c); [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); }'

$p = Get-Process -Name $Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { Write-Output "NO_WINDOW $Process"; exit 2 }

(New-Object -ComObject Shell.Application).MinimizeAll()
Start-Sleep -Milliseconds 800
[FG]::ShowWindow($p.MainWindowHandle, 3) | Out-Null     # SW_MAXIMIZE
[FG]::SetForegroundWindow($p.MainWindowHandle) | Out-Null
Start-Sleep -Milliseconds 800
if ([FG]::GetForegroundWindow() -ne $p.MainWindowHandle) {
    Write-Output "NOT_FOREGROUND title=$($p.MainWindowTitle)"; exit 3
}

$keys = switch ($Action) {
    'save'  { '^s' }
    'start' { '^a'; '^%a' }
    'stop'  { '^a'; '^%c' }
}
foreach ($k in $keys) {
    [System.Windows.Forms.SendKeys]::SendWait($k)
    Start-Sleep -Milliseconds 400
}
if ($Action -eq 'save') { Start-Sleep -Seconds $Settle }

if ($Project) {
    $f = Get-Item $Project -ErrorAction SilentlyContinue
    if ($f) { Write-Output ("PROJECT {0} {1}B {2}" -f $f.Name, $f.Length, $f.LastWriteTime.ToString('HH:mm:ss')) }
    else { Write-Output "PROJECT_MISSING $Project" }
}
Write-Output "DONE $Action"
