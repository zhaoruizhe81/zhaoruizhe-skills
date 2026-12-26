# Read-only by default. With -RetrySeconds, start the affected AR during the window.
[CmdletBinding()]
param(
    [int]$InterfaceIndex,
    [ValidateRange(0,180)][int]$RetrySeconds = 0,
    [string]$ReadyFile
)
$ErrorActionPreference = 'Stop'
$cards = @(Get-NetAdapter | Where-Object {
    $_.InterfaceDescription -like 'VirtualBox Host-Only*' -and $_.Status -eq 'Up' -and
    (-not $InterfaceIndex -or $_.ifIndex -eq $InterfaceIndex)
})
if ($cards.Count -ne 1) { throw 'Select one active VirtualBox Host-Only adapter with -InterfaceIndex.' }
$idx = $cards[0].ifIndex
$ips = @(Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 | Where-Object AddressState -eq Preferred)
if ($ips.Count -ne 1 -or $ips[0].PrefixLength -ne 24) { throw 'Expected a single IPv4 /24 on the selected adapter.' }
$local = $ips[0].IPAddress
$prefix = $local.Substring(0, $local.LastIndexOf('.') + 1)
Write-Output "host_only=$local/24 interface=$idx"
$log = Join-Path $env:LOCALAPPDATA ('eNSP\Log\VBoxServer_' + (Get-Date -Format 'yyyy-MM-dd') + '.log')
if (Test-Path -LiteralPath $log) {
    Select-String -LiteralPath $log -Pattern 'ST_Booting.*10060' | Select-Object -Last 3 | ForEach-Object { "history=$($_.Line)" }
}
function Show-ControlChannel {
    Get-NetTCPConnection -RemotePort 56789 -ErrorAction SilentlyContinue | Where-Object {
        $_.RemoteAddress.StartsWith($prefix)
    } | ForEach-Object {
        $owner = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        "control=$($_.LocalAddress) -> $($_.RemoteAddress):56789 owner=$owner state=$($_.State)"
    }
}
function Get-FailedNeighbors {
    Get-NetNeighbor -InterfaceIndex $idx -AddressFamily IPv4 -State Unreachable -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress.StartsWith($prefix) -and $_.LinkLayerAddress -eq '00-00-00-00-00-00' }
}
Show-ControlChannel
foreach ($entry in Get-FailedNeighbors) {
    $route = Find-NetRoute -RemoteIPAddress $entry.IPAddress -ErrorAction SilentlyContinue | Where-Object DestinationPrefix
    "unreachable=$($entry.IPAddress) selected_interface=$($route.InterfaceAlias) route=$($route.DestinationPrefix)"
}
if ($RetrySeconds) {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Retry requires elevation.' }
    if (-not (Get-Process eNSP_VBoxServer -ErrorAction SilentlyContinue)) { throw 'Start eNSP first.' }
    Write-Output "Start the AR now. Retrying negative neighbor entries for $RetrySeconds seconds."
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $seen = @{}
    while ($timer.Elapsed.TotalSeconds -lt $RetrySeconds) {
        $failed = @(Get-FailedNeighbors)
        foreach ($entry in $failed) { $seen[$entry.IPAddress] = $true }
        if ($failed.Count) {
            $failed | Remove-NetNeighbor -Confirm:$false -ErrorAction Stop
        }
        if ($ReadyFile) {
            [void](New-Item -ItemType File -Path $ReadyFile)
            $ReadyFile = ''
        }
        Start-Sleep -Milliseconds 170
    }
    Write-Output ('retry_candidates=' + ($seen.Keys -join ','))
    Show-ControlChannel
    Write-Output 'Check VRP with forge doctor. TCP alone does not verify startup.'
}
