# Use the interactive desktop. A successful open must include a new Open File
# submission, a completed UIA call and a quiet interval on the same main HWND.
param(
    [Parameter(Mandatory)][string]$Path,
    [switch]$SaveCurrent,
    [ValidateRange(1, 120)][int]$TimeoutSec = 24,
    [ValidateRange(0, 120)][int]$BootWaitSec = 12,
    [switch]$DiscardCurrent,
    [int]$ExpectedProcessId,
    [long]$ExpectedHandle,
    [string]$ExpectedCurrent
)
$ErrorActionPreference = 'Stop'
$watch = [Diagnostics.Stopwatch]::StartNew()
$job = $null
$code = 1

function Assert-PtOriginal($Main) {
    if (!$expected) { return }
    if ($original) {
        if (!(Test-PtTitle $Main.Title $original)) { throw 'WRONG-ORIGINAL-PROJECT' }
    } elseif ($Main.Title -cne 'Cisco Packet Tracer') { throw 'NOT-BLANK' }
}

function Confirm-PtSwitch($Dialog) {
    if (-not $SaveCurrent -and -not $DiscardCurrent) {
        throw 'UNSAVED resolve the prompt manually or retry with -SaveCurrent or -DiscardCurrent'
    }
    # PT hides this modal's Qt buttons from UIA. Only use the measured
    # three-button layout, in the foreground, with a verified cursor hit.
    $rect = New-Object PtCtl.Native+Rect
    if (-not [PtCtl.Native]::GetWindowRect($Dialog.Handle, [ref]$rect)) { throw 'DIALOG-LAYOUT no rectangle' }
    $width = $rect.Right - $rect.Left
    $height = $rect.Bottom - $rect.Top
    if ($Dialog.ClassName -ceq 'Qt5159QWindowIcon' -and $width -eq 434 -and $height -eq 131) {
        $yesOffset = 219  # PT 8.2.0
    } elseif ($Dialog.ClassName -cmatch '^Qt6\d+QWindow\w*$' -and $width -ge 460 -and $width -le 525 -and
        $height -ge 120 -and $height -le 145) {
        $yesOffset = 220  # PT 9.0.1
    } else { throw "DIALOG-LAYOUT class=$($Dialog.ClassName) size=${width}x${height}" }
    $x = if ($SaveCurrent) { $rect.Right - $yesOffset } else { $rect.Right - 138 }
    $visible = @(Get-PtWindows)
    $source = Get-PtMain $visible $target
    Assert-PtOriginal $source
    $prompt = @($visible | Where-Object { $_.Handle -eq $Dialog.Handle -and $_.ProcessId -eq $source.ProcessId -and
        $_.Title -ceq 'Open -- Cisco Packet Tracer' -and $_.ClassName -ceq $Dialog.ClassName })
    if ($source.Title -cne $target.Title -or $visible.Count -ne 2 -or $prompt.Count -ne 1) { throw 'SWITCH-TARGET-CHANGED' }
    if (-not [PtCtl.Native]::Click($Dialog, $x, ($rect.Top + 100))) { throw 'CLICK-BLOCKED save prompt' }
}

