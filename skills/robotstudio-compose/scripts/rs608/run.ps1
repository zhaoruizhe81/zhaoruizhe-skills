param([Parameter(Mandatory=$true)][string]$Install,[switch]$Doctor,[switch]$CompileOnly)
$ErrorActionPreference='Stop'

function Write-SessionFile([string]$Name, [string]$Text) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Text)
    $file = [IO.File]::Open((Join-Path $PSScriptRoot $Name),'CreateNew','Write','None')
    try { $file.Write($bytes, 0, $bytes.Length) } finally { $file.Dispose() }
}

$build=Join-Path $PSScriptRoot 'build.ps1'
$expected=(Get-FileHash -LiteralPath "$PSScriptRoot/stage.json" -Algorithm SHA256).Hash
$stage=& $build -CheckOnly -ExpectedStage $expected
$Install=(Get-Item -LiteralPath $Install).FullName
$exe=Join-Path $Install 'Bin64/RobotStudio.exe'
$version=(Get-Item -LiteralPath $exe).VersionInfo.FileVersion
$rw=Get-ChildItem "$env:ProgramData/ABB Industrial IT/Robotics IT/DistributionPackages" -Filter 'ABB.RobotWare-6.08*'
$missing=@(Get-Content -LiteralPath "$PSScriptRoot/libraries.txt" -Encoding UTF8 | Where-Object { !(Test-Path -LiteralPath "$Install/ABB Library/$_") })
$session=(Get-Process -Id $PID).SessionId
$desktop=($session -gt 0 -and [Environment]::UserInteractive)
$ready=($rw -and $version -match '^6\.0?8\.' -and !$missing.Count -and [Environment]::Is64BitOperatingSystem)
@{machine=$env:COMPUTERNAME;version=$version;robotware=@($rw.Name);missing=$missing;session=$session;
  desktop=$desktop;launchable=($desktop -and $ready);mode=$stage.mode;run=$stage.run;
  import='check at build';controller='check at build'} | ConvertTo-Json -Compress
if (!$ready) { throw 'RobotStudio 6.08 prerequisites failed' }
if (!$desktop -and ($Doctor -or !$CompileOnly)) { throw 'Launch in the interactive desktop' }
if ($Doctor) { return }
if (!$CompileOnly) { Write-SessionFile 'install.txt' $Install }
& $build -Install $Install -ExpectedStage $expected
if ($CompileOnly) {return}
$child=Start-Process $exe -ArgumentList ('/emptyStation /addin:"'+$PSScriptRoot+'\CellBuilder.rsaddin"') -PassThru
$launch=@{pid=$child.Id;started=$child.StartTime.ToUniversalTime().ToString('o');run=$stage.run;mode=$stage.mode;
          stage=$expected.ToLowerInvariant()}
Write-SessionFile 'launch.json' ($launch | ConvertTo-Json -Compress)
$child | Select-Object Id
