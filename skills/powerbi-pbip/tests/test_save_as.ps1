#Requires -Version 7.0
# 在 Windows 交互会话中测试真正的系统文件对话框，不启动 Power BI。
param([string]$DialogFolder)
$ErrorActionPreference = 'Stop'
if ($DialogFolder) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = [Windows.Forms.SaveFileDialog]::new()
    try {
        $dialog.Title = '另存为'
        $dialog.InitialDirectory = $DialogFolder
        $dialog.FileName = '销售 1.0.pbip'
        # 故意将 PBIX 放在中间，标题和排序均与 Desktop 不同。
        $dialog.Filter = '工程 (*.pbip)|*.pbip|报表 (*.pbix)|*.pbix|模板 (*.pbit)|*.pbit'
        if ($dialog.ShowDialog() -ne 'OK') { throw '对话框被取消' }
        [IO.File]::WriteAllText((Join-Path $DialogFolder 'result.txt'), $dialog.FileName)
    } finally { $dialog.Dispose() }
    return
}

Add-Type -Path (Join-Path $PSScriptRoot '../scripts/pbip/SaveDialog.cs')
function Assert-Blocked([scriptblock]$Operation, $Expected) {
    try { & $Operation } catch {
        if ($_.Exception.Message -notlike "*$Expected*") { throw }
        return
    }
    throw "未阻止操作 $Expected"
}

$base = Join-Path ([IO.Path]::GetTempPath()) ('pbip-test-' + [guid]::NewGuid().ToString('N'))
$folder = (New-Item -ItemType Directory -Path "$base\A\同名目录").FullName
$other = (New-Item -ItemType Directory -Path "$base\B\同名目录").FullName
$target = Join-Path $folder '销售 1.0.pbix'
try {
    $p = Start-Process "$PSHOME\pwsh.exe" -ArgumentList "-NoProfile -STA -File `"$PSCommandPath`" -DialogFolder `"$folder`"" -PassThru
    $until = [datetime]::UtcNow.AddSeconds(20)
    do {
        if ($p.HasExited -or [datetime]::UtcNow -gt $until) { throw '系统另存为对话框未就绪' }
        Start-Sleep -Milliseconds 150
        $dialog = [Pbi.SaveDialog]::Find($p.Id)
    } until ($dialog)
    if ([Pbi.SaveDialog]::Find($PID)) { throw '匹配到其他进程的对话框' }
    Assert-Blocked { $dialog.SelectType('.missing') } '未找到唯一保存类型'
    $dialog.SelectType('.pbix')
    while (!$dialog.HasExtension('.pbix')) {
        if ([datetime]::UtcNow -gt $until) { throw '选择类型后文件后缀未变化' }
        Start-Sleep -Milliseconds 100
    }
    Assert-Blocked { $dialog.Submit((Join-Path $other '销售 1.0.pbix')) } '另存目标不符'
    Assert-Blocked { $dialog.Submit((Join-Path $folder '其他.pbix')) } '另存目标不符'
    Assert-Blocked { $dialog.Submit((Join-Path $folder '销售 1.0.pbip')) } '类型回读不符'
    [IO.File]::WriteAllText($target, 'original')
    Assert-Blocked { $dialog.Submit($target) } '目标已存在'
    if ([IO.File]::ReadAllText($target) -ne 'original') { throw '原件被覆盖' }
    [IO.File]::Delete($target)
    $dialog.Submit($target)
    if (!$p.WaitForExit(10000) -or $p.ExitCode -or !$dialog.Closed) { throw '对话框未正常提交' }
    if ([IO.File]::ReadAllText((Join-Path $folder 'result.txt')) -ne $target) { throw '返回路径错误' }
    'Save As OK'
} finally {
    if ($p -and !$p.HasExited) { $p.Kill(); $p.WaitForExit() }
    Remove-Item -LiteralPath $base -Recurse -Force
}
