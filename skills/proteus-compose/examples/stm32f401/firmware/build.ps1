#requires -Version 7.0
param(
    [string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin',
    [string]$Dfp = 'E:\Tools\Keil_v5\ARM\PACK\Keil\STM32F4xx_DFP\2.16.0',
    [string]$Core = 'E:\Tools\Keil_v5\ARM\PACK\ARM\CMSIS\4.2.0\CMSIS\Include',
    [string]$OutDir = (Join-Path $PSScriptRoot 'rebuild')
)

$ErrorActionPreference = 'Stop'
$Bin = (Resolve-Path -LiteralPath $Bin).Path
$Device = (Resolve-Path -LiteralPath "$Dfp/Drivers/CMSIS/Device/ST/STM32F4xx/Include").Path
$Core = (Resolve-Path -LiteralPath $Core).Path
$target = @('--cpu=Cortex-M4','--fpu=none')

function Invoke-ArmTool([string]$Tool, [string[]]$Options) {
    $line = ($Options -join ' ').Replace($Device, '<DFP_INCLUDE>').Replace($Core, '<CORE_INCLUDE>')
    "> $Tool $line"
    & (Join-Path $Bin $Tool) @Options 2>&1
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
}

function Show-Digest([string]$Path) {
    $file = Get-Item -LiteralPath $Path
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
    "$hash  $($file.Name)  $($file.Length) bytes"
}

function Test-Image([string]$Name) {
    $image = [IO.File]::ReadAllBytes((Get-Item "$Name.bin").FullName)
    if ($image.Length -gt 131072 -or [BitConverter]::ToUInt32($image, 0) -ne 0x20010000) {
        throw "Bad Flash size or initial SP in $Name"
    }
    $map = Get-Content -LiteralPath "$Name.map" -Raw
    $handlers = [ordered]@{1='Reset_Handler'; 15='SysTick_Handler'; 22='EXTI0_IRQHandler'}
    foreach ($entry in $handlers.GetEnumerator()) {
        $pc = [BitConverter]::ToUInt32($image, 4 * $entry.Key)
        $address = '0x{0:x8}' -f $pc
        if (!($pc -band 1) -or $pc -lt 0x0800005d -or $pc -ge 0x08000000 + $image.Length -or
            $map -notmatch "(?m)^\s*$($entry.Value)\s+$address\s+Thumb Code") {
            throw "Bad vector $($entry.Key) in $Name"
        }
        "$($entry.Value)=$address"
    }
    $elf = [IO.File]::ReadAllBytes((Get-Item "$Name.axf").FullName)
    if ([BitConverter]::ToUInt32($elf, 24) -ne [BitConverter]::ToUInt32($image, 4) -or
        [Text.Encoding]::ASCII.GetString($elf) -match '[A-Za-z]:[\\/]|/Users/|/home/') {
        throw "ELF entry mismatch or absolute path in $Name"
    }
    if (!(Select-String -Path "$Name.dis" -Pattern '\bWFI\b' -Quiet)) { throw "Missing WFI in $Name" }
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Push-Location -LiteralPath $OutDir
$oldTmp, $oldTemp = $env:TMP, $env:TEMP
try {
    if ($PWD.Path -eq $PSScriptRoot) { throw 'Use a separate output directory' }
    $env:TMP = $env:TEMP = $PWD.Path
    & {
        "Start $(Get-Date -Format o), PowerShell $($PSVersionTable.PSVersion)"
        foreach ($tool in 'armcc.exe','armlink.exe','fromelf.exe') { Invoke-ArmTool $tool @('--vsn') }
        'Inputs, SHA256 (DFP_INCLUDE and CORE_INCLUDE are absolute paths elided from the commands):'
        Show-Digest "$PSScriptRoot/build.ps1"
        foreach ($file in 'stm32f401.sct','board.h','startup.c','button.c','blink.c','pll.c') {
            # Pass only basenames to ARMCC and armlink, including when sources are on another drive.
            Copy-Item -LiteralPath "$PSScriptRoot/$file" -Destination . -Force
            Show-Digest $file
        }
        foreach ($file in 'stm32f4xx.h','stm32f401xc.h','stm32f401xe.h','system_stm32f4xx.h') {
            Show-Digest "$Device/$file"
        }
        foreach ($file in 'core_cm4.h','core_cmInstr.h','core_cmFunc.h','core_cmSimd.h') {
            Show-Digest "$Core/$file"
        }

        foreach ($part in 'STM32F401xC','STM32F401xE') {
            $flags = $target + @('--c99','--thumb','-O2','-c',"-D$part","-I$Device","-I$Core")
            Invoke-ArmTool armcc.exe ($flags + @('startup.c','-o','startup.o'))
            foreach ($app in 'button','blink','pll','pll25') {
                $name = if ($part -eq 'STM32F401xC') { $app } else { "$app-xE" }
                $source = switch ($app) {
                    'pll'   { '-DHSE_MHZ=8'; 'pll.c' }
                    'pll25' { '-DHSE_MHZ=25'; 'pll.c' }
                    default { "$app.c" }
                }
                Invoke-ArmTool armcc.exe ($flags + $source + @('-o',"$name.o"))
                Invoke-ArmTool armlink.exe ($target + @('--no_scanlib','--no_comment_section','--entry=Reset_Handler',
                    '--scatter=stm32f401.sct','--map','--symbols','--list',"$name.map",
                    'startup.o',"$name.o",'--output',"$name.axf"))
                Invoke-ArmTool fromelf.exe @('--bin','--output',"$name.bin","$name.axf")
                Invoke-ArmTool fromelf.exe @('--text','-c','--output',"$name.dis","$name.axf")
                Test-Image $name
                Show-Digest "$name.bin"
                if ($name -ne $app) {
                    if ((Get-FileHash "$name.bin").Hash -ne (Get-FileHash "$app.bin").Hash) {
                        throw "xC/xE Flash mismatch in $app"
                    }
                    "Verified $app Flash is identical for STM32F401xC and STM32F401xE"
                    continue
                }
                Copy-Item -LiteralPath "$app.axf" -Destination "$app.elf" -Force
                Invoke-ArmTool fromelf.exe @('--i32','--output',"$app.hex","$app.axf")
                foreach ($ext in 'axf','elf','hex') { Show-Digest "$app.$ext" }
            }
        }
        "Success $(Get-Date -Format o)"
    } | Tee-Object -FilePath 'build.txt'
} finally {
    $env:TMP, $env:TEMP = $oldTmp, $oldTemp
    Pop-Location
}
