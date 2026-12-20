#Requires -Version 7.0
param([Parameter(Mandatory)][string]$Source,
      [ValidateSet('pbip','pbix','verify','export','query')][string]$Action,
      [string]$QueryDirectory)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -Namespace Pbi -Name Window -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint id);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(
    IntPtr h, uint message, IntPtr capacity, System.Text.StringBuilder text, uint flags, uint timeout, out IntPtr result);
'@
$exe = Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop\bin\PBIDesktop.exe'
$item = Get-Item -LiteralPath $Source
$refresh = $Action -eq 'export'
if ($refresh) {
    if ($item.Extension -ne '.pbip') { throw '首次刷新只适用于新生成的 PBIP' }
    $Action = 'pbix'
}
$target = [IO.Path]::ChangeExtension($item.FullName, $Action)
if ($Action -notin 'verify','query' -and (Test-Path -LiteralPath $target)) { throw "目标已存在 $target" }
$shell = New-Object -ComObject WScript.Shell
$scope = [Windows.Automation.TreeScope]::Descendants

function Wait-DesktopState($label, [scriptblock]$Test, $seconds=15) {
    $until = [DateTime]::UtcNow.AddSeconds($seconds)
    do {
        if ($app.HasExited) { throw "Desktop 已退出 ($label)" }
        try {
            $result = & $Test
            if ($result) { return $result }
        } catch [Windows.Automation.ElementNotAvailableException] {}
        Start-Sleep -Milliseconds 350
    } while ([DateTime]::UtcNow -lt $until)
    throw "等待 $label 超时 ($($app.MainWindowTitle))"
}

function Find-DesktopItem($root, $names) {
    foreach ($name in $names) {
        $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$name)
        $element = $root.FindFirst($scope, $condition)
        if ($element) { return $element }
    }
}

function Send-DesktopKey($keys) {
    [uint32]$owner = 0
    [void][Pbi.Window]::GetWindowThreadProcessId([Pbi.Window]::GetForegroundWindow(), [ref]$owner)
    if ($owner -ne $app.Id) { throw '窗口焦点已变化，停止输入' }
    $shell.SendKeys($keys)
    Start-Sleep -Milliseconds 400
}

function Get-DesktopFocus($automationId) {
    $el = [Windows.Automation.AutomationElement]::FocusedElement
    if ($el.Current.ProcessId -eq $app.Id -and $el.Current.AutomationId -eq $automationId) { return $el }
}

function Get-DataRefreshButton($window) {
    $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'立即刷新')
    foreach ($button in $window.FindAll($scope,$condition)) {
        $bar = [Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($button)
        if ($bar.Current.Name -like '*不完整数据*' -and $button.Current.IsEnabled) { return $button }
    }
}

function Get-RefreshDetails($dialog) {
    $names = foreach ($element in $dialog.FindAll($scope,[Windows.Automation.Condition]::TrueCondition)) {
        $name = $element.Current.Name
        if ($name -and $name -notin '关闭','取消','确定') { $name.Trim() }
    }
    @($names | Select-Object -Unique) -join "`n"
}

function Get-RefreshClose($dialog) {
    # 标题栏的叉号始终叫“关闭”，底部的关闭按钮才表示加载结束。
    $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'关闭')
    foreach ($button in $dialog.FindAll($scope,$condition)) {
        if ($button.Current.IsEnabled -and $button.Current.ClassName -notmatch 'role-close' -and
            $button.Current.ControlType -eq [Windows.Automation.ControlType]::Button) { return $button }
    }
}

function Save-RefreshFailure($dialog, $attempt, $detail, $retry) {
    $folder = "$($item.FullName).refresh-$([guid]::NewGuid().ToString('N'))"
    try {
        $null = [IO.Directory]::CreateDirectory($folder)
        $image = $null
        $title = $null
        if ($dialog) {
            try {
                $title = $dialog.Current.Name
                Add-Type -AssemblyName System.Drawing
                $rect = $dialog.Current.BoundingRectangle
                $bitmap = [Drawing.Bitmap]::new([int]$rect.Width,[int]$rect.Height)
                try {
                    $graphics = [Drawing.Graphics]::FromImage($bitmap)
                    try { $graphics.CopyFromScreen([int]$rect.X,[int]$rect.Y,0,0,$bitmap.Size) }
                    finally { $graphics.Dispose() }
                    $bitmap.Save((Join-Path $folder 'dialog.png'),[Drawing.Imaging.ImageFormat]::Png)
                    $image = 'dialog.png'
                } finally { $bitmap.Dispose() }
            } catch { Write-Warning "刷新弹窗截图失败 $($_.Exception.Message)" }
        }
        [ordered]@{source=$item.FullName; timestamp=[datetime]::UtcNow; attempt=$attempt; retry=$retry
            dialog=$title; details=$detail; screenshot=$image} |
            ConvertTo-Json | Set-Content -LiteralPath (Join-Path $folder 'error.json') -Encoding utf8
        [Console]::Error.WriteLine("刷新诊断目录 $folder")
    } catch { Write-Warning "写入刷新诊断失败 $($_.Exception.Message)" }
}

