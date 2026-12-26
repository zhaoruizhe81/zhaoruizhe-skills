# Capture a screen region to PNG and upload it to the mac file bridge (bridge.py).
# Used to turn PC "Command" tab output (ipconfig / ping) and Wireshark windows
# into evidence images without pushing big base64 through the MCP channel.
#
#   powershell -ExecutionPolicy Bypass -File shot_upload.ps1 -Name pc_ping.png `
#       -X 568 -Y 245 -W 787 -H 540 -Mac $BridgeAddress
#   # full screen (1920x1080): -X 0 -Y 0 -W 1920 -H 1080
#   # capture only, no upload: omit -Mac
#
# The PC dialog in eNSP (1920x1080, maximized) always sits at (568,245)-(1355,785),
# so the default region is that dialog. Output defaults to ensp\cap under the system temp directory.
# Exit codes: 0 ok, 2 save failed, 3 upload failed
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [int]$X = 568, [int]$Y = 245, [int]$W = 787, [int]$H = 540,
    [string]$Dir = (Join-Path ([IO.Path]::GetTempPath()) 'ensp\cap'),
    [string]$Mac = ''
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$path = Join-Path $Dir $Name
$bmp = New-Object System.Drawing.Bitmap $W, $H
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($X, $Y, 0, 0, $bmp.Size)
$g.Dispose()
try { $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png) }
catch { Write-Output "SAVE_FAIL $($_.Exception.Message)"; $bmp.Dispose(); exit 2 }
$bmp.Dispose()
$size = (Get-Item $path).Length
Write-Output "SAVED $path ${size}B"

if ($Mac) {
    try {
        $r = Invoke-WebRequest -Method POST -InFile $path -Uri ("http://{0}/upload?name={1}" -f $Mac, $Name) -TimeoutSec 20
        Write-Output "UPLOADED $($r.StatusCode)"
    }
    catch { Write-Output "UPLOAD_FAIL $($_.Exception.Message)"; exit 3 }
}
