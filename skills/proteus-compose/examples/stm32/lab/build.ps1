param([string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin', [string]$OutDir = "$PSScriptRoot/rebuild")
$ErrorActionPreference = 'Stop'
function Invoke-LabBuild([string]$tool, [string[]]$options) {
    & (Join-Path $Bin "$tool.exe") @options
    if ($LASTEXITCODE) { throw "$tool failed with $LASTEXITCODE" }
}
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Push-Location $OutDir
try {
    $src = Resolve-Path -Relative $PSScriptRoot
    $units = Get-ChildItem $src -Filter *.c | Sort-Object Name
    foreach ($file in $units) {
        $name = $file.BaseName
        Invoke-LabBuild armcc @('--cpu=Cortex-M3','--thumb','--c99','-O2','-c',"$src/$name.c",'-o',"$name.o")
    }
    foreach ($name in $units.BaseName) {
        if ($name -eq 'startup') { continue }
        Invoke-LabBuild armlink @('--cpu=Cortex-M3','--no_scanlib','--entry=Reset_Handler','--scatter',"$src/../firmware/stm32f103c8.sct",'--info=sizes','startup.o',"$name.o",'--output',"$name.axf")
        Invoke-LabBuild fromelf @('--i32','--output',"$name.hex","$name.axf")
        Get-FileHash "$name.hex" | Format-Table -HideTableHeaders
    }
} finally { Pop-Location }
