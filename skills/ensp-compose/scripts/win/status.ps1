# One-shot health check of the eNSP box: client process, running VirtualBox VMs,
# listening console ports (2000+ in .topo device order) and free memory.
#   powershell -ExecutionPolicy Bypass -File status.ps1
#   powershell -ExecutionPolicy Bypass -File status.ps1 -From 2000 -To 2017
# 11 VMs need ~8 GB; on a 16 GB box eNSP_Client has crashed once under that load,
# so save + Ctrl+S right after any important change.
param(
    [int]$From = 2000,
    [int]$To = 2020,
    [string]$VBox
)
$ErrorActionPreference = 'SilentlyContinue'
if (-not $VBox) {
    $VBox = (Get-Command VBoxManage.exe -CommandType Application | Select-Object -First 1).Source
    if (-not $VBox) {
        $installDir = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Oracle\VirtualBox').InstallDir
        if ($installDir) { $VBox = Join-Path $installDir 'VBoxManage.exe' }
    }
}
$p = Get-Process eNSP_Client
Write-Output ("ensp_pid=" + (($p | ForEach-Object { $_.Id }) -join ','))
Write-Output ("responding=" + (($p | ForEach-Object { $_.Responding }) -join ','))
if ($VBox -and (Test-Path -LiteralPath $VBox -PathType Leaf)) {
    $vms = @(& $VBox list runningvms)
    if ($LASTEXITCODE -eq 0) { Write-Output ("vms=" + $vms.Count) }
    else { Write-Output 'vms=unknown (VBoxManage failed)' }
} else {
    Write-Output 'vms=unknown (VBoxManage.exe not found; pass -VBox)'
}
$ports = Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -ge $From -and $_.LocalPort -le $To } |
    Select-Object -ExpandProperty LocalPort | Sort-Object -Unique
Write-Output ("listen=" + ($ports -join ','))
$os = Get-CimInstance Win32_OperatingSystem
Write-Output ("free_gb=" + [math]::Round($os.FreePhysicalMemory / 1MB, 1) + " total_gb=" + [math]::Round($os.TotalVisibleMemorySize / 1MB, 1))
