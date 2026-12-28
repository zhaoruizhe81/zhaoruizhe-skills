param([Parameter(Mandatory=$true)][string]$Install, [switch]$CompileOnly)
$ErrorActionPreference = 'Stop'

function Read-Probe {
    foreach ($name in 'launch.json','build.log','Output','Reopened','result.json','result.json.tmp') {
        if (Test-Path -LiteralPath (Join-Path $PSScriptRoot $name)) { throw "Use a fresh directory: $name exists" }
    }
    $candidate = Join-Path $PSScriptRoot 'candidate.rspag'
    if (!(Test-Path -LiteralPath $candidate -PathType Leaf)) { throw 'Missing candidate.rspag' }
    $path = Join-Path $PSScriptRoot 'probe.json'
    $text = Get-Content -LiteralPath $path -Raw -Encoding UTF8
    if ($text -notmatch '\A\s*\{') { throw 'Expected a JSON object in probe.json' }
    $probe = $text | ConvertFrom-Json
    if ($probe.PSObject.Properties.Name -cnotcontains 'package' -or $probe.package -isnot [string] -or
        $probe.package -cnotmatch '\A[0-9a-f]{64}\z') { throw 'Invalid package SHA256 in probe.json' }
    if ($probe.PSObject.Properties.Name -cnotcontains 'run' -or $probe.run -isnot [string] -or
        $probe.run -cnotmatch '\A[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\z') { throw 'Invalid run UUID in probe.json' }
    if ((Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToLowerInvariant() -cne $probe.package) {
        throw 'candidate.rspag SHA256 mismatch'
    }
    return $probe
}

$probe = Read-Probe
$root = (Get-Item -LiteralPath $Install).FullName
$exe = Join-Path $root 'Bin64/RobotStudio.exe'
if ((Get-Item -LiteralPath $exe).VersionInfo.FileVersion -notmatch '^6\.0?8\.') { throw 'Expected RobotStudio 6.08' }
if (!$CompileOnly -and (![Environment]::UserInteractive -or (Get-Process -Id $PID).SessionId -eq 0)) {
    throw 'Interactive desktop required'
}
$bin = Join-Path $root 'Bin'
$compiler = Join-Path $env:windir 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
$references = @(
    'ABB.Robotics.Math', 'ABB.Robotics.RobotStudio', 'ABB.Robotics.RobotStudio.Environment',
    'ABB.Robotics.RobotStudio.Stations', 'ABB.Robotics.RobotStudio.Documents',
    'ABB.Robotics.RobotStudio.Controllers', 'ABB.Robotics.RobotStudio.UI', 'ABB.Robotics.Controllers.PC'
) | ForEach-Object { '/reference:' + (Join-Path $bin ($_ + '.dll')) }
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Runtime.dll')
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Threading.Tasks.dll')
$dll = Join-Path $PSScriptRoot 'StaticProbe.dll'
$source = Join-Path $PSScriptRoot 'StaticProbe.cs'
& $compiler /nologo /target:library "/out:$dll" $references /reference:System.Web.Extensions.dll $source
if ($LASTEXITCODE) { throw "StaticProbe compile failed ($LASTEXITCODE)" }
$checked = Read-Probe
if ($checked.run -cne $probe.run -or $checked.package -cne $probe.package) { throw 'Probe changed during compile' }
if ($CompileOnly) { return }

$child = Start-Process $exe -ArgumentList ('/emptyStation /addin:"'+$PSScriptRoot+'\StaticProbe.rsaddin"') -PassThru
$launch = @{pid=$child.Id; started=$child.StartTime.ToUniversalTime().ToString('O'); mode='reopened';
            run=$probe.run; candidateHash=$probe.package}
$bytes = [Text.Encoding]::UTF8.GetBytes(($launch | ConvertTo-Json -Compress))
$file = [IO.File]::Open((Join-Path $PSScriptRoot 'launch.json'),'CreateNew','Write','None')
try { $file.Write($bytes, 0, $bytes.Length) } finally { $file.Dispose() }
$child | Select-Object Id