try {
    if ($SaveCurrent -and $DiscardCurrent) { throw 'CONFLICT -SaveCurrent and -DiscardCurrent' }
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    . (Join-Path $PSScriptRoot 'pt_automation.ps1')
    $full = Resolve-PtPath $Path
    $expected = Get-PtOwner $ExpectedProcessId $ExpectedHandle
    $original = $null
    if ($ExpectedCurrent) {
        if (!$expected) { throw 'EXPECTED-PID-AND-HWND' }
        $original = Resolve-PtPath $ExpectedCurrent
    }

    $code = 2
    $bootLimit = [Math]::Min($BootWaitSec, $TimeoutSec)
    do {
        $windows = @(Get-PtWindows)
        $target = Get-PtMain $windows $expected
        if ($target) { break }
        Assert-PtStartup $windows
        if (-not (Get-Process -Name PacketTracer -ErrorAction SilentlyContinue)) { throw 'NOWINDOW Packet Tracer is not running' }
        if ($watch.Elapsed.TotalSeconds -ge $bootLimit) { throw "NOWINDOW TITLES=[$($windows.Title -join ' | ')]" }
        Start-Sleep -Milliseconds 300
    } while ($true)
    Assert-PtClear $windows $target
    Assert-PtOriginal $target
    if (Test-PtTitle $target.Title $full) {
        # The on-disk file may have been replaced since this window loaded it.
        throw "ALREADY-OPEN PATH=$full use a distinct file name to verify a fresh load"
    }

    $code = 3
    $job = Start-PtAction $target @{ OpenFile=$true; Name='Open'; Index=-1; Action='invoke' }
    $invokeLimit = [Math]::Min([double]$TimeoutSec, ($watch.Elapsed.TotalSeconds + 9.0))
    while (-not $job.State.Acting) {
        $null = Receive-PtAction $job
        if ($watch.Elapsed.TotalSeconds -ge $invokeLimit) { throw 'TIMEOUT toolbar Open' }
        Start-Sleep -Milliseconds 100
    }

    $promptHandle = [IntPtr]::Zero
    $submittedHandle = [IntPtr]::Zero
    $stableSince = $null
    while ($watch.Elapsed.TotalSeconds -lt $TimeoutSec) {
        Start-Sleep -Milliseconds 200
        $code = 3
        $null = Receive-PtAction $job
        $code = 2
        $windows = @(Get-PtWindows)
        $main = Get-PtMain $windows $target
        $others = @($windows | Where-Object { $_.Handle -ne $target.Handle })
        $code = 4
        if ($others.Count) {
            $stableSince = $null
            # A progress-bar-server window may belong to a helper PID. Wait
            # for it to vanish, but never send messages to another process.
            $dialogs = @($others | Where-Object { $_.Title -cne 'Please wait. Opening file...' })
            $saving = $false
            if ($SaveCurrent -and $promptHandle -ne [IntPtr]::Zero -and $submittedHandle -eq [IntPtr]::Zero) {
                $count = $dialogs.Count
                $dialogs = @($dialogs | Where-Object { -not (Test-PtSaveProgress $_) })
                $saving = $dialogs.Count -lt $count
            }
            if ($dialogs.Count -eq 0) { continue }
            if ($dialogs.Count -ne 1 -or $dialogs[0].ProcessId -ne $target.ProcessId) {
                throw "DIALOG PID=$($dialogs.ProcessId -join ',') TITLE=[$($dialogs.Title -join ' | ')]"
            }
            $dialog = $dialogs[0]
            if ($dialog.Title -ceq 'Open -- Cisco Packet Tracer' -and $submittedHandle -eq [IntPtr]::Zero) {
                if ($promptHandle -eq $dialog.Handle) { continue }
                if ($promptHandle -ne [IntPtr]::Zero) { throw 'DIALOG repeated save prompt' }
                Confirm-PtSwitch $dialog
                $promptHandle = $dialog.Handle
                continue
            }
            if ($dialog.ClassName -ceq '#32770' -and $dialog.Title -ceq 'Open File') {
                if ($saving) { continue }
                if ($submittedHandle -eq $dialog.Handle) { continue }
                if ($submittedHandle -ne [IntPtr]::Zero) { throw 'DIALOG repeated Open File' }
                if (-not [PtCtl.Native]::SubmitFile($dialog, $full)) { throw 'DIALOG-LAYOUT Open File edit 1148 / button 1 or path readback failed' }
                $submittedHandle = $dialog.Handle
                continue
            }
            throw "DIALOG PID=$($dialog.ProcessId) CLASS=$($dialog.ClassName) TITLE=[$($dialog.Title)]"
        }

        if ($submittedHandle -eq [IntPtr]::Zero -or -not $job.Complete -or
            -not [PtCtl.Native]::IsWindowEnabled($main.Handle) -or -not (Test-PtTitle $main.Title $full)) {
            $stableSince = $null
            continue
        }
        if ($null -eq $stableSince) { $stableSince = $watch.ElapsedMilliseconds }
        if ($watch.ElapsedMilliseconds - $stableSince -ge 1800) {
            "LOADED title=$($main.Title)"
            "PID=$($main.ProcessId) HWND=$($main.Handle)"
            exit 0
        }
    }
    $code = 5
    throw "TIMEOUT PATH=$full TITLES=[$($windows.Title -join ' | ')]"
} catch { "ERR=$($_.Exception.Message)"; exit $code }
finally { if ($job) { Stop-PtAction $job } }
