param([string]$Out='out/dual-fw',[string]$Bin='E:\Tools\Keil_v5\ARM\ARMCC\bin')
$ErrorActionPreference='Stop'
$Out=(New-Item -ItemType Directory $Out).FullName
function Invoke-DualCompiler($Name, [string[]]$Flags) {
    & "$Bin\$Name.exe" @Flags
    if($LASTEXITCODE){throw "$Name failed ($LASTEXITCODE)"}
}
Push-Location $PSScriptRoot
try {
    $cpu=@('--cpu=Cortex-M4','--fpu=SoftVFP')
    Invoke-DualCompiler armcc @('--vsn')
    Invoke-DualCompiler armasm ($cpu+@('-o',"$Out/start.o",'start.s'))
    foreach ($i in 1,2) {
        $n=@('Master','Slave')[$i-1]
        Invoke-DualCompiler armcc ($cpu+@('--thumb','--c99','-O2',"-DNODE=$i",'-c','node.c','-o',"$Out/$n.o"))
        Invoke-DualCompiler armlink @('--cpu=Cortex-M4','--scatter=link.sct','--entry=Reset_Handler','-o',"$Out/$n.axf","$Out/start.o","$Out/$n.o")
        Invoke-DualCompiler fromelf @('--i32',"--output=$Out/$n.hex","$Out/$n.axf")
    }
    Get-FileHash 'start.s','control.h','node.c','link.sct','build.ps1',"$Out/Master.hex","$Out/Slave.hex" | ForEach-Object {"$($_.Hash) $(Split-Path $_.Path -Leaf)"}
} finally { Pop-Location }
