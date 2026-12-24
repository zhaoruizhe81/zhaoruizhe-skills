#requires -Version 7.0
param(
    [string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin',
    [string]$OutDir = (Join-Path $PSScriptRoot 'rebuild'),
    [switch]$Offline
)

$ErrorActionPreference = 'Stop'
$Bin = (Resolve-Path -LiteralPath $Bin).Path
$upstream = @{
    core   = 'STM32CubeF1/42472d601caa457b02d849c7de5f9792629ee324/Drivers/CMSIS'
    device = 'cmsis-device-f1/8a76309ed1250d817e9c888c4417171d2ba3ba63'
    hal    = 'stm32f1xx-hal-driver/77fbb30b7a1d02533980400083e48c559aae5a4f'
}

function Get-PinnedSources {
    foreach ($line in Get-Content "$PSScriptRoot/sources.sha256.txt") {
        if ($line -cnotmatch '^([0-9a-f]{64})  ((core|device|hal)/([a-zA-Z0-9_/]+\.[a-zA-Z]+))$') {
            throw "Invalid sources.sha256.txt entry: $line"
        }
        $hash, $path, $root, $file = $Matches[1], "vendor/$($Matches[2])", $Matches[3], $Matches[4]
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
            if ($Offline) { throw "Missing cached input: $path" }
            New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
            $url = "https://raw.githubusercontent.com/STMicroelectronics/$($upstream[$root])/$file"
            Invoke-WebRequest -Uri $url -OutFile "$path.part" -TimeoutSec 30 -MaximumRetryCount 2
            if ((Get-FileHash "$path.part").Hash -ne $hash) { throw "SHA256 mismatch: $url" }
            Move-Item -LiteralPath "$path.part" -Destination $path
        }
        if ((Get-FileHash $path).Hash -ne $hash) { throw "SHA256 mismatch: $path" }
    }
}

function Invoke-ArmTool([string]$Tool, [string[]]$Options) {
    "> $Tool $($Options -join ' ')"
    & (Join-Path $Bin $Tool) @Options 2>&1
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
}

function Show-Digest([string]$Path) {
    $file = Get-Item -LiteralPath $Path
    $hash = (Get-FileHash -LiteralPath $file.FullName).Hash
    "$hash  $($file.Name)  $($file.Length) bytes"
}

function Test-Image([string]$App) {
    $image = [IO.File]::ReadAllBytes((Get-Item "$App.bin").FullName)
    if ($image.Length -gt 65536 -or [BitConverter]::ToUInt32($image, 0) -ne 0x20005000) {
        throw "Invalid image size or stack in $App"
    }
    $map = Get-Content "$App.map" -Raw
    $vectors = @{1='Reset_Handler'; 15='SysTick_Handler'; 22='EXTI0_IRQHandler'; 44='TIM2_IRQHandler'}
    foreach ($slot in 1,15,22,44) {
        $pc = [BitConverter]::ToUInt32($image, 4 * $slot)
        $symbol = $vectors[$slot]
        $address = '0x{0:x8}' -f $pc
        if (!($pc -band 1) -or $pc -lt 0x080000ed -or $pc -ge (0x08000000 + $image.Length) -or
            $map -notmatch "(?m)^\s*$symbol\s+$address\s+Thumb Code") { throw "Bad vector $slot in $App" }
    }
    if ($map -notmatch '(?m)^\s*probe\s+0x20000100\s+Data\s+40\b') { throw 'Probe location changed' }
    foreach ($name in 'HAL_Init','SystemClock_Config','HAL_RCC_OscConfig','HAL_RCC_ClockConfig',
        'HAL_TIM_PWM_Init','HAL_TIM_PWM_Start','HAL_IncTick','HAL_GPIO_EXTI_IRQHandler') {
        if ($map -notmatch "(?m)^\s*$name\s+0x[0-9a-f]+\s+Thumb Code") { throw "Missing symbol: $name" }
    }
    Select-String -Path "$App.map" -Pattern ('^\s*(Image Entry point|Execution Region|Total (RO|RW|ROM)|' +
        '(Reset_Handler|SystemInit|SystemClock_Config|SysTick_Handler|EXTI0_IRQHandler|TIM2_IRQHandler|' +
        'HAL_\w+|probe|uwTick\w*|SystemCoreClock|run|Unexpected_Handler)\s+0x)') | ForEach-Object Line
    foreach ($ext in 'elf','hex','bin') { Show-Digest "$App.$ext" }
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Push-Location -LiteralPath $OutDir
$oldTmp, $oldTemp = $env:TMP, $env:TEMP
try {
    if ($PWD.Path -eq $PSScriptRoot) { throw 'Choose a separate output directory' }
    $env:TMP = $env:TEMP = $PWD.Path
    $src = [IO.Path]::GetRelativePath($PWD.Path, $PSScriptRoot)
    & {
        "Start $(Get-Date -Format o), PowerShell $($PSVersionTable.PSVersion)"
        foreach ($tool in 'armcc.exe','armlink.exe','fromelf.exe') { Invoke-ArmTool $tool @('--vsn') }
        foreach ($file in 'build.ps1','sources.sha256.txt','stm32f103c8.sct','stm32f1xx_hal_conf.h','startup.c','probe.c') {
            Show-Digest "$src/$file"
        }
        Get-PinnedSources
        'All vendor files verified against sources.sha256.txt'
        $flags = @('--cpu=Cortex-M3','--thumb','--c99','-O2','--split_sections','-DSTM32F103xB',
            '-DUSE_HAL_DRIVER','-DUSER_VECT_TAB_ADDRESS',"-I$src",'-Ivendor/hal/Inc',
            '-Ivendor/device/Include','-Ivendor/core/Include','-c')
        $sources = @("$src/startup.c",'vendor/device/Source/Templates/system_stm32f1xx.c')
        foreach ($part in '','_cortex','_rcc','_gpio','_tim','_dma','_tim_ex') {
            $sources += "vendor/hal/Src/stm32f1xx_hal$part.c"
        }
        $objects = @()
        foreach ($unit in $sources) {
            $obj = [IO.Path]::GetFileNameWithoutExtension($unit) + '.o'
            Invoke-ArmTool armcc.exe ($flags + @($unit,'-o',$obj))
            $objects += $obj
        }
        foreach ($app in 'hsi','pll') {
            $pll = [int]($app -eq 'pll')
            Invoke-ArmTool armcc.exe ($flags + @("-DUSE_HSE_PLL=$pll","$src/probe.c",'-o','probe.o'))
            Invoke-ArmTool armlink.exe (@('--cpu=Cortex-M3','--no_scanlib','--entry=Reset_Handler',
                '--datacompressor','off','--scatter',"$src/stm32f103c8.sct",'--info=sizes','--map',
                '--symbols','--list',"$app.map") + $objects + @('probe.o','--output',"$app.elf"))
            Invoke-ArmTool fromelf.exe @('--i32','--output',"$app.hex","$app.elf")
            Invoke-ArmTool fromelf.exe @('--bin','--output',"$app.bin","$app.elf")
            Invoke-ArmTool fromelf.exe @('--text','-c','--output',"$app.dis","$app.elf")
            Test-Image $app
        }
        "Success $(Get-Date -Format o)"
    } | Tee-Object -FilePath 'build.txt'
} finally {
    $env:TMP, $env:TEMP = $oldTmp, $oldTemp
    Pop-Location
}
