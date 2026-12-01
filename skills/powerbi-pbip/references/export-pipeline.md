# pbip → pbix 导出流水线

PBIR 是文本，pbix 是编译产物，两者之间**没有纯代码通道**（见 `opensource.md`）。
唯一出口是 Power BI Desktop 的「另存为」对话框。本文把这条人肉路径固化成可重复的自动化序列。

---

## 为什么必须过 Desktop

| 环节 | 能否纯代码做 |
|---|---|
| 写模型（TMDL） | ✅ pbipgen |
| 写画布（PBIR） | ✅ pbipgen |
| 把 M/CSV 的数据真正算进模型 | ❌ 需要 AS 引擎执行刷新 |
| 打包成 pbix（ABF + Report） | ❌ 打包 API 不公开，pbi-tools compile 已死 |

刷新是分水岭：**不刷新**，pbix 里的 `DataModel` 是空表，图表全空、数据类校验全灭；
**刷新**，数据被物化进 ABF，之后才能在别的机器上离线打开。

判断依据（`pbipgen.py inspect x.pbix` 会打印）：

| DataModel 大小 | 含义 |
|---|---|
| < 20 KB | 空表 / 几乎没数据 |
| 与数据量同量级（万行 ≈ 100 KB+） | 数据已物化 |

---

## 完整时序

```
[1] pbipgen.py gen spec.json --out jobs/<job>        # 生成 PBIP
[2] 打开 <job>.pbip                                   # Desktop
[3] 点「立即刷新」，等数据加载完                        # 45~240 s
[4] Esc → 文件 → 另存为 → 浏览此设备                    # 进 Backstage
[5] 对话框：tab → alt+down → ↑×N → enter → alt+s      # 关键一步
[6] 校验 out/<job>.pbix 的 DataModel 大小
[7] pbipgen.py title out.pbix spec.json final.pbix    # 补回被丢弃的 title
[8] pbipgen.py inspect final.pbix                     # 抽查结构
```

---

## 步骤 [3]：触发刷新

Desktop 打开 pbip 后不会自动加载数据，左上角有黄条提示。用 UIA 找「立即刷新」：

```powershell
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
$cond = New-Object System.Windows.Automation.PropertyCondition(
  [System.Windows.Automation.AutomationElement]::NameProperty, '立即刷新')
$el = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
if ($el) { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
```

刷新完成的判定：**不要死等 loading 计数归零**。大数据集时计数可能一直停在 5，
只要状态栏没有「某些数据不完整」类错误，到时限（建议 240 s 上限）就可以进下一步。
强行中断不会回滚已加载的数据。

---

## 步骤 [4]：进入另存为

菜单路径：`文件 → 另存为 → 浏览此设备`。
自动化时用 UIA：
- 「另存为」条目用 `SelectionItemPattern.Select()`
- 「浏览此设备」用 `InvokePattern.Invoke()`

Backstage 状态会被 `%LOCALAPPDATA%\Microsoft\Power BI Desktop\User.zip` 记住。
如果反复操作把 Backstage 点乱（点不进去），删掉 `User.zip` 可重置（先备份）。

---

## 步骤 [5]：对话框纯键盘序列（最关键）

对话框打开时**焦点在文件名框**，此时 `alt+down` 展开的是文件名历史，不是类型列表。

```
tab            → 焦点移到「保存类型」下拉
alt+down       → 展开类型列表（个别环境要按两次）
↑ / ↓          → 移到「Power BI 文件 (*.pbix)」
enter          → 确认；文件名自动从 .pbip 改成 .pbix
alt+s          → 保存（鼠标点按钮在部分环境无效）
```

类型列表顺序固定（4 项）：

```
0  Power BI 项目文件 (*.pbip)   ← 打开 pbip 时的默认项
1  Power BI 文件 (*.pbix)        ← 目标
2  Power BI 模板文件 (*.pbit)
3  Power BI 项目文件 (*.pbip)
```

蓝高亮初始位置等于「当前类型」，所以从 pbip 打开时通常是第 0 或第 3 项，
**每次都要先截图确认高亮行，再决定按几次 ↑**。

坐标参考（1920×1080，仅用于截图定位，不要用它替代键盘）：

