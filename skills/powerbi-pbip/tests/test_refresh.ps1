#Requires -Version 7.0
# 在 Windows 上仅载入函数定义，不启动 Desktop 或向真实窗口发送输入。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$file = Join-Path $PSScriptRoot '../scripts/pbip/desktop.ps1'
$ast = [Management.Automation.Language.Parser]::ParseFile($file,[ref]$null,[ref]$null)
foreach ($node in $ast.EndBlock.Statements) {
    if ($node -is [Management.Automation.Language.FunctionDefinitionAst] -and
        $node.Name -in 'Invoke-DataRefresh','Wait-DesktopState','Get-RefreshDetails','Get-RefreshClose') {
        . ([scriptblock]::Create($node.Extent.Text))
    }
}

$app = @{HasExited=$false}
$scope = [Windows.Automation.TreeScope]::Descendants
function Start-Sleep {}
function New-TestButton($name) {
    $button = [pscustomobject]@{Name=$name; Current=@{IsEnabled=$true}}
    $button | Add-Member ScriptMethod GetCurrentPattern { $this }
    $button | Add-Member ScriptMethod Invoke {
        if ($this.Name -eq 'load') { $script:loads++ } else { $script:closed++ }
    }
    return $button
}
function Get-DataRefreshButton($window) { New-TestButton 'load' }
function Save-RefreshFailure($dialog,$attempt,$detail,$retry) {
    $script:logs += @{detail=$detail;retry=$retry;attempt=$attempt}
}
function Find-DesktopItem($root,$names) {
    if ($names -contains '保存') { return New-TestButton 'save' }
    if ($root.Current.Name -ne '加载') { return }
    if ($names -contains '在计算过程中遇到了循环引用。' -and $script:case -ne 'other') { return $true }
}

$window = [pscustomobject]@{Current=@{Name='Demo'}}
$window | Add-Member ScriptMethod FindAll {
    if ($script:case -eq 'pass' -or ($script:case -eq 'recover' -and $script:loads -eq 2) -or
        ($script:case -eq 'loading' -and $script:seen++ -gt 0)) { return @() }
    $dialog = [pscustomobject]@{Current=@{Name='加载'}}
    $dialog | Add-Member ScriptMethod FindAll {
        $close = New-TestButton 'close'
        $close.Current.Name='关闭'
        $close.Current.ControlType=[Windows.Automation.ControlType]::Button
        if ($script:case -eq 'loading') { $close.Current.ClassName='o-action-button role-close' }
        $close
        [pscustomobject]@{Current=@{Name='财务年报'}}
        if ($script:case -in 'other','mixed') { [pscustomobject]@{Current=@{Name='找不到表的“TotalAssets”列。'}} }
        if ($script:case -ne 'other') { [pscustomobject]@{Current=@{Name='在计算过程中遇到了循环引用。'}} }
    }
    return @($dialog)
}

foreach ($case in 'pass','loading','recover','persistent','other','mixed') {
    $loads = $closed = $seen = 0
    $logs = @()
    $result = 'OK'
    try { Invoke-DataRefresh $window } catch { $result = $_.Exception.Message }
    $expected = switch ($case) {
        'persistent' { "数据刷新失败`n财务年报`n在计算过程中遇到了循环引用。" }
        'other' { "数据刷新失败`n财务年报`n" + '找不到表的“TotalAssets”列。' }
        'mixed' { "数据刷新失败`n财务年报`n" + '找不到表的“TotalAssets”列。' + "`n在计算过程中遇到了循环引用。" }
        default { 'OK' }
    }
    $retries = [int]($case -in 'recover','persistent')
    if ($logs.Count -ne $retries + [int]($result -ne 'OK') -or
        ($retries -and !$logs[0].retry) -or ($result -ne 'OK' -and ($logs[-1].retry -or $logs[-1].detail -ne $result))) {
        throw "$case diagnostics mismatch $result"
    }
    if ($loads -ne 1+$retries -or $closed -ne $retries -or $result -ne $expected) {
        throw "$case loads=$loads closed=$closed result=$result"
    }
    "$case OK"
}
