param([string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin')

$ErrorActionPreference = 'Stop'
$Bin = (Resolve-Path -LiteralPath $Bin).Path
$out = Join-Path $PSScriptRoot 'rebuild\hse'
New-Item -ItemType Directory -Path $out -Force | Out-Null

function Invoke-ArmTool([string]$Tool, [string[]]$Options) {
    "> $Tool $($Options -join ' ')"
    & (Join-Path $Bin $Tool) @Options
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
}

Push-Location -LiteralPath $out
try {
    & {
        "Start: $(Get-Date -Format o)"
        "Directory: $PWD"
        "Tools: $Bin"
        foreach ($tool in 'armcc.exe','armlink.exe','fromelf.exe') {
            Invoke-ArmTool $tool @('--vsn')
        }
        $cc = @('--cpu=Cortex-M3','--thumb','--c99','-O2','-c')
        # Change only the startup call. The HSE gate then invokes blink.c's run().
        Invoke-ArmTool armcc.exe ($cc + @('-Drun=start_hse','..\..\startup.c','-o','startup.o'))
        Invoke-ArmTool armcc.exe ($cc + @('..\..\hse_blink.c','-o','hse_blink.o'))
        Invoke-ArmTool armcc.exe ($cc + @('..\..\blink.c','-o','blink.o'))
        Invoke-ArmTool armlink.exe @('--cpu=Cortex-M3','--no_scanlib','--entry=Reset_Handler',
            '--scatter','..\..\stm32f103c8.sct','--info=sizes','startup.o','hse_blink.o',
            'blink.o','--output','hse_blink.axf')
        Invoke-ArmTool fromelf.exe @('--bin','--output','hse_blink.bin','hse_blink.axf')
        Invoke-ArmTool fromelf.exe @('--text','-c','--output','hse_blink.dis','hse_blink.axf')
        'SHA256:'
        foreach ($path in '..\..\build_hse.ps1','..\..\stm32f103c8.sct','..\..\board.h',
                 '..\..\startup.c','..\..\hse_blink.c','..\..\blink.c','hse_blink.axf','hse_blink.bin') {
            $file = Get-Item -LiteralPath $path
            $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
            "$hash  $($file.Name)  $($file.Length) bytes"
        }
        "Success: $(Get-Date -Format o)"
    } | Tee-Object -FilePath 'build_hse.txt'
} finally {
    Pop-Location
}
