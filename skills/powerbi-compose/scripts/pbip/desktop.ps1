#Requires -Version 7.0
param([Parameter(Mandatory)][string]$Source,
      [ValidateSet('pbip','pbix','verify','export','query','probe','probeQuery')][string]$Action,
      [string]$QueryDirectory,
      [ValidateRange(1,300)][int]$LoadTimeout=75)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$exe = Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop\bin\PBIDesktop.exe'
if ($Action -in 'probe','probeQuery') {
    Add-Type -Path (Join-Path $PSScriptRoot 'SaveDialog.cs')
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    if (![Pbi.DesktopSession]::Interactive($session)) { throw '导出需要已连接且解锁的 Windows 交互桌面' }
    if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw "导出缺少 Power BI Desktop $exe" }
    $info = [ordered]@{powerShell=$PSVersionTable.PSVersion.ToString(); session=$session; desktop=$exe
        desktopVersion=(Get-Item -LiteralPath $exe).VersionInfo.FileVersion}
    if ($Action -eq 'probeQuery') {
        $dll = Join-Path (Split-Path $exe) 'Microsoft.PowerBI.AdomdClient.dll'
        foreach ($cmd in 'Get-CimInstance','Get-NetTCPConnection') {
            if (!(Get-Command $cmd -ErrorAction Ignore)) { throw "重开验收缺少查询命令 $cmd" }
        }
        if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'query.ps1') -PathType Leaf)) { throw '重开验收缺少 query.ps1' }
        try {
            $assembly = [Reflection.Assembly]::LoadFrom($dll)
            $null = $assembly.GetType('Microsoft.AnalysisServices.AdomdClient.AdomdConnection',$true)
            $info.adomd = $assembly.GetName().Version.ToString()
        } catch { throw "重开验收无法加载 ADOMD $dll" }
    }
    $info | ConvertTo-Json -Compress
    return
}
$item = Get-Item -LiteralPath $Source
$refresh = $Action -eq 'export'
if ($refresh) {
    if ($item.Extension -ne '.pbip') { throw '首次刷新只适用于 PBIP 副本' }
    $Action = 'pbix'
}
$target = [IO.Path]::ChangeExtension($item.FullName, $Action)
if ($Action -notin 'verify','query' -and (Test-Path -LiteralPath $target)) { throw "目标已存在 $target" }
Add-Type -Path (Join-Path $PSScriptRoot 'SaveDialog.cs')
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

function Invoke-SaveMenuItem($root, $names, $tab, $id='') {
    # WebView2 的进程号与宿主不同，搜索范围始终限定在这份报表的主窗口内。
    $type = if ($tab) { [Windows.Automation.ControlType]::TabItem } else { [Windows.Automation.ControlType]::Button }
    $pattern = if ($tab) { [Windows.Automation.SelectionItemPattern]::Pattern } else { [Windows.Automation.InvokePattern]::Pattern }
    $action = Wait-DesktopState $names[0] {
        foreach ($name in $names) {
            $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$name)
            foreach ($el in $root.FindAll($scope,$condition)) {
                $c = $el.Current
                if ($c.ControlType -ne $type -or !$c.IsEnabled -or $c.IsOffscreen -or ($id -and $c.AutomationId -ne $id)) { continue }
                $provider = $null
                if ($el.TryGetCurrentPattern($pattern,[ref]$provider)) { return $provider }
            }
        }
    }
    if ($tab) { $action.Select() } else { $action.Invoke() }
}

