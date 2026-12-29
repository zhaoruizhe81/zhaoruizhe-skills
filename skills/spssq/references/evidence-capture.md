# 按题号采集和复核窗口截图

在已解锁的 Windows 交互会话中操作。每次指定一个窗口和一个新目录。截图只包含目标窗口客户区，标题、PID、HWND 和父窗口链单独写入 `evidence.json`。成功后保留它和同目录的 `screenshot.png`。

## SPSS 窗口

用 `spssq windows --json` 找到目标行，取同一行的 `$sp` 和 `$h`。PowerShell 的 `$PID` 是当前终端的进程号。子对话框用子窗口自己的句柄，可先用 `windows --pid $sp --owner $parent` 核对归属。

```powershell
spssq evidence capture --pid $sp --hwnd $h --question Q1 --out .\Q1-options --json
```

默认仅接受 SPSS 窗口。命令会尝试将目标置于前台。编辑器通过 JAB 或 UIA 回读当前数据视图或变量视图，读不到唯一选中页时停止。传 `--run-dir $r` 可进一步限定为该题已绑定的编辑器、查看器或它们的对话框。

## 查看器中的透视表

从 `viewer list` 取 `kind=pivot` 且 `visible=true` 的零基索引 `$n`。`$viewer` 是同一运行目录的查看器句柄。

```powershell
spssq viewer list --run-dir $r --json
spssq evidence capture --pid $sp --hwnd $viewer --question Q1 --run-dir $r --index $n --out .\Q1-table --json
```

命令会改变查看器的当前选中项。截图前后都核对输出项、标签及 `visible`、`current`、`selected`。画面仍需检查表格是否完整、滚动位置是否正确。定位后即使截图失败，选中项也可能已改变。

## 题目 PDF 等外部窗口

外部应用只接受已在前台、已启用、未最小化且没有所属窗口的可见顶层主窗口。预先核对该应用的 `$readerPid`、`$readerHwnd` 和 `$fullTitle`，保留标题原有的大小写和空格。请从不会抢走前台焦点的会话调用。

```powershell
spssq evidence capture --pid $readerPid --hwnd $readerHwnd --title $fullTitle --question Q1 --out .\Q1-prompt --json
```

外部窗口须显式传入非空 `--title`，并省略 `--run-dir` 和 `--index`。截图前后若发现上层可见窗口的矩形与客户区重叠，将停止保存。透明浮窗也可能触发这项检查。命令不会自动切换外部应用。

## 离线复核

```powershell
spssq evidence verify .\Q1-table --question Q1 --json
```

`--question` 可省略。`verified=true` 表示 PNG 能解码、像素非单色、尺寸和摘要匹配，且记录中的窗口、视图、归属与索引一致。`validated=false` 和 `unverified` 提醒复核人检查遮挡和实际画面。文件中的 SHA-256 用于发现变化，单凭这两个文件无法证明拍摄来源或统计结果正确。需要追溯时可按截图的 `action_id` 查采集机器上的 `history --id`。

失败时可能留下空目录或未写完的文件。保留现场，核对窗口和动作日志后，下一次采集使用新目录和新动作 ID。目录内可能包含私人数据和本机路径，交付前检查内容。
