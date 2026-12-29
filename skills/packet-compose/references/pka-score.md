# PKA 原生评分与独立复验

对同一个 `.pka` 分别保留[离线预检](pka-audit.md)、PT 原生检查、额外通信和重开结果。`pka score` 只复判已有的 PT 采集记录。它不会打开活动、变更配置或产生新的原生分数。

## 在 Windows 采集一次

已实测 Windows PowerShell 5.1 和英文 Packet Tracer 8.2.0.0162，逻辑工作区默认缩放。使用解锁的交互桌面，保留 `scripts/win/` 的相对路径。不要在已有用户工程上运行。将待交付文件逐字节复制到新路径，核对哈希后在新进程里打开副本。保持说明窗 `PT Activity` 打开，关闭其他对话框、设备窗口和结果页。

下例从仓库根目录运行。`C:\PTLab\first.pka` 是已打开的副本，`C:\PTLab\final.pka` 是未打开的交付文件。两者须在打开前一致，采集期间不要覆盖副本。坐标为本题 PC1 相对逻辑画布的位置，其他活动须重新确认。

```powershell
. .\scripts\win\pt_windows.ps1
$file = (Get-Item -LiteralPath C:\PTLab\first.pka).FullName
$sha = (Get-FileHash -LiteralPath C:\PTLab\final.pka -Algorithm SHA256).Hash
$win = Get-PtMain @(Get-PtWindows)
if (!$win -or !(Test-PtTitle $win.Title $file)) { throw 'WRONG-ACTIVITY' }
$hwnd = $win.Handle.ToInt64()
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\win\pt_activity.ps1 `
    -Path $file -Sha256 $sha -ExpectedProcessId $win.ProcessId `
    -ExpectedHandle $hwnd -OutDir C:\PTLab\first `
    -PcName PC1 -X 161 -Y 67 -PingTarget 172.17.99.11
if ($LASTEXITCODE -ne 0) { throw 'CAPTURE-FAILED' }
```

采集脚本先点击 `Check Results`，记录 `Assessment Items` 和 `Connectivity Tests`，关闭结果页后读取活动进度。然后才执行附加 ping，最多两次，保留每次回显和截图。只采原生结果时一起省略 `-PcName`、`-X`、`-Y` 和 `-PingTarget`。若题面最后一项明确要求 ping 成功，缺少它就没有完整的通信证据。

脚本创建新目录及同名 ZIP，目录中有 `record.json`、`assessment.png`、`connectivity.png`、`completion.png` 和可选的 `ping-*.png`。`CAPTURED` 只表示采集完成。脚本不执行保存。路径、窗口、进程或输入哈希不符时停止。失败现场留作排查，下一次换新目录。采集截图可能包含用户名和实验内容，分享前逐项检查。

## 关闭和重开

1. 正常关闭测试进程。需要检查 PT 另存行为时，先将保存后的文件复制出来，独立记录其哈希和版本。PT 可能升级旧格式并重建引用。
2. 用交付文件的另一份原样副本启动全新的 PT 进程。进入活动后先采集原生结果，避免 ping 触发地址学习而掩盖持久化缺失。把上例的 `first.pka` 和 `first` 分别换成 `reopen.pka` 和 `reopen`，重新读取 PID 和窗口句柄。
3. 保留原始 ZIP，传回采集目录或将两包分别解压。复判机需要在 PATH 中可用的 Tesseract 及 `eng` 数据，实测版本 5.5.4。用 `tesseract --list-langs` 核对。PT 的部分 UI 自动化标签可能仍显示上次结果，数字和完成反馈以本轮截图的相应区域为准。

```bash
pkt-compose pka score final.pka first --reopen reopen -o 两轮复验.json
pkt-compose pka score native-save.pka native-reopen -o 另存件复验.json
```

每个目录都必须与其输入 `.pka` 的 SHA-256 对应。原生另存件字节变化时单独运行第二条命令。复判核对 PNG 解码、哈希、轮次标记、进程启动时间、采集顺序、版本和检查项。`rounds[].opened` 保留实际打开路径。两次采集须使用不同 PID，第二个进程应在首轮采集结束后启动。如果系统恰好复用 PID，请重新采集。记录用于发现误用、遗漏及不一致，不能证明采集机或记录本身可信。单次通过仍为 `reopen_verified=false`。

## 解读结论

| 报告项 | 含义 |
|---|---|
| `native.correct`、`native.total`、`native.incorrect` | 原生检查树与截图计数相互核对。错误项包含设备、接口等层级及可见反馈 |
| `native.completion`、`native.feedback` | PT 的完成百分比和结果页反馈。英文完成反馈须与全对的项目和可用分值一致 |
| `native.score` | 原生获得分值、总分值和是否取得全部可用分值。总分为零时 `full_points=null` |
| `native.connectivity_status` | 原生连通性表没有可见测试行时为 `NO_VISIBLE_TESTS`，不据此推断通信成功 |
| `ping` | 独立的 PC IPv4 测试。按题面核对最后一个明确的非条件 ping 要求、设备、目标地址与逐包回显，最终一轮须 4 发 4 收 |

`PASS` 退出 0，明确失败或证据不一致退出 1，调用或输入错误退出 2，证据待确认退出 3。PT 语言、反馈文字、树结构或窗口布局与已验证样本不同，需对照原始截图复核。`delivery_ready` 保持 `false`，原生记录本身不能证明原题保护、所有实验操作或独立的配置持久化。

## 《基本交换机配置》实测

初次编辑后有 21/22 项正确，完成度 95%。唯一错误在 S1 的 Fa0/18 下的 Sticky MACs。PC1 产生流量后，PT 学到地址并显示 22/22。按[保存已学地址](pka-edit.md#保存-pt-实际学到的-sticky-地址)写入运行和启动配置，保留原题 4.1 格式。

完成版首次打开和独立重开都在附加 ping 前显示 22/22、完成度 100%。PT 8.2.0.0162 另存的活动也独立重开通过。三个记录的原生分值均为 `0/0`，本题未给检查项分配分值。PC1 到 S1 的实测均为首次 3/4、再次 4/4。未据此断言所有教学中间步骤都已实操。