function Invoke-DataRefresh($root) {
    $windowType = [Windows.Automation.PropertyCondition]::new(
        [Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::Window)
    $cycle = '在计算过程中遇到了循环引用。'
    foreach ($attempt in 1,2) {
        $context = @{dialog=$null; details=''}
        try {
            $button = Wait-DesktopState '数据不完整提示' { Get-DataRefreshButton $root }
            $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            Start-Sleep -Seconds 3
            $state = Wait-DesktopState '数据刷新完成' {
                foreach ($dialog in $root.FindAll($scope,$windowType)) {
                    $title = $dialog.Current.Name
                    if ($title -notin '加载','刷新','应用查询更改','错误','加载失败','刷新失败') { continue }
                    $context.dialog = $dialog
                    $context.details = Get-RefreshDetails $dialog
                    $close = Get-RefreshClose $dialog
                    if ($close -and $attempt -eq 1 -and (Find-DesktopItem $dialog @($cycle)) -and
                        $context.details -notmatch '找不到|不存在|无法转换|\.Error\b|访问被拒绝') {
                        return $close
                    }
                    if ($close -or $title -in '错误','加载失败','刷新失败') { throw '数据刷新失败' }
                    return $false
                }
                if (Find-DesktopItem $root @('错误','加载失败','关闭并取消')) { throw '数据刷新报错' }
                if (Find-DesktopItem $root @('立即刷新','正在计算','正在加载')) { return $false }
                return (Find-DesktopItem $root @('保存')).Current.IsEnabled
            } 240
        } catch {
            $detail = $_.Exception.Message
            if ($context.dialog) {
                try {
                    $latest = Get-RefreshDetails $context.dialog
                    if ($latest) { $context.details = $latest }
                } catch {}
            }
            if ($context.details) { $detail += "`n$($context.details)" }
            Save-RefreshFailure $context.dialog $attempt $detail $false
            [Console]::Error.WriteLine($detail)
            throw $detail
        }
        if ($state -is [bool]) { return }
        # 只对已结束且有明确错误的首次加载重试，不能在计算中再次提交。
        Save-RefreshFailure $context.dialog $attempt $context.details $true
        Write-Warning "$cycle 关闭错误窗口后重试一次。`n$($context.details)"
        $state.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        Wait-DesktopState '关闭加载错误' { !(Find-DesktopItem $root @($cycle)) } | Out-Null
    }
}

$app = Start-Process $exe -ArgumentList ('"' + $item.FullName + '"') -PassThru
try {
    $root = Wait-DesktopState '报表加载' {
        $app.Refresh()
        if ($app.MainWindowTitle -match '无法打开文档|Cannot open document') { throw $app.MainWindowTitle }
        if ($app.MainWindowHandle -and $app.MainWindowTitle.StartsWith($item.BaseName)) {
            $window = [Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
            if (Find-DesktopItem $window @('保存','Save')) { return $window }
        }
    } 75
    Start-Sleep -Seconds 2
    if (Find-DesktopItem $root @('无法打开文档','Cannot open document','你的报表存在无法解决的问题')) { throw '报表加载错误' }
    if ($Action -eq 'verify') { return }
    if ($Action -eq 'query') {
        if (!$QueryDirectory -or $item.Extension -ne '.pbix') { throw '模型验收需要 PBIX 文件和查询目录' }
        . (Join-Path $PSScriptRoot 'query.ps1')
        Invoke-ModelQueries $app.Id $QueryDirectory
        return
    }

    if ($refresh) { Invoke-DataRefresh $root }

    [void]$shell.AppActivate($app.Id)
    Start-Sleep -Milliseconds 600
    Send-DesktopKey '{F12}'
    $more = $false
    $browse = $false
    $field = Wait-DesktopState '另存为文件名' {
        $edit = Get-DesktopFocus '1001'
        if ($edit) { return $edit }
        if (!$script:more) {
            $button = Find-DesktopItem $root @('在文件菜单中查找更多位置以保存文件','Find more locations to save your file in the File menu')
            if ($button) {
                $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
                $script:more = $true
            }
        }
        if (!$script:browse) {
            $button = Find-DesktopItem $root @('浏览此设备','Browse this device')
            if ($button) {
                $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
                $script:browse = $true
            }
        }
    } 25
    # 虚拟化列表在部分 UIA 会话中没有子节点，以文件名框回读的实际扩展名确认选择。
    $positions = if ($Action -eq 'pbip') { @('{END}','{HOME}{DOWN}','{HOME}') } else { @('{HOME}','{HOME}{DOWN}','{END}') }
    foreach ($position in $positions) {
        Send-DesktopKey '{TAB}'
        Send-DesktopKey '%{DOWN}'
        Wait-DesktopState '文件类型列表' { Get-DesktopFocus 'FileTypeControlHost' } | Out-Null
        Send-DesktopKey ($position + '{ENTER}')
        Send-DesktopKey '+{TAB}'
        $name = Wait-DesktopState '文件名确认' {
            $field = Get-DesktopFocus '1001'
            $pattern = $null
            if ($field -and $field.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern,[ref]$pattern)) {
                return $pattern.Current.Value
            }
            # 原生文件名框有时不向 UIA 暴露 ValuePattern，用 WM_GETTEXT 读取同一控件。
            if ($field.Current.NativeWindowHandle) {
                $text = [Text.StringBuilder]::new(1024)
                $length = [IntPtr]::Zero
                [void][Pbi.Window]::SendMessageTimeout($field.Current.NativeWindowHandle,13,$text.Capacity,$text,2,1000,[ref]$length)
                return $text.ToString()
            }
        }
        if ($name -eq [IO.Path]::GetFileName($target)) { break }
    }
    if ($name -ne [IO.Path]::GetFileName($target)) { throw "另存文件名异常 $name" }
    Send-DesktopKey '%s'
    Wait-DesktopState '另存落盘' { (Get-Item -LiteralPath $target -ErrorAction Ignore).Length -gt 0 } 55 | Out-Null
    Start-Sleep -Seconds 2
} catch {
    [Console]::Error.WriteLine($_.ScriptStackTrace)
    throw
} finally {
    if (!$app.HasExited) {
        $app.Refresh()
        [void]$app.CloseMainWindow()
        if (!$app.WaitForExit(8000)) { $app.Kill(); $app.WaitForExit() }
    }
}
