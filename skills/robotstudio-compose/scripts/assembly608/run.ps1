param([Parameter(Mandatory=$true)][string]$Install, [switch]$CompileOnly)
$ErrorActionPreference = 'Stop'

function Get-Digest([string]$Name) {
    (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $Name) -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-Stage {
    foreach ($name in 'launch.json','build.log','Output','Reopened','first.json','reopened.json',
                      'first.manifest.json','reopened.manifest.json') {
        if (Test-Path -LiteralPath (Join-Path $PSScriptRoot $name)) { throw "Use a fresh directory: $name exists" }
    }
    if ((Get-Digest 'stage.json') -cne $expected) { throw 'stage.json changed' }
    $stage = Get-Content -Raw -Encoding UTF8 -LiteralPath "$PSScriptRoot\stage.json" | ConvertFrom-Json
    if ($stage.mode -cnotin 'first','reopened' -or $stage.run -cnotmatch '\A[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\z') {
        throw 'Invalid mode or run UUID'
    }
    foreach ($key in 'recipe','plan','component','package') {
        if ($stage.$key -isnot [string]) { throw "Missing stage field: $key" }
        if ($stage.mode -ceq 'first' -and $key -in 'component','package') {
            if ($stage.$key -cne '') { throw "First run forbids $key hash" }
        } elseif ($stage.$key -cnotmatch '\A[0-9a-f]{64}\z') { throw "Invalid $key hash" }
    }
    if ($stage.mode -ceq 'first') {
        if (Test-Path -LiteralPath "$PSScriptRoot\candidate.rspag") { throw 'First run forbids candidate.rspag' }
        if ((Get-Digest 'recipe.json') -cne $stage.recipe) { throw 'recipe.json SHA256 mismatch' }
    } else {
        foreach ($name in 'recipe.json','AssemblyProcess.dll') {
            if (Get-ChildItem -LiteralPath $PSScriptRoot -Filter $name -Recurse -Force) { throw "Reopen forbids local $name" }
        }
        if ((Get-Digest 'candidate.rspag') -cne $stage.package) { throw 'candidate.rspag SHA256 mismatch' }
    }
    return $stage
}

$expected = Get-Digest 'stage.json'
$stage = Test-Stage
$root = (Get-Item -LiteralPath $Install).FullName
$exe = Join-Path $root 'Bin64\RobotStudio.exe'
if ((Get-Item -LiteralPath $exe).VersionInfo.FileVersion -notmatch '^6\.0?8\.') { throw 'Expected RobotStudio 6.08' }
if (!$CompileOnly -and (![Environment]::UserInteractive -or (Get-Process -Id $PID).SessionId -eq 0)) {
    throw 'Interactive desktop required'
}
$bin = Join-Path $root 'Bin'
$compiler = Join-Path $env:windir 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
$references = @(
    'ABB.Robotics.Math', 'ABB.Robotics.RobotStudio', 'ABB.Robotics.RobotStudio.Environment',
    'ABB.Robotics.RobotStudio.Stations', 'ABB.Robotics.RobotStudio.Documents',
    'ABB.Robotics.RobotStudio.Controllers', 'ABB.Robotics.RobotStudio.UI', 'ABB.Robotics.Controllers.PC'
) | ForEach-Object { '/reference:' + (Join-Path $bin ($_ + '.dll')) }
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Runtime.dll')
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Threading.Tasks.dll')
$references += '/reference:System.Web.Extensions.dll'
$sources = @("$PSScriptRoot\Contract.cs", "$PSScriptRoot\AssemblyObserver.cs")
if ($stage.mode -ceq 'first') {
    & $compiler /nologo /target:library "/out:$PSScriptRoot\AssemblyProcess.dll" $references `
        "$PSScriptRoot\Contract.cs" "$PSScriptRoot\AssemblyProcess.cs"
    if ($LASTEXITCODE) { throw "AssemblyProcess compile failed ($LASTEXITCODE)" }
    $sources += "$PSScriptRoot\Builder.cs"
} else {
    $sources += '/define:REOPEN'
}
& $compiler /nologo /target:library "/out:$PSScriptRoot\AssemblyObserver.dll" $references $sources
if ($LASTEXITCODE) { throw "AssemblyObserver compile failed ($LASTEXITCODE)" }
$stage = Test-Stage
if ($CompileOnly) { return }

$child = Start-Process $exe -ArgumentList ('/emptyStation /addin:"'+$PSScriptRoot+'\AssemblyObserver.rsaddin"') -PassThru
$launch = @{pid=$child.Id; started=$child.StartTime.ToUniversalTime().ToString('O'); mode=$stage.mode;
            run=$stage.run; stage=$expected; exe=$exe}
$bytes = [Text.Encoding]::UTF8.GetBytes(($launch | ConvertTo-Json -Compress))
$file = [IO.File]::Open((Join-Path $PSScriptRoot 'launch.json'),'CreateNew','Write','None')
try { $file.Write($bytes, 0, $bytes.Length) } finally { $file.Dispose() }
$child | Select-Object Id
