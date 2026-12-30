# 按题号采集和复核窗口截图

在已解锁的 Windows 交互会话中操作。每次指定一个窗口和一个新目录。截图只包含目标窗口客户区，标题、PID、HWND 和父窗口链单独写入 `evidence.json`。成功后保留它和同目录的 `screenshot.png`。普通 `capture` 只保存临时画面，作业验收用 `evidence capture`。

## SPSS 窗口

按清单 `capture.*` 验收时，先在 `open` 中指定实际 `--assignment-id survey-01 --question Q1`，将其返回的 `run_dir` 赋给 `$r`。如有编辑，先用 `save-data` 另存并核对。清单应引用截图时的已保存 SAV，包括编辑后新生成的副本。采集前后都会核对数据和窗口。

用 `spssq windows --json` 找到目标行，取同一行的 `$sp` 和 `$h`。PowerShell 的 `$PID` 是当前终端的进程号。子对话框用子窗口自己的句柄，可先用 `windows --pid $sp --owner $parent` 核对归属。

```powershell
spssq evidence capture --pid $sp --hwnd $h --assignment-id survey-01 --question Q1 --run-dir $r --out .\Q1-options --json
```

默认仅接受 SPSS 窗口。命令会尝试将目标置于前台。编辑器通过 JAB 或 UIA 回读当前数据视图或变量视图，读不到唯一选中页时停止。编辑器及已登记主对话框还会通过 IBM 核对活动文档、保存状态和维度。嵌套或未登记的对话框只能登记运行目录归属。

## 查看器中的透视表

从 `viewer list` 取 `kind=pivot` 且 `visible=true` 的零基索引 `$n`。`$viewer` 是同一运行目录的查看器句柄。

```powershell
spssq viewer list --run-dir $r --json
spssq evidence capture --pid $sp --hwnd $viewer --assignment-id survey-01 --question Q1 --run-dir $r --index $n --out .\Q1-table --json
```

命令会改变查看器的当前选中项。截图前后都核对输出项、标签及 `visible`、`current`、`selected`。记录中 `output_sha256` 对应有序输出项摘要列表，`item_sha256` 对应 `item.content` 中的目标表及行列标签。它们描述当时的查看器内容，与导出的 SPV 文件摘要用途不同。定位后即使截图失败，选中项也可能已改变。

0.9 采集时会核对运行编号、专用查看器名称与窗口身份。输出摘要按类型包含标题及页标题正文、层级、分页、可见性、表注、备注单元格和可读的图表 XML 摘要。`unread_items` 列出未充分读取的索引，例如静态图片。对照 SPV 目检这些内容和图面。旧记录缺少这个字段时，按原版能证明的范围解释。离线复核只检查证据的一致性，不能还原当时的桌面。

## 题目 PDF 等外部窗口

外部应用只接受已在前台、已启用、未最小化且没有所属窗口的可见顶层主窗口。预先核对该应用的 `$readerPid`、`$readerHwnd` 和 `$fullTitle`，保留标题原有的大小写和空格。请从不会抢走前台焦点的会话调用。

```powershell
spssq evidence capture --pid $readerPid --hwnd $readerHwnd --title $fullTitle --question Q1 --out .\Q1-prompt --json
```

外部窗口须显式传入非空 `--title`，并省略 `--run-dir` 和 `--index`。截图前后若发现上层可见窗口的矩形与客户区重叠，将停止保存。透明浮窗也可能触发这项检查。命令不会自动切换外部应用。

## 离线复核

```powershell
spssq evidence verify .\Q1-table --assignment-id survey-01 --question Q1 --json
```

单独复核可省略作业编号与题号。`verified=true` 表示 PNG 能解码、像素非单色、尺寸和摘要匹配，且记录中的窗口、视图、归属与索引一致。再看 `binding.level`。

| 等级 | 可核对的范围 |
| --- | --- |
| `assignment_sav` | 运行目录、作业、题号和保存版 SAV。仅这一等级可以进入清单自动截图验收。查看器还须有输出摘要，指定表另须有表内容摘要。 |
| `run`、`window`、`external` | 仅运行目录、单个窗口或外部窗口。可作补充材料，按题意用 `review.*` 记录人工判断。 |
| `legacy` | 旧记录可做文件完整性检查。若题目要求自动验收，重新采集。 |

`validated=false` 和 `unverified` 提醒复核人检查遮挡、滚动位置、表格是否完整及是否确属本次分析。摘要可发现文件变化，单凭截图与记录无法独立证明拍摄来源或统计结果正确。按 `action_id` 查采集机器上的 `history --id`。

失败时可能留下空目录或未写完的文件。保留现场，核对窗口和动作日志后，下一次采集使用新目录和新动作 ID。目录内可能包含私人数据和本机路径，交付前检查内容。
