# Each action is bound to the original PT main window, the working copy and the foreground child.
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.IO;
using System.Text;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class PtShot {
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h,IntPtr dc,int flags);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h,uint msg,IntPtr w,IntPtr l);
  static byte[] BE(uint n) { return new byte[] {(byte)(n>>24),(byte)(n>>16),(byte)(n>>8),(byte)n}; }
  // Embed an ASCII correlation tag without re-encoding pixels or changing the visible image.
  public static void Write(Bitmap b, string path, string tag) {
    using(var ms=new MemoryStream()) using(var dst=new FileStream(path, FileMode.CreateNew)) {
      b.Save(ms,ImageFormat.Png); var raw=ms.ToArray();
      var data=Encoding.ASCII.GetBytes("tEXtpt-compose\0"+tag); uint crc=0xffffffff;
      foreach(byte x in data) {crc^=x; for(int i=0;i<8;i++)crc=(crc>>1)^((crc&1)==1?0xedb88320u:0);}
      dst.Write(raw,0,33);dst.Write(BE((uint)data.Length-4),0,4);dst.Write(data,0,data.Length);
      dst.Write(BE(~crc),0,4);dst.Write(raw,33,raw.Length-33);
    }
  }
  // Quick convergence hint only. The independent image checker counts and classifies all endpoints.
  public static int Green(Bitmap b) {
    int w=b.Width,h=b.Height; var p=new int[w*h];
    var info=b.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
    try { Marshal.Copy(info.Scan0,p,0,p.Length); } finally { b.UnlockBits(info); }
    int count=0;
    for(int i=0;i<p.Length;i++) { int v=p[i],g=(v>>8)&255; p[i]=(g>120&&g>((v>>16)&255)+60&&g>(v&255)+60)?1:0; }
    for(int y=2;y<h-2;y++)for(int x=2;x<w-2;x++) {
      int n=y*w+x; if(p[n]!=1)continue;
      bool ok=true;for(int j=-2;j<=2;j++)for(int k=-2;k<=2;k++)if(p[n+j*w+k]!=1)ok=false;
      if(ok){ count++; for(int j=-2;j<=Math.Min(10,h-y-1);j++)for(int k=-2;k<=Math.Min(10,w-x-1);k++)p[n+j*w+k]=0; }
    }
    return count;
  }
}
'@

