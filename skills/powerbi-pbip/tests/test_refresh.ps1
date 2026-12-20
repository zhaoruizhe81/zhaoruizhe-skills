#Requires -Version 7.0
# 在 Windows 上仅载入函数定义，不启动 Desktop 或向真实窗口发送输入。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$file = Join-Path $PSScriptRoot '../scripts/pbip/desktop.ps1'
$ast = [Management.Automation.Language.Parser]::ParseFile($file,[ref]$null,[ref]$null)
foreach ($node in $ast.EndBlock.Statements) {
    if ($node -is [Management.Automation.Language.FunctionDefinitionAst] -and
        $node.Name -in 'Invoke-DataRefresh','Wait-DesktopState') {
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
function Find-DesktopItem($root,$names) {
    if ($names -contains '保存') { return New-TestButton 'save' }
    if ($root.Current.Name -ne '加载') { return }
    if ($names -contains '关闭') { return New-TestButton 'close' }
    if ($names -contains '在计算过程中遇到了循环引用。' -and $script:case -ne 'other') { return $true }
}

$window = [pscustomobject]@{Current=@{Name='Demo'}}
$window | Add-Member ScriptMethod FindAll {
    if ($script:case -eq 'pass' -or ($script:case -eq 'recover' -and $script:loads -eq 2)) { return @() }
    $dialog = [pscustomobject]@{Current=@{Name='加载'}}
    $dialog | Add-Member ScriptMethod FindAll {
        return @([pscustomobject]@{Current=@{Name='以下错误阻止了 3 个查询:'}})
    }
    return @($dialog)
}

foreach ($case in 'pass','recover','persistent','other') {
    $loads = $closed = 0
    $result = 'OK'
    try { Invoke-DataRefresh $window } catch { $result = $_.Exception.Message }
    $expected = switch ($case) {
        'persistent' { '在计算过程中遇到了循环引用。' }
        'other' { '以下错误阻止了 3 个查询:' }
        default { 'OK' }
    }
    $retries = [int]($case -in 'recover','persistent')
    if ($loads -ne 1+$retries -or $closed -ne $retries -or $result -ne $expected) {
        throw "$case loads=$loads closed=$closed result=$result"
    }
    "$case OK"
}