function Invoke-DesktopSaveAs($root, $target) {
    if ($root.Current.ProcessId -ne $app.Id) { throw '另存为窗口与 Desktop 实例不匹配' }
    Invoke-SaveMenuItem $root @('文件','File') $true 'Ribbon-file'
    Invoke-SaveMenuItem $root @('另存为','Save as') $true
    Invoke-SaveMenuItem $root @('浏览此设备','Browse this device') $false
    $dialog = Wait-DesktopState '本实例的另存为对话框' { [Pbi.SaveDialog]::Find($app.Id) } 25
    $extension = [IO.Path]::GetExtension($target)
    $dialog.SelectType($extension)
    Wait-DesktopState "切换保存类型到 $extension" { $dialog.HasExtension($extension) } | Out-Null
    $dialog.Submit($target)
    Wait-DesktopState "另存落盘 $target" {
        if (!$dialog.Closed -or !(Test-Path -LiteralPath $target -PathType Leaf)) { return $false }
        try {
            if ($extension -eq '.pbix') {
                $zip = [IO.Compression.ZipFile]::OpenRead($target)
                try { return $null -ne $zip.GetEntry('Version') -and $null -ne $zip.GetEntry('[Content_Types].xml') }
                finally { $zip.Dispose() }
            }
            $project = [IO.File]::ReadAllText($target) | ConvertFrom-Json
            return [bool]$project.artifacts.report.path
        } catch [IO.IOException] { return $false }
          catch [IO.InvalidDataException] { return $false }
          catch [ArgumentException] { return $false }
    } 55 | Out-Null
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

function Assert-RefreshVisible($dialog, $rect) {
    if ($dialog.Current.IsOffscreen -or !$dialog.Current.BoundingRectangle.Equals($rect) -or
        ![Pbi.RefreshCapture]::CanCapture($root.Current.NativeWindowHandle,$app.Id,
                                         $rect.X,$rect.Y,$rect.Width,$rect.Height)) {
        throw '刷新窗口被遮挡、位置变化或归属未确认，跳过截图'
    }
}

function Save-DialogBitmap($dialog, $path) {
    Add-Type -AssemblyName System.Drawing
    $rect = $dialog.Current.BoundingRectangle
    $hostWindow = if ($dialog.Current.NativeWindowHandle -and $dialog.Current.ProcessId -eq $app.Id) { $dialog } else { $root }
    $bounds = $hostWindow.Current.BoundingRectangle
    if (!$bounds.Contains($rect) -or $rect.IsEmpty -or $bounds.Width*$bounds.Height -gt 35000000) {
        throw '弹窗范围不在本轮窗口内'
    }
    $bitmap = [Drawing.Bitmap]::new([int]$bounds.Width,[int]$bounds.Height,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
    try {
        $graphics = [Drawing.Graphics]::FromImage($bitmap)
        try {
            $dc = $graphics.GetHdc()
            try { $ok = [Pbi.RefreshCapture]::Render($hostWindow.Current.NativeWindowHandle,$app.Id,$dc) }
            finally { $graphics.ReleaseHdc($dc) }
        } finally { $graphics.Dispose() }
        if (!$ok -or !$dialog.Current.BoundingRectangle.Equals($rect)) { throw '弹窗绘制失败或位置变化' }
        $area = [Drawing.Rectangle]::new(($rect.X-$bounds.X),($rect.Y-$bounds.Y),$rect.Width,$rect.Height)
        $crop = $bitmap.Clone($area,$bitmap.PixelFormat)
        try {
            $light = 0
            $dark = 255
            for ($y=12; $y -lt $crop.Height-12; $y+=4) {
                for ($x=12; $x -lt $crop.Width-12; $x+=4) {
                    $c = [int]$crop.GetPixel($x,$y).G
                    $light = [Math]::Max($light,$c)
                    $dark = [Math]::Min($dark,$c)
                }
            }
            if ($light-$dark -lt 32) { throw '弹窗仅返回空白画面' }
            $crop.Save($path,[Drawing.Imaging.ImageFormat]::Png)
        } finally { $crop.Dispose() }
    } finally { $bitmap.Dispose() }
}

function Save-RefreshFailure($dialog, $attempt, $detail, $retry) {
    $folder = "$($item.FullName).refresh-$([guid]::NewGuid().ToString('N'))"
    try {
        $null = [IO.Directory]::CreateDirectory($folder)
        $image = $null
        $imageError = $null
        $title = $null
        if ($dialog) {
            try {
                $title = $dialog.Current.Name
                Add-Type -AssemblyName System.Drawing
                $rect = $dialog.Current.BoundingRectangle
                Assert-RefreshVisible $dialog $rect
                $bitmap = [Drawing.Bitmap]::new([int]$rect.Width,[int]$rect.Height)
                try {
                    $graphics = [Drawing.Graphics]::FromImage($bitmap)
                    try { $graphics.CopyFromScreen([int]$rect.X,[int]$rect.Y,0,0,$bitmap.Size) }
                    finally { $graphics.Dispose() }
                    Assert-RefreshVisible $dialog $rect
                    $bitmap.Save((Join-Path $folder 'dialog.png'),[Drawing.Imaging.ImageFormat]::Png)
                    $image = 'dialog.png'
                } finally { $bitmap.Dispose() }
            } catch {
                $screenError = $_.Exception.Message
                try {
                    Save-DialogBitmap $dialog (Join-Path $folder 'dialog.png')
                    $image = 'dialog.png'
                } catch {
                    $imageError = "$screenError / $($_.Exception.Message)"
                    Write-Warning "刷新弹窗截图失败 $imageError"
                }
            }
        }
        [ordered]@{source=$item.FullName; timestamp=[datetime]::UtcNow; attempt=$attempt; retry=$retry
            dialog=$title; details=$detail; screenshot=$image; screenshotError=$imageError} |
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
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($app.Id)"
    if (!$process -or !$process.CommandLine.Contains(('"'+$item.FullName+'"'),[StringComparison]::OrdinalIgnoreCase)) {
        throw '本轮 Desktop 进程参数与输入路径不符'
    }
    $root = Wait-DesktopState '报表加载' {
        $app.Refresh()
        $handle = $app.MainWindowHandle
        if ($handle -ne [IntPtr]::Zero) {
            $window = [Windows.Automation.AutomationElement]::FromHandle($handle)
            if (!$window -or $window.Current.ProcessId -ne $app.Id) { return }
            $problem = if ($app.MainWindowTitle -match '无法打开文档|Cannot open document') { $window }
                       else { Find-DesktopItem $window @('发现问题','无法打开文档','Cannot open document') }
            if ($problem) {
                # 首次识别时弹窗可能仍在布局，正文和最终矩形晚于标题出现。
                Start-Sleep -Milliseconds 1200
                $root = $window
                # Desktop 启动错误可能是独立窗口。不要采集包含其他窗口的父级。
                $panel = $problem
                if ($problem.Current.ControlType -ne [Windows.Automation.ControlType]::Window) {
                    $parent = [Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($problem)
                    if ($parent -and $parent.Current.ProcessId -eq $problem.Current.ProcessId) { $panel = $parent }
                }
                if ($panel.Current.NativeWindowHandle -and $panel.Current.ProcessId -eq $app.Id) { $root = $panel }
                $message = "首次加载失败 $($problem.Current.Name)`n" + (Get-RefreshDetails $panel)
                Save-RefreshFailure $panel 0 $message $false
                throw $message
            }
            if ($app.MainWindowTitle.StartsWith($item.BaseName) -and (Find-DesktopItem $window @('保存','Save'))) { return $window }
        }
    } $LoadTimeout
    Start-Sleep -Seconds 2
    if (Find-DesktopItem $root @('无法打开文档','Cannot open document','你的报表存在无法解决的问题')) { throw '报表加载错误' }
    if ($Action -eq 'verify') { return }
    if ($Action -eq 'query') {
        if (!$QueryDirectory -or $item.Extension -ne '.pbix') { throw '模型验收需要 PBIX 文件和查询目录' }
        . (Join-Path $PSScriptRoot 'query.ps1')
        Read-LocalModel $app.Id (Join-Path $QueryDirectory 'model.json')
        Invoke-ModelQueries $app.Id $QueryDirectory
        return
    }

    if ($refresh) {
        . (Join-Path $PSScriptRoot 'query.ps1')
        $diagnostic = $item.FullName + '.model.json'
        if (Test-Path -LiteralPath $diagnostic) { throw "诊断目标已存在 $diagnostic" }
        try { Invoke-DataRefresh $root } catch {
            $failure = $_
            try { Read-LocalModel $app.Id $diagnostic } catch { Write-Warning '刷新失败时模型未就绪' }
            throw $failure
        }
        Read-LocalModel $app.Id $diagnostic
        $snapshot = Get-Content -Raw -LiteralPath $diagnostic | ConvertFrom-Json
        foreach ($table in $snapshot.tables) {
            if ($table.errors.Count) { throw "DAX 编译错误 $($table.name) $($table.errors[0].name) $($table.errors[0].error)" }
            foreach ($part in $table.partitions) {
                if ($part.error -or $part.state -ne 'Ready') { throw "分区未就绪 $($table.name) $($part.state) $($part.error)" }
            }
        }
    }

    Invoke-DesktopSaveAs $root $target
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
