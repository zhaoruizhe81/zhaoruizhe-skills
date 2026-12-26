# One freshly launched PT process, two disposable working copies, no user project switches.
param([switch]$Close)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
# Start-Process from pwsh 7 can pass incompatible PowerShell 7 modules to Windows PowerShell 5.1.
$env:PSModulePath=(Join-Path $PSHOME 'Modules')+';'+$env:PSModulePath
. "$PSScriptRoot/pt_windows.ps1"
. "$PSScriptRoot/pt_capture.ps1"
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Get-Stamp { return [DateTime]::UtcNow.ToString('o') }
function Get-Digest($Path) { return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Write-Record($Path,$Object) {
    $json=ConvertTo-Json -InputObject $Object -Depth 16 -Compress
    [IO.File]::WriteAllText($Path,$json,[Text.UTF8Encoding]::new($false))
}
function Invoke-Helper($Name,[string[]]$Options) {
    # A PT grandchild can keep a parent PowerShell pipeline open until PT exits.
    # Wait for the helper PID only. Give every stream its own file handle.
    $log="$PSScriptRoot/session.log"
    "$(Get-Stamp) BEGIN $Name" | Add-Content -LiteralPath $log -Encoding UTF8
    $stem=Join-Path $PSScriptRoot ([Guid]::NewGuid().ToString('N'))
    $null=New-Item -ItemType File -Path "$stem.in"
    $argsList=@('-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$PSScriptRoot/$Name.ps1`"")
    foreach ($arg in $Options) { $argsList+=('"'+$arg+'"') }
    $proc=Start-Process powershell.exe -ArgumentList $argsList -WindowStyle Hidden -PassThru `
        -RedirectStandardInput "$stem.in" -RedirectStandardOutput "$stem.out" -RedirectStandardError "$stem.err"
    # Windows PowerShell 5.1 loses the exit code if the process handle was never opened.
    $null=$proc.Handle
    if (!$proc.WaitForExit(40000)) {throw "TIMEOUT $Name"}
    $lines=@(Get-Content -LiteralPath "$stem.out")
    $lines | Add-Content -LiteralPath $log -Encoding UTF8
    "$(Get-Stamp) END $Name $($proc.ExitCode)" | Add-Content -LiteralPath $log -Encoding UTF8
    if ($proc.ExitCode -ne 0) {throw "$Name $lines $(Get-Content -LiteralPath "$stem.err" -Raw)"}
    return $lines
}
function Open-Copy($Source,$Phase,$Digest) {
    $script:project=Join-Path $PSScriptRoot "$Phase-$($job.run_id).pkt"
    [IO.File]::Copy($Source,$script:project,$false)
    $script:project=Resolve-PtPath $script:project
    if ((Get-Digest $script:project) -cne $Digest) {throw 'COPY-HASH'}
    $params=@('-Path',$script:project) + $script:identity
    $windows=@(Get-PtWindows)
    $main=Get-PtMain $windows $script:owner
    Assert-PtClear $windows $main
    if ($Phase -eq 'reopen') {
        if (!(Test-PtTitle $main.Title $script:firstPath)) {throw 'NOT-FIRST-COPY'}
        $params+=@('-ExpectedCurrent',$script:firstPath,'-SaveCurrent')
    } elseif ($main.Title -cne 'Cisco Packet Tracer') {throw 'NOT-BLANK'}
    $null=Invoke-Helper pt_open $params
    $null=Get-LiveWindow
    $script:hash=$Digest
    if ((Get-Digest $script:project) -cne $Digest) {throw 'OPEN-HASH'}
}
function Get-Device($Id) {
    $device=@($job.devices | Where-Object { $_.id -ceq $Id })
    if ($device.Count -ne 1) {throw "BAD-DEVICE $Id"}
    return $device[0]
}
function Read-Acl($Acl) {
    $device=Get-Device $Acl.device
    Open-Terminal $device
    if ($script:buffer.Current.Value.TrimEnd().EndsWith('>')) {$null=Read-Command $device.name enable}
    $raw=Read-Command $device.name 'show access-lists'
    Close-Terminal $device.name
    return $raw
}
function Get-Observation($Case,$Phase,$Number) {
    $item=[ordered]@{id=$Case.id;source=$Case.source_name;target=$Case.target;command=$Case.command;captured_at=Get-Stamp;attempts=@()}
    if (!$Case.command) {return $item}
    if ($Case.acl) {
        if ($script:current) {Close-Terminal $script:current; $script:current=$null}
        # A rule with no previous hits has no displayed count in PT. Warm-up is not evidence.
        $device=Get-Device $Case.src
        Open-Terminal $device
        $item.warmup=Read-Command $device.name $Case.command
        Close-Terminal $device.name
        $item.acl=@{device=$Case.acl.device;name=$Case.acl.name;before=Read-Acl $Case.acl}
    }
    $device=Get-Device $Case.src
    if ($device.name -cne $Case.source_name) {throw 'SOURCE-MISMATCH'}
    if ($script:current -cne $device.name) {
        if ($script:current) {Close-Terminal $script:current}
        Open-Terminal $device
        $script:current=$device.name
    }
    $item.hwnd=$script:child.ToInt64()
    if ($Case.dhcp) {
        $item.leases=@()
        for ($i=0;$i -lt 4;$i++) {
            $item.ipconfig=Read-Command $device.name ipconfig
            $item.leases+=$item.ipconfig
            if ($item.ipconfig -match 'IPv4 Address[. ]*:\s*(?!0\.|169\.254\.)\d+\.') {break}
            if ($i -lt 3) {
                Close-Terminal $device.name
                Invoke-Forward
                Open-Terminal $device
                $item.hwnd=$script:child.ToInt64()
            }
        }
    }
    for ($i=0;$i -lt 2;$i++) {
        $item.output=Read-Command $device.name $Case.command
        $item.attempts+=$item.output
        if ($Case.expect -ne 'allow' -or $item.output -match '(?i)Received\s*=\s*4\s*,|100 percent \(5/5\)') {break}
    }
    Start-Sleep -Milliseconds 180
    $shot=Get-Snapshot $device.name
    try {
        if ($Case.acl) {
            Close-Terminal $device.name
            $script:current=$null
            $item.acl.after=Read-Acl $Case.acl
        }
        $item.completed_at=Get-Stamp
        $prefix='{0}-case-{1:D3}' -f $Phase,$Number
        $path=Join-Path $script:result "$prefix.json"
        Write-Record $path $item
        $key=Get-Digest $path
        return @{id=$Case.id;record="$prefix.json";sha256=$key;screenshot=Save-Frame $shot "$prefix.png" $key}
    } finally {$shot.Dispose()}
}
function Get-Round($Phase) {
    $main=Get-LiveWindow
    $r=[ordered]@{phase=$Phase;version=$version;captured_at=Get-Stamp;pid=$main.ProcessId;hwnd=$main.Handle.ToInt64();
        project=$script:project;packet_sha256=$script:hash;plan_sha256=$job.plan_sha256;observations=@();protocols=@()}
    if ($Phase -eq 'cycle') {Invoke-PowerCycle; $r.reset_confirmed=Get-Stamp}
    $r.topology=Wait-Canvas $Phase
    foreach ($check in $job.ospf) {
        $device=Get-Device $check.id
        $samples=@()
        for ($i=0;$i -lt 4;$i++) {
            Open-Terminal $device
            $info=Read-Command $device.name 'show ip ospf neighbor'
            $samples+=$info
            Close-Terminal $device.name
            if ($info -match '\bFULL\b') {break}
            if ($i -lt 3) {Invoke-Forward}
        }
        $r.protocols+=@{id=$device.id;samples=$samples}
    }
    $script:current=$null
    $i=0
    foreach ($case in $job.cases) {
        $i++
        if ($case.command) {$r.observations+=Get-Observation $case $Phase $i}
    }
    if ($script:current) {Close-Terminal $script:current; $script:current=$null}
    $null=Get-LiveWindow
    if ((Get-Digest $script:project) -cne $script:hash) {throw 'PROJECT-CHANGED'}
    $r.completed_at=Get-Stamp
    return $r
}
function Close-OwnedProject {
    $main=Get-LiveWindow
    if (!$script:project.EndsWith("reopen-$($job.run_id).pkt")) {throw 'NOT-REOPEN-COPY'}
    $p=Get-Process -Id $main.ProcessId
    if (!$p.CloseMainWindow()) {throw 'CLOSE-BLOCKED'}
    if (!$p.WaitForExit(800)) {
        $dialog=Get-LiveWindow 'Exit -- Cisco Packet Tracer'
        $yes=Get-Control $dialog name 'Yes'
        if (!$yes) {$yes=Get-Control $dialog name '&Yes'}
        Invoke-Control $dialog.Title $yes
        if (!$p.WaitForExit(24000)) {throw 'CLOSE-TIMEOUT'}
    }
}

try {
    $task=Join-Path $PSScriptRoot 'job.json'
    $job=Get-Content -LiteralPath $task -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($job.schema -ne 1 -or $job.run_id -cnotmatch '^[a-f0-9]{32}$' -or $job.target -notmatch '^\d+\.\d+\.\d+$' -or !$job.cases.Count) {throw 'INVALID-JOB'}
    $result=Join-Path $PSScriptRoot 'capture'
    $null=New-Item -Path $result -ItemType Directory -ErrorAction Stop
    $out=Join-Path (Split-Path -Parent $PSScriptRoot) "result-$($job.run_id).zip"
    $source=Join-Path $PSScriptRoot 'input.pkt'
    if ((Get-Digest $source) -cne $job.packet_sha256) {throw 'INPUT-HASH'}
    $meta=[ordered]@{schema=1;job_sha256=Get-Digest $task;run_id=$job.run_id;started_at=Get-Stamp;rounds=@()}
    $doctor=Invoke-Helper pt_doctor @('-Target',$job.target) | ConvertFrom-Json
    Write-Record "$result/doctor.json" $doctor
    if ($doctor.issues.Count) {throw "PREFLIGHT $($doctor.issues)"}
    $started=Invoke-Helper pt_launch @('-Preferred',$job.target)
    $owner=Get-PtMain @(Get-PtWindows)
    if (!$owner -or "PID=$($owner.ProcessId)" -notin $started -or "HWND=$($owner.Handle)" -notin $started) {throw 'START-IDENTITY'}
    $identity=@('-ExpectedProcessId',$owner.ProcessId,'-ExpectedHandle',$owner.Handle.ToInt64())
    $proc=Get-Process -Id $owner.ProcessId
    $version=$proc.MainModule.FileVersionInfo.ProductVersion
    if ($proc.SessionId -ne $doctor.session -or $version -notin $doctor.installations.version) {throw 'VERSION-OR-SESSION'}
    Open-Copy $source 'first' $job.packet_sha256
    $firstPath=$project
    $meta.rounds+=Get-Round first
    Write-Record "$result/session.json" $meta
    $saved=Invoke-Helper pt_save (@('-Path',$project) + $identity)
    if ('CHANGED=True' -notin $saved) {throw 'SAVE-NOT-CONFIRMED'}
    $null=Get-LiveWindow
    $packet=Join-Path $result 'saved.pkt'
    [IO.File]::Copy($project,$packet,$false)
    $meta.save=@{source=$job.packet_sha256;sha256=Get-Digest $packet;at=Get-Stamp;changed=$true}
    Open-Copy $packet 'reopen' $meta.save.sha256
    $meta.rounds+=Get-Round reopen
    Write-Record "$result/session.json" $meta
    if ($job.cycle) {$meta.rounds+=Get-Round cycle}
    if ($Close) {Close-OwnedProject}
    $meta.finished_at=Get-Stamp
    Write-Record "$result/session.json" $meta
    [IO.Compression.ZipFile]::CreateFromDirectory($result,$out)
    "CAPTURED=$out SHA256=$(Get-Digest $out)"
} catch {
    "STOPPED=$($_.Exception.Message) LINE=$($_.InvocationInfo.ScriptLineNumber) TRACE=$($_.ScriptStackTrace)"
    exit 1
}
