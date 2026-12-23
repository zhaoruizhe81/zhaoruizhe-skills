# Timed capture on the eNSP VirtualBox host-only link with tshark (no admin needed).
# eNSP device VMs talk to each other through UDP tunnels on the host-only network
# (192.168.56.0/24): every frame is a bare Ethernet frame inside a UDP packet
# (dst port 10000+ = one GE port). Wireshark cannot decode that inner frame, so
# capture everything with "-f udp" and post-process on the mac:
#   python3 ensp-forge/tools/unwrap_pcap.py raw.pcap outdir project.topo
# BPF filters like "udp port 67" never match the inner DHCP/OSPF; filter after unwrap.
#
#   powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -List
#   powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -Iface $Iface -Seconds 50 -Out $CapturePath -Wait
#
# Run -List and pass the index of the VirtualBox host-only adapter.
# Trigger traffic from the eNSP GUI while it records (PC: Static -> Apply -> DHCP -> Apply).
# Default records in the background and prints the tshark pid.
# Exit codes: 0 ok, 2 tshark not found
param(
    [switch]$List,
    [int]$Iface,
    [int]$Seconds = 50,
    [string]$Out = (Join-Path ([IO.Path]::GetTempPath()) 'ensp\cap\raw.pcap'),
    [switch]$Wait,
    [string]$Tshark
)
$ErrorActionPreference = 'Stop'
if (-not $Tshark) {
    $Tshark = (Get-Command tshark.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $Tshark) {
        $appKey = 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Wireshark.exe'
        foreach ($hive in 'HKCU:', 'HKLM:') {
            $key = Get-Item -LiteralPath (Join-Path $hive $appKey) -ErrorAction SilentlyContinue
            if (-not $key) { continue }
            $exe = $key.GetValue('')
            if (-not $exe) { continue }
            $candidate = Join-Path (Split-Path -Parent $exe.Trim('"')) 'tshark.exe'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $Tshark = $candidate; break }
        }
    }
    if (-not $Tshark -and $env:ProgramFiles) {
        $Tshark = Join-Path $env:ProgramFiles 'Wireshark\tshark.exe'
    }
}
if (-not $Tshark -or -not (Test-Path -LiteralPath $Tshark -PathType Leaf)) {
    Write-Output 'NO_TSHARK tshark.exe not found; pass -Tshark'; exit 2
}

if ($List) { & $Tshark -D; exit $LASTEXITCODE }
if ($Iface -lt 1) { Write-Output 'NO_IFACE run -List and pass the adapter index with -Iface'; exit 2 }

$Out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
New-Item -ItemType Directory -Force -Path (Split-Path $Out) | Out-Null
$p = Start-Process -FilePath $Tshark -ArgumentList '-i', "$Iface", '-a', "duration:$Seconds", '-f', 'udp', '-w', ('"{0}"' -f $Out) -WindowStyle Hidden -PassThru
Write-Output "CAPTURE pid=$($p.Id) iface=$Iface seconds=$Seconds out=$Out"
if ($Wait) {
    $p.WaitForExit()
    if ($p.ExitCode -ne 0) { Write-Output "CAPTURE_FAIL exit=$($p.ExitCode)"; exit 1 }
    $f = Get-Item $Out -ErrorAction SilentlyContinue
    if ($f) { Write-Output "DONE $($f.Length)B $Out" } else { Write-Output "NO_FILE $Out"; exit 1 }
}
