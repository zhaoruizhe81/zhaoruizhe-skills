# Timed capture on the eNSP VirtualBox host-only link with tshark (no admin needed).
# eNSP device VMs talk to each other through UDP tunnels on the host-only network
# (192.168.56.0/24): every frame is a bare Ethernet frame inside a UDP packet
# (dst port 10000+ = one GE port). Wireshark cannot decode that inner frame, so
# capture everything with "-f udp" and post-process on the mac:
#   python3 ensp-forge/tools/unwrap_pcap.py raw.pcap outdir project.topo
# BPF filters like "udp port 67" never match the inner DHCP/OSPF; filter after unwrap.
#
#   powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -List
#   powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -Iface 5 -Seconds 50 -Out D:\ensp\cap\all_raw.pcap
#   powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -Seconds 90 -Out D:\ensp\cap\br.pcap -Wait
#
# Interface index: run -List and pick the VirtualBox host-only adapter
# (e.g. "5 \Device\...NdisLw...ipf" described as the VirtualBox Ethernet).
# Trigger traffic from the eNSP GUI while it records (PC: Static -> Apply -> DHCP -> Apply).
# Default records in the background and prints the tshark pid.
# Exit codes: 0 ok, 2 tshark not found
param(
    [switch]$List,
    [int]$Iface = 5,
    [int]$Seconds = 50,
    [string]$Out = 'D:\ensp\cap\raw.pcap',
    [switch]$Wait
)
$ErrorActionPreference = 'Stop'
$ts = 'C:\Program Files\Wireshark\tshark.exe'
if (-not (Test-Path $ts)) { Write-Output "NO_TSHARK $ts"; exit 2 }

if ($List) { & $ts -D; exit 0 }

New-Item -ItemType Directory -Force -Path (Split-Path $Out) | Out-Null
$p = Start-Process -FilePath $ts -ArgumentList '-i', "$Iface", '-a', "duration:$Seconds", '-f', 'udp', '-w', $Out -WindowStyle Hidden -PassThru
Write-Output "CAPTURE pid=$($p.Id) iface=$Iface seconds=$Seconds out=$Out"
if ($Wait) {
    $p.WaitForExit()
    $f = Get-Item $Out -ErrorAction SilentlyContinue
    if ($f) { Write-Output "DONE $($f.Length)B $Out" } else { Write-Output "NO_FILE $Out"; exit 1 }
}
