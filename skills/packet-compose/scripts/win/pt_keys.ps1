# Run on the interactive desktop. Each SendKeys item is conditional on the
# original title, PID and foreground HWND still being the unique match.
param(
    [Parameter(Mandatory)][string]$Like,
    [string[]]$Keys = @(),
    [string]$Text = '',
    [string]$PasteKey = '',
    [ValidateRange(0, 20000)][int]$GapMs = 350
)
$ErrorActionPreference = 'Stop'
try {
    . (Join-Path $PSScriptRoot 'pt_windows.ps1')
    $target = Find-PtWindow $Like 5
    $ws = New-Object -ComObject WScript.Shell
    Set-PtForeground $target 700
    Assert-PtWindow $target $Like -Foreground
    Write-PtWindow $target
    if ($Text) { Set-Clipboard -Value $Text }
    $sent = 0
    foreach ($key in @($Keys) + @($PasteKey)) {
        if (-not $key) { continue }
        if ($sent) { Start-Sleep -Milliseconds $GapMs }
        Assert-PtWindow $target $Like -Foreground
        $ws.SendKeys($key)
        $sent++
    }
    "SENT=$sent"
} catch { "ERR=$($_.Exception.Message)"; exit 1 }
exit 0
