param([string]$Install, [string]$ExpectedStage, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'

# Run this preflight both before the desktop check and immediately before compiling.
$stagePath = Join-Path $PSScriptRoot 'stage.json'
if ($ExpectedStage -and (Get-FileHash -LiteralPath $stagePath -Algorithm SHA256).Hash -ne $ExpectedStage) {
    throw 'stage.json changed after preflight'
}
$stage = Get-Content -Raw -LiteralPath $stagePath -Encoding UTF8 | ConvertFrom-Json
$recipe = Join-Path $PSScriptRoot 'Recipe.cs'
$text = Get-Content -Raw -LiteralPath $recipe -Encoding UTF8
$fields = @{ Mode='mode'; Run='run'; Hash='plan'; Candidate='package' }
foreach ($field in $fields.GetEnumerator()) {
    $key = $field.Value
    $pattern = '(?m)^\s*public\s+const\s+string\s+' + $field.Key + '\s*=\s*"([^"]*)"\s*;\s*$'
    $matchesFound = [regex]::Matches($text, $pattern)
    if ($stage.$key -isnot [string] -or $matchesFound.Count -ne 1 -or $matchesFound[0].Groups[1].Value -cne $stage.$key) {
        throw "stage.json and Recipe.cs disagree on $key"
    }
}
if (($stage.mode -cne 'first' -and $stage.mode -cne 'reopened') -or $stage.run -cnotmatch '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$') {
    throw 'Invalid mode or run UUID in stage.json'
}
if ((Get-FileHash -LiteralPath "$PSScriptRoot/plan.json" -Algorithm SHA256).Hash.ToLowerInvariant() -cne $stage.plan) {
    throw 'plan.json SHA256 mismatch'
}
$package = Join-Path $PSScriptRoot 'candidate.rspag'
if ($stage.component -isnot [string]) { throw 'Missing component fingerprint in stage.json' }
if ($stage.mode -ceq 'reopened') {
    if (!(Test-Path -LiteralPath $package -PathType Leaf)) { throw 'Reopen requires candidate.rspag' }
    if ($stage.component -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid CellProcess.dll SHA256' }
    if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash.ToLowerInvariant() -cne $stage.package) {
        throw 'candidate.rspag SHA256 mismatch'
    }
    if (Get-ChildItem -LiteralPath $PSScriptRoot -Recurse -Force -Filter 'CellProcess.dll') {
        throw 'Reopen forbids local CellProcess.dll'
    }
} elseif ($stage.package -cne '' -or $stage.component -cne '' -or (Test-Path -LiteralPath $package)) {
    throw 'First run forbids a candidate package or component fingerprint'
}
foreach ($name in 'launch.json','build.log','Output','Reopened','first.json','reopened.json',
                  'first.manifest.json','reopened.manifest.json','first.png','reopened.png') {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot $name)) { throw "Use a new directory per run: $name exists" }
}
if ($CheckOnly) { return $stage }

$root = if ($Install) { $Install } else { [IO.File]::ReadAllText("$PSScriptRoot/install.txt").Trim() }
$bin = Join-Path $root 'Bin'
$compiler = Join-Path $env:windir 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
$references = @(
    'ABB.Robotics.Math',
    'ABB.Robotics.RobotStudio',
    'ABB.Robotics.RobotStudio.Environment',
    'ABB.Robotics.RobotStudio.Stations',
    'ABB.Robotics.RobotStudio.Documents',
    'ABB.Robotics.RobotStudio.Controllers',
    'ABB.Robotics.RobotStudio.UI',
    'ABB.Robotics.Controllers.PC',
    'Controller',
    'RobotStudio.Services.Systems',
    'RobotStudio.Services.RobApi',
    'RobotStudio.Services.RobApi.Desktop'
) | ForEach-Object { '/reference:' + (Join-Path $bin ($_ + '.dll')) }
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Runtime.dll')
$references += '/reference:' + (Join-Path (Split-Path $compiler) 'System.Threading.Tasks.dll')
$sources = @('CellBuilder.cs','Runtime.cs','Session.cs','Watch.cs','SweepWatch.cs') | ForEach-Object { Join-Path $PSScriptRoot $_ }
if ($stage.mode -ceq 'first') {
    $processSource = Join-Path $PSScriptRoot 'CellProcess.cs'
    $processOutput = Join-Path $PSScriptRoot 'CellProcess.dll'
    & $compiler /nologo /target:library "/out:$processOutput" $references $processSource $recipe
    if ($LASTEXITCODE) { throw "CellProcess compile failed ($LASTEXITCODE)" }
    $sources += Join-Path $PSScriptRoot 'Motion.cs'
} else {
    $sources += '/define:REOPEN'
}
$output = Join-Path $PSScriptRoot 'CellBuilder.dll'
& $compiler /nologo /target:library "/out:$output" $references /reference:System.Web.Extensions.dll $sources $recipe
if ($LASTEXITCODE) { throw "CellBuilder compile failed ($LASTEXITCODE)" }
