param(
    [string]$ArmccBin = $env:ARMCC_BIN,
    [string]$OutDir = (Join-Path $PSScriptRoot 'rebuild')
)

$ErrorActionPreference = 'Stop'
if (-not $ArmccBin) {
    $mdk = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\WOW6432Node\Keil\Products\MDK' -ErrorAction SilentlyContinue).Path
    if ($mdk) { $ArmccBin = Join-Path $mdk 'ARMCC/bin' }
}
if (-not $ArmccBin) { throw 'Pass -ArmccBin or set ARMCC_BIN to the ARM Compiler 5 bin directory.' }
$ArmccBin = (Resolve-Path -LiteralPath $ArmccBin).Path

function Invoke-ArmTool([string]$Tool, [string[]]$Flags) {
    "> $Tool $($Flags -join ' ')"
    & (Join-Path $ArmccBin "$Tool.exe") @Flags
    if ($LASTEXITCODE -ne 0) { throw "$Tool exited with $LASTEXITCODE" }
    "Exit code: $LASTEXITCODE"
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Push-Location -LiteralPath $OutDir
try {
    if ($PWD.Path -eq $PSScriptRoot) { throw 'Choose a separate output directory.' }
    & {
        "Host: $env:COMPUTERNAME"
        Invoke-ArmTool armcc @('--vsn')
        Invoke-ArmTool armlink @('--vsn')
        Invoke-ArmTool fromelf @('--vsn')
        foreach ($file in 'native.c', 'native.sct') {
            Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination . -Force
            "$((Get-FileHash -LiteralPath $file).Hash)  $file"
        }
        $cpu = @('--cpu=Cortex-M4', '--fpu=none')
        Invoke-ArmTool armcc ($cpu + @('--c99', '--thumb', '-O2', '-c', 'native.c', '-o', 'native.o'))
        Invoke-ArmTool armlink ($cpu + @('--no_scanlib', '--no_comment_section', '--entry=Reset_Handler',
            '--scatter=native.sct', '--map', '--symbols', '--list=native.map', 'native.o', '-o', 'native.axf'))
        Invoke-ArmTool fromelf @('--i32combined', '--output=native.hex', 'native.axf')
        Invoke-ArmTool fromelf @('--text', '-c', '--output=native.dis', 'native.axf')
        $map = Get-Content -LiteralPath 'native.map' -Raw
        $code = Get-Content -LiteralPath 'native.dis' -Raw
        if ($map -notmatch '(?m)^\s+pixels\s+0x20000000\s+Data\s+128\b' -or
            $map -notmatch '(?m)^\s+0x20000000\s+0x00000080\s+Zero\s+RW\b') {
            throw 'Expected one 128-byte zero-initialization section for the OLED buffer.'
        }
        if ($code -notmatch '(?ms)^    oled_page\r?\n.{0,700}?\bSTRB\b.{0,250}?\bCMP\b[^\n]*#0x80' -or
            $map -match '\b(?:__main|__scatterload|__aeabi_memclr\w*|memset)\b') {
            throw 'Expected explicit byte stores for the OLED buffer and no C startup or memory helpers.'
        }
        'Verified the 128-byte OLED buffer, explicit byte clear, and absence of C startup or memory helpers.'
        "$((Get-FileHash -LiteralPath 'native.hex').Hash)  native.hex"
    } | Tee-Object -FilePath 'build.txt'
} finally {
    Pop-Location
}