| 元素 | 大致位置 |
|---|---|
| 对话框标题 | y ≈ 440~490 |
| 文件名框 | y ≈ 850~900 |
| 保存类型行 | y ≈ 890~930 |
| 保存按钮 | (1550, 990) 附近 |

**常见陷阱**

- 点下拉箭头会「展开并立即选中鼠标落点那一项」，常误选 pbit → 用键盘。
- 弹出「xxx.pbip 已存在，要替换它吗」= 类型没切成，取消后重来。
- 保存后对话框关闭但没文件 → 看有没有「你的报表存在无法解决的问题」浮窗：
  `esc` 取消对话框后浮窗才可交互，读出完整错误再修 spec。

---

## 步骤 [6]：落盘校验

```powershell
$p = "jobs\$job\out\$job.pbix"
if (Test-Path $p) {
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $z = [IO.Compression.ZipFile]::OpenRead($p)
  $dm = ($z.Entries | Where-Object { $_.FullName -eq 'DataModel' }).Length
  $z.Dispose()
  "{0} bytes, DataModel={1}" -f (Get-Item $p).Length, $dm
}
```

---

## 步骤 [7]：补回标题

Desktop 导出会丢弃生成器写进 PBIR 的 `visualContainerObjects.title`。
所以导出后必须补一次：

```bash
python3 scripts/pbipgen.py title out.pbix spec.json final.pbix
# patched: v1,v3,t2
# out: final.pbix
```

补丁是纯 zip 文本替换，不依赖 Desktop，单次约 1~2 秒。

---

## 自动化骨架（反例：不要用 `pwsh -File` 常驻）

实测最容易踩的坑不是代码，是**进程模型**：

- `Start-Process pwsh -File x.ps1` 在部分 Windows 环境会**静默挂死**（进程在、零日志）。
- 用 MCP/远程 shell 同进程 `& x.ps1` 会占住通道，超时被打断就等于杀链路。
- 可靠做法：**Windows 计划任务**。

```powershell
schtasks /create /f /tn PbiExport `
  /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\work\export.ps1" `
  /sc once /st 23:59 /it /rl LIMITED
schtasks /end /tn PbiExport      # 清掉可能残留的实例
Start-Sleep 2
schtasks /run /tn PbiExport      # 秒级返回，不占通道
```

**换输入包前必须先 `/end` 再 `/run`**，否则新实例不会起，继续跑旧包（实测浪费过多轮）。

脚本内部结构建议：

```
gen（下载/解压 job 包 → pbipgen） 
→ 打开 Desktop（带一次冷启动重试）
→ 刷新（240 s 上限）
→ Esc → Backstage → 另存为 → 浏览此设备
→ 挂起等待外部 flag（或直接执行键盘序列）
→ 收割 pbix → 回传
```

把「生成」和「等对话框」分开，是为了让视觉操作能在人/Agent 手里接手，
而不是把键盘序列硬编码进脚本（对话框位置、高亮行每次都可能变）。

---

## 回传与产物转移

Windows → 另一台机器，若用自建 HTTP 收集端，注意：

- `WebClient.UploadFile` 发的是 multipart，简易服务端常解析不了；
  用 `UploadData(url, bytes)` 直接 POST 原始字节。
- 回传后校验文件大小与 `DataModel` 大小，避免拿到半截文件。

```powershell
$b = [IO.File]::ReadAllBytes($p)
(New-Object Net.WebClient).UploadData('http://<collector>:<port>/' + $job + '.pbix', 'POST', $b)
```

---

## 故障速查

| 现象 | 原因 | 处置 |
|---|---|---|
| 卡在启动画面 nodes=5 | Desktop 冷启动偶发失败（约 40%） | 杀进程，等 15 s，重开（脚本应自带一次重试） |
| 刷新计数一直不归零 | 正常现象 | 到 240 s 上限继续 |
| 另存为点不进去 | Backstage 状态被点乱 | 删 `User.zip` 后重开 |
| 对话框不弹 | 「浏览此设备」没点到 | 用 UIA Invoke，不要靠坐标 |
| 保存后无文件 | 页面名非 ASCII / 关系歧义 / 文件名为空 | Esc 取消后读浮窗错误 |
| 导出 pbix 里数据为空 | 计算列太慢，刷新没算完 | 预计算进 CSV，改用普通列 |
| 补丁后标题仍不显示 | 补的是 `objects.title` | 必须补 `visualContainerObjects.title` |
