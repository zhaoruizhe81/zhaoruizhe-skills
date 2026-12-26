# eNSP A1, 1920x1080 at 100%, topology maximized. Supply the PSK through the environment.
param([string]$Name='HQ-STA', [int]$X=770, [int]$Y=873,
      [int]$Row=1, [ipaddress]$Target='200.1.2.2', [ipaddress]$Gateway='192.168.50.254', [switch]$Connected,
      [switch]$Wired, [switch]$Close, [Parameter(Mandatory=$true)][string]$Out)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
if (-not ('StaNative' -as [type])) {
Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
using System.Text;
public class StaNative {
 [DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h,out uint pid);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern int GetWindowText(System.IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] public static extern void mouse_event(uint f,int x,int y,int data,int extra);
}
'@
}
$app=@(Get-Process eNSP_Client)
if($app.Count -ne 1 -or [Windows.Forms.Screen]::PrimaryScreen.Bounds.Size.ToString() -ne '{Width=1920, Height=1080}') {throw 'Expected one eNSP window on 1920x1080'}
if((Test-Path $Out) -or $Row -lt 1 -or $Row -gt 5){throw 'Check output path and VAP row'}
function Assert-Window([string]$title){
    $h=[StaNative]::GetForegroundWindow()
    [uint32]$owner=0
    [void][StaNative]::GetWindowThreadProcessId($h,[ref]$owner)
    $s=[Text.StringBuilder]::new(256)
    [void][StaNative]::GetWindowText($h,$s,256)
    if($owner -ne $app[0].Id -or ($title -and $s.ToString() -ne $title)){throw "Unexpected foreground window: $s"}
}
function Click-Point($a,$b,$count=1){
    [Windows.Forms.Cursor]::Position=[Drawing.Point]::new($a,$b)
    Start-Sleep -Milliseconds 150
    1..$count | ForEach-Object { [StaNative]::mouse_event(6,0,0,0,0);Start-Sleep -Milliseconds 80 }
    Start-Sleep -Milliseconds 500
}
$w=New-Object -ComObject WScript.Shell
if(-not $w.AppActivate($app[0].Id)){throw 'Cannot focus eNSP'}
Start-Sleep -Milliseconds 400
Assert-Window ''
if($app[0].MainWindowTitle -ne $Name){Click-Point $X $Y 2;Start-Sleep 1}
Assert-Window $Name
if(-not ($Connected -or $Wired)){
    if($env:ENSP_STA_PSK -notmatch '^[\x20-\x7e]{8,63}$'){throw 'Set ENSP_STA_PSK (8-63 printable ASCII characters)'}
    Click-Point 625 300
    Click-Point 693 (601+17*($Row-1)) 2
    Assert-Window 'Account'
    Click-Point 927 524
    Assert-Window 'Account'
    $w.SendKeys(($env:ENSP_STA_PSK -replace '([+^%~(){}\[\]])','{$1}')+'{ENTER}')
    Start-Sleep 20
}
Assert-Window $Name
Click-Point 705 300
Click-Point 811 566
$commands=@('ipconfig',"ping $Target")
if(-not $Wired){ $commands=@("ping $Gateway")+$commands }
foreach($cmd in $commands){
    Assert-Window $Name
    $w.SendKeys($cmd+'{ENTER}')
    if($cmd -eq 'ipconfig'){Start-Sleep 1}else{Start-Sleep 12}
}
Assert-Window $Name
$bmp=[Drawing.Bitmap]::new(787,540)
$g=[Drawing.Graphics]::FromImage($bmp)
try { $g.CopyFromScreen(568,245,0,0,$bmp.Size);$bmp.Save($Out,[Drawing.Imaging.ImageFormat]::Png) }
finally { $g.Dispose();$bmp.Dispose() }
if($Close){Assert-Window $Name;Click-Point 1329 258}
Write-Output "Captured $Out. Verify packet loss and run forge accept."
