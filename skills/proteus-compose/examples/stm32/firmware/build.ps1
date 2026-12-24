param(
    [string]$Bin = 'E:\Tools\Keil_v5\ARM\ARMCC\bin',
    [string]$OutDir = (Join-Path $PSScriptRoot 'rebuild')
)

$ErrorActionPreference = 'Stop'
$Bin = (Resolve-Path -LiteralPath $Bin).Path

function Invoke-ArmTool([string]$Tool, [string[]]$Options) {
    "> $Tool $($Options -join ' ')"
    & (Join-Path $Bin $Tool) @Options
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
}

function Show-Digest([string]$Path) {
    $file = Get-Item -LiteralPath $Path
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
    "$hash  $($file.Name)  $($file.Length) bytes"
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Push-Location -LiteralPath $OutDir
try {
    $src = Resolve-Path -Relative -LiteralPath $PSScriptRoot
    & {
        "Start: $(Get-Date -Format o)"
        "Directory: $PWD"
        "Tools: $Bin"
        "PowerShell: $($PSVersionTable.PSVersion)"
        foreach ($tool in 'armcc.exe','armlink.exe','fromelf.exe') {
            Invoke-ArmTool $tool @('--vsn')
        }
        'SHA256 inputs:'
        foreach ($file in 'build.ps1','stm32f103c8.sct','board.h','startup.c','blink.c','button.c') {
            Show-Digest (Join-Path $src $file)
        }
        foreach ($unit in 'startup','blink','button') {
            Invoke-ArmTool armcc.exe @('--cpu=Cortex-M3','--thumb','--c99','-O2','-c',
                (Join-Path $src "$unit.c"),'-o',"$unit.o")
        }
        foreach ($app in 'blink','button') {
            Invoke-ArmTool armlink.exe @('--cpu=Cortex-M3','--no_scanlib','--entry=Reset_Handler',
                '--scatter',(Join-Path $src 'stm32f103c8.sct'),'--info=sizes',
                'startup.o',"$app.o",'--output',"$app.axf")
            # Keep the original ARM ELF container, including the same symbol table.
            Copy-Item -LiteralPath "$app.axf" -Destination "$app.elf" -Force
            Invoke-ArmTool fromelf.exe @('--i32','--output',"$app.hex","$app.axf")
            Invoke-ArmTool fromelf.exe @('--bin','--output',"$app.bin","$app.axf")
            Invoke-ArmTool fromelf.exe @('--text','-c','--output',"$app.dis","$app.axf")
            $image = [IO.File]::ReadAllBytes((Get-Item "$app.bin").FullName)
            $sp = [BitConverter]::ToUInt32($image, 0)
            $pc = [BitConverter]::ToUInt32($image, 4)
            if ($image.Length -gt 65536 -or $sp -ne 0x20005000 -or ($pc -band 1) -eq 0 -or
                $pc -lt 0x08000041 -or $pc -ge (0x08000000 + $image.Length)) {
                throw "Invalid Flash size or reset vector in $app.bin"
            }
            'Flash=0x08000000 SP=0x{0:X8} Reset=0x{1:X8}' -f $sp,$pc
            'SHA256 outputs (bin = Flash bytes):'
            foreach ($ext in 'axf','elf','hex','bin') { Show-Digest "$app.$ext" }
        }
        "Success: $(Get-Date -Format o)"
    } | Tee-Object -FilePath 'build.txt'
} finally {
    Pop-Location
}
