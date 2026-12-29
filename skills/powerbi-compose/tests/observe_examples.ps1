#Requires -Version 7.0
# 只采集本仓库三个示例在中文 Desktop 中的实际控件文字，不读取 checks.json。
param([Parameter(Mandatory)][string]$Source)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$file = Get-Item -LiteralPath $Source
$out = Join-Path $file.DirectoryName 'observations.json'
if ($file.Name -notin 'FinanceDemo.pbix','SalesDemo.pbix','MultiTableDemo.pbix') { throw '仅接受三个示例 PBIX' }
if (Test-Path -LiteralPath $out) { throw "操作记录已存在 $out" }
$hash = (Get-FileHash -LiteralPath $file.FullName).Hash
$exe = Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop\bin\PBIDesktop.exe'

function Find-Items($parent, $type) {
    $condition = [Windows.Automation.PropertyCondition]::new(
        [Windows.Automation.AutomationElement]::ControlTypeProperty, [Windows.Automation.ControlType]::$type)
    $parent.FindAll([Windows.Automation.TreeScope]::Descendants, $condition)
}

function Single-Item($items, $label) {
    if (@($items).Count -ne 1 -or !$items) { throw "未找到唯一控件 $label" }
    @($items)[0]
}

function Get-Card($label) {
    $images = @(Find-Items $root Image | Where-Object { $_.Current.Name.StartsWith("$label ") })
    (Single-Item $images $label).Current.Name
}

function Read-Debt($step) {
    $revenue = Get-Card '营业收入合计'
    $debt = Get-Card '资产负债率'
    if ($debt -notmatch '^资产负债率 ([\d.]+%)\.?$') { throw "卡片文字无法识别 $debt" }
    @{step=$step; actual=@{'p1/c3'=$Matches[1]}; note="$revenue $debt"}
}

function Select-Year {
    # 该示例的条形控件以收入命名，按 2023 年原始收入定位，并记录切换后的营收卡片。
    $bars = @(Find-Items $root ListItem | Where-Object { $_.Current.Name -eq '44.31' -and $_.Current.ClassName -like 'bar *' })
    (Single-Item $bars '2023 年营业收入').GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    Start-Sleep -Seconds 2
}

function Read-Sales {
    $tables = @(Find-Items $root Group | Where-Object { $_.Current.Name.Trim() -eq '销售明细' })
    $table = Single-Item $tables '销售明细'
    $rows = @(Find-Items $table DataItem | Where-Object { $_.Current.ClassName.Trim() -eq 'row' } | ForEach-Object { $_.Current.Name })
    if ($rows.Count -ne 5 -or $rows[0] -notmatch '产品.*销售额.*数量') { throw "明细行列不符 $rows" }
    foreach ($key in '旗舰A','标准B','入门C','总计') {
        $line = Single-Item @($rows | Where-Object { $_ -match "^(选择行 )?$key " }) $key
        if ($line -notmatch ' ([\d,]+)$') { throw "未读到数量 $line" }
        $step = if ($key -eq '总计') { '合计' } else { $key }
        @{step=$step; actual=@{'p1/v5'=[int]($Matches[1] -replace ',','')}; note=$line}
    }
}

function Get-Category($name) {
    $boxes = @(Find-Items $root CheckBox | Where-Object { $_.Current.Name -eq $name })
    (Single-Item $boxes $name).GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern)
}

function Read-Cards($step) {
    Start-Sleep -Seconds 2
    $a = (Get-Category '旗舰').Current.ToggleState
    $b = (Get-Category '标准').Current.ToggleState
    if (($a -eq 'On') -ne ($step -eq '旗舰') -or ($b -eq 'On') -ne ($step -eq '标准')) { throw "切片器状态不符 $step" }
    $total = Get-Card '总销售额'
    $qty = Get-Card '总数量'
    if ($total -notmatch '^总销售额 ([\d.]+) 千\.$') { throw "未识别金额或单位 $total" }
    $amount = [decimal]$Matches[1] * 1000
    if ($qty -notmatch '^总数量 (\d+)\.$') { throw "未识别数量 $qty" }
    @{step=$step; actual=@{'p1/c_total'=$amount;'p1/c_qty'=[int]$Matches[1]}; note="旗舰=$a 标准=$b $total $qty"}
}

$app = Start-Process $exe -ArgumentList ('"' + $file.FullName + '"') -PassThru
try {
    $until = [DateTime]::UtcNow.AddSeconds(90)
    do {
        Start-Sleep -Milliseconds 500
        $app.Refresh()
        if ($app.HasExited -or [DateTime]::UtcNow -gt $until) { throw '等待示例页面超时' }
        if (!$app.MainWindowHandle -or !$app.MainWindowTitle.StartsWith($file.BaseName)) { continue }
        $root = [Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
        $cards = @(Find-Items $root Image | Where-Object { $_.Current.Name -match '^(资产负债率|销售额合计|总销售额) \d' })
    } until ($cards.Count -gt 0)
    Start-Sleep -Seconds 2
    $steps = @(switch ($file.BaseName) {
        FinanceDemo {
            Read-Debt '初始'
            Select-Year
            Read-Debt '2023'
            Select-Year
            Read-Debt '清除'
        }
        SalesDemo { Read-Sales }
        MultiTableDemo {
            Read-Cards '初始'
            foreach ($name in '旗舰','标准') {
                (Get-Category $name).Toggle()
                Read-Cards $name
                (Get-Category $name).Toggle()
                Start-Sleep -Seconds 1
            }
            Read-Cards '清除'
        }
    })
} finally {
    if (!$app.HasExited) {
        [void]$app.CloseMainWindow()
        if (!$app.WaitForExit(8000)) { $app.Kill(); $app.WaitForExit() }
    }
}
if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne $hash) { throw '观察期间 PBIX 已改变' }
$json = @{source=$file.Name; pbixSha256=$hash; steps=$steps} | ConvertTo-Json -Depth 6
$json | Out-File -LiteralPath $out -NoClobber -Encoding utf8
$json
