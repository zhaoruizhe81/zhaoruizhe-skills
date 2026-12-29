# Run with Windows PowerShell 5.1 on an already open, isolated PKA working copy.
# The native assessment precedes any optional ping. This script never saves the project.
param(
    [Parameter(Mandatory)][string]$Path,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory)][int]$ExpectedProcessId,
    [Parameter(Mandatory)][long]$ExpectedHandle,
    [Parameter(Mandatory)][string]$OutDir,
    [string]$PcName, [int]$X=-1, [int]$Y=-1, [string]$PingTarget
)
$ErrorActionPreference='Stop'
$env:PSModulePath=(Join-Path $PSHOME 'Modules')+';'+$env:PSModulePath
. "$PSScriptRoot/pt_windows.ps1"
. "$PSScriptRoot/pt_capture.ps1"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$ae=[Windows.Automation.AutomationElement]
$allChildren=[Windows.Automation.Condition]::TrueCondition
function Stamp { [DateTime]::UtcNow.ToString('o') }
function Digest($file) { (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant() }
function Window([switch]$Panel,[switch]$Focus) {
    $windows=@(Get-PtWindows)
    $main=Get-PtMain $windows $script:owner
    if (!(Test-PtTitle $main.Title $script:project)) {throw 'WRONG-ACTIVITY'}
    $others=@($windows | Where-Object {$_.Handle -ne $main.Handle})
    if ($others.Count -gt 1 -or ($others.Count -and ($others[0].Title -cnotmatch '^PT Activity(:|$)' -or $others[0].ProcessId -ne $main.ProcessId))) {throw 'UNEXPECTED-DIALOG'}
    $win=$main
    if ($Panel) {
        if ($others.Count -ne 1) {throw 'MISSING-INSTRUCTION-WINDOW'}
        $win=$others[0]
        if ($script:activityHandle -and $win.Handle -ne $script:activityHandle) {throw 'ACTIVITY-CHANGED'}
    }
    if ($Focus) {Set-PtForeground $win 200}
    if ([PtCtl.Native]::GetForegroundWindow() -ne $win.Handle) {throw 'FOCUS-CHANGED'}
    $win
}
function Find-Part($win,$id) {
    $r=$ae::FromHandle($win.Handle)
    $found=@($r.FindAll(4,$allChildren) | Where-Object {
        $_.Current.AutomationId.Split('.')[-1] -ceq $id -and !$_.Current.IsOffscreen -and $_.Current.BoundingRectangle.Width -gt 0
    })
    if ($found.Count -ne 1) {throw "EXPECTED-ONE $id ($($found.Count))"}
    $found[0]
}
function Click-Part($win,$element) {
    if (!$element) {throw 'MISSING-CONTROL'}
    $p=$element.Current.BoundingRectangle
    $current=Window -Panel:($win.Handle -eq $script:activityHandle)
    if ($win.Handle -ne $current.Handle -or ![PtCtl.Native]::Click($current,($p.Left+$p.Width/2),($p.Top+$p.Height/2))) {throw 'WRONG-FOCUS'}
    Start-Sleep -Milliseconds 320
}
function Relative-Rect($win,$element) {
    $p=$element.Current.BoundingRectangle; $r=Get-Bounds $win
    @([int]($p.Left-$r.Left),[int]($p.Top-$r.Top),[int]$p.Width,[int]$p.Height)
}
function Write-Image($name,$bitmap) {
    $file=Join-Path $script:result $name
    try { [PtShot]::Write($bitmap,$file,"pka|$($record.id)|$($record.sha256)|$name") } finally {$bitmap.Dispose()}
    $record.images[$name]=Digest $file
}
function Capture($win,$name) {
    $r=Get-Bounds $win
    $bmp=[Drawing.Bitmap]::new(($r.Right-$r.Left),($r.Bottom-$r.Top))
    $g=[Drawing.Graphics]::FromImage($bmp)
    try {
        $dc=$g.GetHdc()
        try {$ok=[PtShot]::PrintWindow($win.Handle,$dc,2)} finally {$g.ReleaseHdc($dc)}
    } finally {$g.Dispose()}
    if (!$ok -or $win.Handle -ne (Window -Panel:($win.Handle -eq $script:activityHandle)).Handle) {$bmp.Dispose();throw 'SCREENSHOT-FAILED'}
    Write-Image $name $bmp
}
function Read-Items($tree) {
    $cells=$tree.FindAll(4,$allChildren)
    $columns=@($cells | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::Header} | ForEach-Object {$_.Current.Name})
    if (($columns -join '|') -cne 'Assessment Items|Status|Points|Component(s)|Feedback') {throw 'UNKNOWN-ASSESSMENT-TABLE'}
    $lines=@($cells | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::TreeItem} | Group-Object {$_.Current.BoundingRectangle.Top} | Sort-Object {[double]$_.Name})
    $parents=@{}
    foreach($line in $lines) {
        $row=@($line.Group | Sort-Object {$_.Current.BoundingRectangle.Left})
        if ($row.Count -ne 5) {throw 'AMBIGUOUS-ASSESSMENT-ROW'}
        $level=[int]$row[0].Current.BoundingRectangle.Left
        foreach($k in @($parents.Keys)) {if ($k -ge $level) {$parents.Remove($k)}}
        $parents[$level]=$row[0].Current.Name
        $status=$row[1].Current.Name
        if (!$status -and !$row[2].Current.Name -and !$row[3].Current.Name) {continue}
        $names=@($parents.Keys | Sort-Object | ForEach-Object {$parents[$_]})
        [ordered]@{path=$names;status=$status;points=$row[2].Current.Name;component=$row[3].Current.Name;feedback=$row[4].Current.Name}
    }
}
function Read-Tests($table) {
    $cells=$table.FindAll(4,$allChildren)
    $head=@($cells | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::Header -and $_.Current.Name -notmatch '^\d+$'} | ForEach-Object {$_.Current.Name})
    if (($head -join '|') -cne 'Status|Test Condition|Points|Source|Destination|Type') {throw 'UNKNOWN-CONNECTIVITY-TABLE'}
    $rows=@($cells | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::DataItem} | Group-Object {$_.Current.BoundingRectangle.Top})
    if (!$rows.Count) {throw 'NO-CONNECTIVITY-CELLS'}
    foreach($line in $rows) {
        $values=@($line.Group | Sort-Object {$_.Current.BoundingRectangle.Left} | ForEach-Object {$_.Current.Name})
        if (!($values -join '').Trim()) {continue}
        if ($values.Count -ne 6) {throw 'AMBIGUOUS-CONNECTIVITY-ROW'}
        [ordered]@{status=$values[0];condition=$values[1];points=$values[2];source=$values[3];destination=$values[4];type=$values[5]}
    }
}
try {
    $owner=Get-PtOwner $ExpectedProcessId $ExpectedHandle
    if (!$owner) {throw 'REQUIRE-PID-HWND'}
    $project=(Get-Item -LiteralPath $Path).FullName
    $digest=Digest $project
    if ([IO.Path]::GetExtension($project) -ine '.pka' -or $digest -ne $Sha256) {throw 'WRONG-INPUT'}
    if (($PcName -or $PingTarget -or $X -ge 0 -or $Y -ge 0) -and (!$PcName -or $X -lt 0 -or $Y -lt 0 -or $PingTarget -notmatch '^\d+\.\d+\.\d+\.\d+$' -or ([ipaddress]$PingTarget).ToString() -ne $PingTarget)) {throw 'INVALID-PING'}
    $proc=Get-Process -Id $ExpectedProcessId
    $panel=Window -Panel -Focus
    $activityHandle=$panel.Handle
    $result=[IO.Path]::GetFullPath($OutDir)
    if ((Test-Path -LiteralPath $result) -or (Test-Path -LiteralPath "$result.zip")) {throw 'OUTPUT-EXISTS'}
    $null=New-Item -ItemType Directory -Path $result
    $record=[ordered]@{schema=1;kind='pt-activity';id=[guid]::NewGuid().ToString('N');sha256=$digest;version=(Get-Item $proc.Path).VersionInfo.FileVersion;
        pid=$proc.Id;handle=$ExpectedHandle;started=$proc.StartTime.ToUniversalTime().ToString('o');opened=$project;captured=Stamp;images=[ordered]@{};rects=[ordered]@{}}
    Click-Part $panel (Get-Control $panel name 'Check Results')
    Start-Sleep -Milliseconds 950
    $win=Window -Focus
    if ((Find-Part $win 'm_checkAnswersTitle').Current.Name -cne 'Activity Results') {throw 'NO-RESULTS'}
    Click-Part $win (Get-Control $win name 'Assessment Items')
    $record.items=@(Read-Items (Find-Part $win 'm_checkAnswerTree'))
    foreach($key in 'm_pointsText','m_compCompText','m_txtFeedbackMsg') {$record.rects[$key]=@(Relative-Rect $win (Find-Part $win $key))}
    Capture $win 'assessment.png'
    Click-Part $win (Get-Control $win name 'Connectivity Tests')
    $record.tests=@(Read-Tests (Find-Part $win 'm_PDUTable'))
    Capture $win 'connectivity.png'
    $close=Find-Part $win 'm_closeButton'
    if ($close.Current.Name -cne 'Close') {throw 'UNKNOWN-CLOSE'}
    Click-Part $win $close
    Start-Sleep -Milliseconds 450
    $panel=Window -Panel -Focus
    $record.rects.progressLbl=@(Relative-Rect $panel (Find-Part $panel 'progressLbl'))
    Capture $panel 'completion.png'
    $record.assessed=Stamp
    $record.ping=$null
    if ($PcName) {
        $null=Window -Focus
        Invoke-Forward
        Open-Terminal ([pscustomobject]@{name=$PcName;kind='Pc';x=$X;y=$Y})
        $tries=@()
        for ($i=1; $i -le 2; $i++) {
            $text=Read-Command $PcName "ping $PingTarget"
            $tries+=$text
            Write-Image "ping-$i.png" (Get-Snapshot $PcName)
            if ($text -match 'Sent = 4, Received = 4, Lost = 0') {break}
        }
        $record.ping=[ordered]@{source=$PcName;target=$PingTarget;attempts=$tries}
        Close-Terminal $PcName
    }
    if ($proc.HasExited -or (Digest $project) -cne $digest) {throw 'ACTIVITY-CHANGED'}
    $null=Window -Focus
    $record.finished=Stamp
    [IO.File]::WriteAllText("$result/record.json",(ConvertTo-Json -Depth 10 -InputObject $record),[Text.UTF8Encoding]::new($false))
    [IO.Compression.ZipFile]::CreateFromDirectory($result,"$result.zip")
    "CAPTURED=$result.zip SHA256=$(Digest "$result.zip") ITEMS=$($record.items.Count) TESTS=$($record.tests.Count)"
} catch {Write-Output "STOPPED=$($_.Exception.Message) LINE=$($_.InvocationInfo.ScriptLineNumber)";exit 1}
