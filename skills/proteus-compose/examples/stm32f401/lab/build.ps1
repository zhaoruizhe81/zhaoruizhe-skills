#requires -Version 7.0
param(
    [string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin',
    [string]$Dfp = 'E:\Tools\Keil_v5\ARM\PACK\Keil\STM32F4xx_DFP\2.16.0',
    [string]$Core = 'E:\Tools\Keil_v5\ARM\PACK\ARM\CMSIS\4.2.0\CMSIS\Include',
    [string]$OutDir = (Join-Path $PSScriptRoot 'rebuild')
)

$ErrorActionPreference = 'Stop'
$Bin = (Resolve-Path -LiteralPath $Bin).Path
$device = (Resolve-Path -LiteralPath "$Dfp/Drivers/CMSIS/Device/ST/STM32F4xx/Include").Path
$Core = (Resolve-Path -LiteralPath $Core).Path
$board = (Resolve-Path -LiteralPath "$PSScriptRoot/../firmware").Path
$common = (Resolve-Path -LiteralPath "$PSScriptRoot/../../stm32/lab").Path
$target = @('--cpu=Cortex-M4', '--fpu=none')
$flags = $target + @('--thumb', '--c99', '-O2', '-c', '-DSTM32F401xC', "-I$device", "-I$Core")

function Invoke-ArmTool([string]$tool, [string[]]$options) {
    & (Join-Path $Bin "$tool.exe") @options 2>&1
    if ($LASTEXITCODE) { throw "$tool failed with $LASTEXITCODE" }
}

# Keep only the GPIO protocols and run() below the chip-specific routines.
function Export-CommonCode([string]$app, [string]$marker) {
    $text = Get-Content -LiteralPath "$common/$app.c" -Raw
    $start = $text.IndexOf($marker, [StringComparison]::Ordinal)
    if ($start -lt 0 -or $start -ne $text.LastIndexOf($marker, [StringComparison]::Ordinal)) {
        throw "Expected one '$marker' in $app.c"
    }
    Set-Content -LiteralPath "${app}_common.inc" -Value $text.Substring($start) -NoNewline
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Push-Location -LiteralPath $OutDir
$oldTmp, $oldTemp = $env:TMP, $env:TEMP
try {
    if ($PWD.Path -in @($PSScriptRoot, $common, $board)) { throw 'Choose a separate build directory' }
    $env:TMP = $env:TEMP = $PWD.Path
    Copy-Item -LiteralPath "$board/board.h", "$board/stm32f401.sct" -Destination . -Force
    foreach ($file in 'lab.h', 'startup.c', 'bus.c', 'sensors.c') {
        Copy-Item -LiteralPath "$PSScriptRoot/$file" -Destination . -Force
    }
    Export-CommonCode bus 'static void scl('
    Export-CommonCode sensors 'static unsigned ow_reset('
    Copy-Item -LiteralPath "$common/digital.c", "$common/motors.c" -Destination . -Force
    $display = Get-Content -LiteralPath "$common/displays.c" -Raw
    if (!$display.Contains('"STM32F103"')) { throw 'Missing LCD title in displays.c' }
    Set-Content -LiteralPath 'displays.c' -Value $display.Replace('"STM32F103"', '"STM32F401"') -NoNewline

    Invoke-ArmTool armcc @('--vsn')
    Invoke-ArmTool armcc ($flags + @('startup.c', '-o', 'startup.o'))
    foreach ($name in 'bus', 'sensors', 'displays', 'digital', 'motors') {
        Invoke-ArmTool armcc ($flags + @("$name.c", '-o', "$name.o"))
        Invoke-ArmTool armlink ($target + @('--no_scanlib', '--no_comment_section', '--entry=Reset_Handler',
            '--scatter=stm32f401.sct', '--map', '--symbols', '--list', "$name.map",
            'startup.o', "$name.o", '--output', "$name.axf"))
        Invoke-ArmTool fromelf @('--bin', '--output', "$name.bin", "$name.axf")
        Invoke-ArmTool fromelf @('--text', '-c', '--output', "$name.dis", "$name.axf")
        $image = [IO.File]::ReadAllBytes((Get-Item "$name.bin").FullName)
        if ([BitConverter]::ToUInt32($image, 0) -ne 0x20010000) { throw "Bad initial MSP in $name" }
        foreach ($vector in 1, 15) {
            $pc = [BitConverter]::ToUInt32($image, 4 * $vector)
            if (!($pc -band 1) -or $pc -lt 0x08000041 -or $pc -ge 0x08000000 + $image.Length) {
                throw "Bad vector $vector in $name"
            }
        }
        Invoke-ArmTool fromelf @('--i32', '--output', "$name.hex", "$name.axf")
        "$((Get-FileHash -LiteralPath "$name.hex").Hash)  $name.hex  Flash=$($image.Length)"
    }
} finally {
    $env:TMP, $env:TEMP = $oldTmp, $oldTemp
    Pop-Location
}