function Get-LiveWindow([string]$Title='') {
    $all=@(Get-PtWindows)
    $root=Get-PtMain $all $script:owner
    if (!(Test-PtTitle $root.Title $script:project)) {throw 'WRONG-PROJECT'}
    # The activity instructions are a second top-level PT window. Pin it separately.
    if ([IO.Path]::GetExtension($script:project) -ieq '.pka') {
        $panel=@($all | Where-Object { $_.Handle -eq $script:activityHandle -and $_.ProcessId -eq $root.ProcessId -and $_.Title -cmatch '^PT Activity(:|$)' })
        if ($panel.Count -ne 1) {throw 'ACTIVITY-CHANGED'}
        $all=@($all | Where-Object {$_.Handle -ne $script:activityHandle})
    }
    $fg=[PtCtl.Native]::GetForegroundWindow()
    if (!$Title) {
        Assert-PtClear $all $root
        if ($root.Handle -ne $fg) {throw 'NOT-FOREGROUND'}
        return $root
    }
    $other=@($all | Where-Object { $_.Handle -ne $root.Handle })
    if ($other.Count -ne 1 -or $other[0].ProcessId -ne $root.ProcessId -or
        $other[0].Title -cne $Title -or $other[0].Handle -ne $fg) {throw "UNEXPECTED-WINDOW expected=$Title found=$($all.Title)"}
    return $other[0]
}
function Get-Control($Window,[string]$Field,[string]$Text) {
    $ae=[Windows.Automation.AutomationElement]
    $root=$ae::FromHandle($Window.Handle)
    $prop=if ($Field -eq 'class') {$ae::ClassNameProperty} else {$ae::NameProperty}
    $matchesFound=@($root.FindAll(4,[Windows.Automation.PropertyCondition]::new($prop,$Text)) | Where-Object {
        !$_.Current.IsOffscreen -and $_.Current.BoundingRectangle.Width -gt 0 -and
        ($Field -eq 'class' -or $_.Current.ClassName -cne 'QTabBar')
    })
    if ($matchesFound.Count -gt 1) {throw "AMBIGUOUS $Text"}
    if ($matchesFound.Count) {return $matchesFound[0]}
}
function Invoke-Point([string]$Title,$X,$Y) {
    $w=Get-LiveWindow $Title
    if (![PtCtl.Native]::Click($w,[int]$X,[int]$Y)) {throw "CLICK-BLOCKED $Title"}
    Start-Sleep -Milliseconds 160
}
function Invoke-Control([string]$Title,$Control) {
    if (!$Control) {throw "CONTROL-NOT-FOUND $Title"}
    $r=$Control.Current.BoundingRectangle
    Invoke-Point $Title ($r.Left+$r.Width/2) ($r.Top+$r.Height/2)
}
function Get-Bounds($Window) {
    $rect=New-Object PtCtl.Native+Rect
    if (![PtCtl.Native]::GetWindowRect($Window.Handle,[ref]$rect)) {throw 'WINDOW-BOUNDS'}
    return $rect
}
function Get-Canvas {
    $canvas=Get-Control (Get-LiveWindow) class 'CLogicalWorkspace'
    if (!$canvas) {throw 'NO-LOGICAL-WORKSPACE'}
    return $canvas.Current.BoundingRectangle
}
function Get-Snapshot([string]$Title='') {
    $w=Get-LiveWindow $Title
    $r=Get-Bounds $w
    $bmp=[Drawing.Bitmap]::new(($r.Right-$r.Left),($r.Bottom-$r.Top))
    try {
        $g=[Drawing.Graphics]::FromImage($bmp)
        try {
            $dc=$g.GetHdc()
            try {if (![PtShot]::PrintWindow($w.Handle,$dc,2)){throw 'PRINT-WINDOW'}} finally {$g.ReleaseHdc($dc)}
        } finally {$g.Dispose()}
        if ((Get-LiveWindow $Title).Handle -ne $w.Handle) {throw 'WINDOW-CHANGED'}
        if ($Title) {return $bmp.Clone()}
        $a=Get-Canvas
        return $bmp.Clone([Drawing.Rectangle]::new(($a.Left-$r.Left),($a.Top-$r.Top),$a.Width,$a.Height),$bmp.PixelFormat)
    } finally {$bmp.Dispose()}
}
function Save-Frame($Bitmap,[string]$Name,[string]$Record='canvas') {
    $path=Join-Path $script:result $Name
    $tag="$($job.run_id)|$($job.plan_sha256)|$($script:hash)|$Name|$Record"
    [PtShot]::Write($Bitmap,$path,$tag)
    return @{file=$Name;sha256=(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()}
}
function Invoke-Forward {
    Invoke-Control '' (Get-Control (Get-LiveWindow) name 'Fast Forward Time (Alt+D)')
    Start-Sleep -Milliseconds 450
}
function Wait-Canvas([string]$Phase) {
    $until=[DateTime]::UtcNow.AddSeconds(30)
    $passes=0
    do {
        if ($passes -lt 3) {Invoke-Forward} else {Start-Sleep -Milliseconds 800}
        $passes++
        $b=Get-Snapshot
        try {
            if ([PtShot]::Green($b) -ge $job.endpoints -or [DateTime]::UtcNow -ge $until) {
                return Save-Frame $b "$Phase-topology.png"
            }
        } finally {$b.Dispose()}
    } while ($true)
}
function Invoke-PowerCycle {
    Invoke-Control '' (Get-Control (Get-LiveWindow) name 'Power Cycle Devices (Alt+S)')
    Start-Sleep -Milliseconds 450
    $title='Reset Network? -- Cisco Packet Tracer'
    $win=Get-LiveWindow $title
    $yes=Get-Control $win name 'Yes'
    if (!$yes) {$yes=Get-Control $win name '&Yes'}
    Invoke-Control $title $yes
    Start-Sleep -Milliseconds 700
    $null=Get-LiveWindow
}
function Open-Terminal($Device) {
    $title=$Device.name
    $canvas=Get-Canvas
    if (!$title -or $Device.x -lt 0 -or $Device.y -lt 0 -or $Device.x -ge $canvas.Width -or $Device.y -ge $canvas.Height) {throw "OFF-CANVAS $title"}
    Invoke-Point '' ($canvas.Left+$Device.x) ($canvas.Top+$Device.y+2)
    Start-Sleep -Milliseconds 500
    $w=Get-LiveWindow $title
    $lang=@([Windows.Forms.InputLanguage]::InstalledInputLanguages | Where-Object {$_.Culture.Name -eq 'en-US'})
    if ($lang.Count) {$null=[PtShot]::PostMessage($w.Handle,80,[IntPtr]::Zero,$lang[0].Handle)}
    $ios=$Device.kind -in 'Router','Switch'
    $tab=if ($ios) {'CLI'} else {'Desktop'}
    Invoke-Control $title (Get-Control $w name $tab)
    Start-Sleep -Milliseconds 250
    $term=Get-Control $w class 'CCommandLine'
    if (!$term -and !$ios) {
        $r=Get-Bounds $w
        $x=if ($Device.kind -eq 'Server') {348} else {473}
        Invoke-Point $title ($r.Left+$x) ($r.Top+128)
        Start-Sleep -Milliseconds 400
        $term=Get-Control $w class 'CCommandLine'
    }
    if (!$term) {throw "NO-COMMAND-LINE $title"}
    Invoke-Control $title $term
    $script:terminal=$term
    $script:buffer=$term.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
    $script:child=$w.Handle
    if ($ios -and $script:buffer.Current.Value -notmatch '[>#]\s*$') {Send-Terminal $title '{ENTER}'; Start-Sleep -Milliseconds 350}
}
function Send-Terminal($Title,$Keys) {
    $w=Get-LiveWindow $Title
    if ($w.Handle -ne $script:child -or !$script:terminal.Current.HasKeyboardFocus) {throw "TERMINAL-FOCUS $Title"}
    [Windows.Forms.SendKeys]::SendWait($Keys)
}
function Read-Command($Title,[string]$Command) {
    if ($Command -cnotmatch '^(?:ipconfig|enable|show access-lists|show ip ospf neighbor|ping [0-9a-fA-F:.]+)$') {throw 'UNSUPPORTED-COMMAND'}
    $before=$script:buffer.Current.Value.TrimEnd()
    $prompt=[regex]::Match($before,'(?:^|\n)(C:\\>|[A-Za-z0-9._-]+[>#])$')
    if (!$prompt.Success) {throw "NO-PROMPT $Title"}
    $start=$before.Length-$prompt.Groups[1].Length
    Send-Terminal $Title ($Command+'{ENTER}')
    $until=[DateTime]::UtcNow.AddSeconds(35)
    $page=''
    do {
        Start-Sleep -Milliseconds 175
        if ((Get-LiveWindow $Title).Handle -ne $script:child) {throw 'TERMINAL-CHANGED'}
        $value=$script:buffer.Current.Value.TrimEnd()
        if ($value -eq $before) {continue}
        if (!$value.StartsWith($before,[StringComparison]::Ordinal)) {throw 'BUFFER-RESET'}
        $raw=$value.Substring($start)
        if ($raw -match '--More--$' -and $page -ne $raw) {$page=$raw; Send-Terminal $Title ' ';continue}
        if ($raw -match '\n(?:C:\\>|[A-Za-z0-9._-]+[>#])$') {
            $entered=$value.Substring($before.Length).TrimStart().Split("`n")[0].Trim()
            if ($entered -cne $Command) {throw "WRONG-ECHO $Title"}
            return $raw
        }
    } while ([DateTime]::UtcNow -lt $until)
    throw "COMMAND-TIMEOUT $Title $Command"
}
function Close-Terminal($Title) {
    Send-Terminal $Title '%{F4}'
    Start-Sleep -Milliseconds 350
    $null=Get-LiveWindow
}
