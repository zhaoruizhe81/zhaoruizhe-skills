param([Parameter(Mandatory)][string]$Kernel, [Parameter(Mandatory)][string]$Out,
      [string]$ArmccBin=$env:ARMCC_BIN, [ValidateSet('core','simple','queue','wide','fp','cm4f')][string]$Mode='queue',
      [ValidateSet('stock','bytes')][string]$Copy='stock',
      [ValidateSet('ticks','runtime','constant')][string]$Delay='ticks',
      [switch]$EarlyFpu,
      [ValidateRange(0,3)][int]$Opt=2,
      [ValidateSet('stock','priority','masked','unmask')][string]$Startup='unmask')
$ErrorActionPreference='Stop'
$Kernel=(Resolve-Path $Kernel).Path
$ArmccBin=(Resolve-Path $ArmccBin).Path
$Out=(New-Item -ItemType Directory -Path $Out).FullName
function Invoke-ArmTool([string]$Name, [string[]]$Flags) {
    & (Join-Path $ArmccBin "$Name.exe") @Flags
    if ($LASTEXITCODE) { throw "$Name failed ($LASTEXITCODE)" }
}
Push-Location $PSScriptRoot
try {
    $cpu=@('--cpu=Cortex-M4','--fpu=SoftVFP')
    $port="$Kernel/portable/RVDS/ARM_CM3"
    $flags=@()
    if ($Delay -ne 'ticks') {
        if ($Mode -ne 'simple') { throw '-Delay requires simple mode' }
        $flags+=if ($Delay -eq 'runtime') {'-DDEMO_DELAY=1'} else {'-DDEMO_DELAY=2'}
    }
    if ($Mode -in @('fp','cm4f')) {
        $cpu=@('--cpu=Cortex-M4','--fpu=FPv4-SP')
        $port="$Kernel/portable/RVDS/ARM_CM4F"
        if ($Mode -eq 'fp') { $flags+='-DDEMO_FP=1' }
    }
    $sources=@('board.c')
    if ($Mode -eq 'core') { $flags+='-DCORE_PROBE=1' }
    else {
        if ($Mode -eq 'simple') { $flags+='-DDEMO_SIMPLE=1' }
        $portSource="$port/port.c"
        $expected=if ($Mode -in @('fp','cm4f')) {'3bfdcbc58bfe263994669b1c08d9c2dd62df658ed5ec4f16cb7e6327b956a6a0'} else {'6cd031959a82070aa304b60cd545d8030980965b64aae41911b614fb6f1638d1'}
        if ((Get-FileHash $portSource).Hash -ne $expected) { throw 'Expected unmodified FreeRTOS-Kernel V11.1.0 RVDS port (LF)' }
        if ($Startup -eq 'priority') { $flags+='-DSET_SVC_PRIORITY=1' }
        if ($Startup -in @('unmask','masked')) {
            # Simulation only. Never change the installed kernel or its critical sections.
            $text=[IO.File]::ReadAllText($portSource)
            if ([regex]::Matches($text,'    svc 0').Count -ne 1) { throw 'Unexpected SVC startup sequence' }
            $value=if ($Startup -eq 'masked') {'0x80'} else {'0'}
            $portSource="$Out/port.c"
            [IO.File]::WriteAllText($portSource,$text.Replace('    svc 0',"    mov r0, #$value`n    msr basepri, r0`n    svc 0"))
        }
        if ($Mode -eq 'wide') { $flags+='-DDEMO_WIDE=1' }
        $queueSource="$Kernel/queue.c"
        if ($Copy -eq 'bytes') {
            $helper=@'
#include <string.h>
static void copy_bytes(void *dst, const void *src, size_t n)
{
    volatile unsigned char *d = dst;
    const volatile unsigned char *s = src;
    while (n--) *d++ = *s++;
}
'@
            $text=[IO.File]::ReadAllText($queueSource)
            if ([regex]::Matches($text,'memcpy\(').Count -ne 5 -or !$text.Contains('#include <string.h>')) { throw 'Unexpected queue source' }
            $queueSource="$Out/queue.c"
            [IO.File]::WriteAllText($queueSource,$text.Replace('memcpy(', 'copy_bytes(').Replace('#include <string.h>', $helper))
        }
        $sources+=@('tasks_demo.c',"$Kernel/tasks.c","$Kernel/list.c",$queueSource,$portSource)
    }
    Invoke-ArmTool armcc @('--vsn')
    $objs=@("$Out/start.o")
    $asmFlags=@()
    if ($EarlyFpu) { $asmFlags+=@('--predefine','EARLY_CPACR SETA 1') }
    Invoke-ArmTool armasm ($cpu+$asmFlags+@('--apcs=interwork','-o',$objs[0],'start.s'))
    if ($Mode -eq 'fp') {
        Invoke-ArmTool armasm ($cpu+@('--apcs=interwork','-o',"$Out/fp.o",'fp.s'))
        $objs+="$Out/fp.o"
    }
    foreach ($src in $sources) {
        $obj=Join-Path $Out ([IO.Path]::GetFileNameWithoutExtension($src)+'.o')
        Invoke-ArmTool armcc ($cpu+$flags+@('--thumb','--c99',"-O$Opt",'--split_sections','-I.',"-I$Kernel/include","-I$port",'-c',$src,'-o',$obj))
        $objs+=$obj
    }
    Invoke-ArmTool armlink (@('--cpu=Cortex-M4','--scatter=link.sct','--entry=Reset_Handler','--map','--symbols',"--list=$Out/rtos.map",'-o',"$Out/rtos.axf")+$objs)
    Invoke-ArmTool fromelf @('--i32combined',"--output=$Out/rtos.hex","$Out/rtos.axf")
    Copy-Item rtos.json,wave.json $Out
    Write-Output "$Mode $Startup $Copy $Delay -O$Opt SHA256 $((Get-FileHash $Out/rtos.hex).Hash)"
} finally { Pop-Location }
