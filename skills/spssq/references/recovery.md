# 中断恢复与防止重复执行

超时、窗口失联、写入中断或结果不一致时先保留原文件、运行目录、日志和窗口。以下命令省略 `spssq` 前缀，分别读取 `--json` 的标准输出、标准错误和退出码。

## 先确定是否已派发

用 `history --id ID` 查原动作。绑定过题号时可按 `history --question q1` 查，只有窗口信息时按 `--pid P` 查，有目录时可用 `history --run-dir R --limit 20`。`started`、`failed` 都可能已产生副作用，`returned` 仍需核对动作结果。重复 ID 会被拦截。只有 `not_dispatched` 或独立证据证明未执行时，才在消除原因后用新 ID 重试。**状态未知时不要换 ID 重发。**

退出码 2 查参数和路径，3 查执行环境，4 查目标、绑定与操作状态，5 保留输入和输出逐项定位差异。先按运行目录中的 `engine.json` 或 `run.json` 选择下方流程。见 [动作日志与断点处理](../README.md#动作日志与断点处理)。

## 后台作业有 engine.json

用 `engine status --run-dir R` 查原目录。对照 `job_id`、`state`、`supervisor_active`、`files` 和 `engine.log`。后台作业不用 GUI 的 `resume`。详见 [长任务和迟到回执](../README.md#长任务和迟到回执)。

| 现场 | 下一步 |
| --- | --- |
| `starting` | `engine status` 只读检查启动确认。启动窗口为 10 秒。锁空闲且窗口已过、同一任务出现 `startup_timeout.json` 或已有工作文件时，状态会显示为 `submitted_or_unknown`。保留原目录，不按启动失败重发。 |
| `running` 或 `supervisor_active=true` | 等原任务完成。超时后可能仍在监护。需要取消且已明确要求时，仅对仍有监护、尚无回执的异步作业用 `engine cancel --run-dir R`，确认 `cancelled`。避免按 PID 杀进程。已发生的文件写入仍需检查。 |
| `submitted_or_unknown` 且监护已结束 | 查看原目录的 `receipt.json`、`dispatch.json` 和输入原件。出现迟到回执时 `engine recover --run-dir R` 核对身份、摘要和结构。同步超时同样适用。只有 SPV 和 XML 时保留未知状态。 |
| `captured` | `engine check --run-dir R` 后按 [引擎核验](engine-execution.md#核验) 检查统计内容。 |
| `unverified` | 查 `error`、警告、原输入和副本、SPV 与 XML 差异。保留失败证据。 |

## 桌面作业有 run.json

`checkpoint --run-dir R` 离线查断点。回到原桌面用 `status --run-dir R` 和 `windows` 核对绑定。每次只选一个 `resume 动作 --run-dir R`，结束后重查断点。

| 待核实的状态 | 动作 |
| --- | --- |
| 已绑定副本、尚未准备查看器 | `prepare` 核对创建回执。仅在首次准备或确认未派发时创建。 |
| 提交前频率对话框发生变化 | `dialog` 重读窗口和选项，再决定是否需要设置。 |
| `edit_unknown` 或 `save_unknown` | `edit` 核对实际值或已另存的 SAV。 |
| `submission_unknown` 或标准提交后尚无核验结果 | `submission` 只读现有输出。对话框仍在或尚无新输出时保留未知状态。 |
| `delivery` 中有 `writing` | 按对应项用 `save` 复开 SPV 副本，或 `export` 核验 PDF 及已有原生导出。 |
| `archives` 中有 `writing` | 用 `raw-save` 或 `raw-export` 对照同一快照验已有文件。核实前保留原快照。 |

通用 `form`、语法和格式操作通过原动作 ID、`inspect`、`get`、查看器和文件回读。`form ok` 后专用提交状态仍可能为 `pending`，不要再点确定。见 [GUI 操作](gui-operations.md)。

## 创建或保存查看器时中断

0.9 新运行把查看器创建进度写到 `work/viewer.json`。保留原件，用 `resume prepare --run-dir R` 判断下一步，不要手动改阶段。

| 阶段 | 恢复条件 |
| --- | --- |
| `creating` | 创建可能已经发生。结果未知时停止，不再建窗。 |
| `created` | 临时名称、进程、句柄和数据文档都匹配，空查看器仍为指定输出，才可以继续命名。 |
| `naming` | 已尝试命名。只接受同一句柄上已经出现的专用名称。 |
| `named` | 检查唯一的专用名称、进程和句柄。切换编辑器后仍需原查看器。 |

用 `checkpoint --run-dir R --json` 读 `pending_writes`。标准保存、通用保存及两种 PDF 导出共用写入保护。任一写入未确认时，保留窗口、快照和全部文件，按列表中的原操作逐项执行 `resume`。换另一条保存命令、新建快照或修改查看器都会被拦住。`resume save` 和 `resume raw-save` 只重开文件副本核验，不重复另存。`resume export` 在原生 PDF 已经生成时还可继续本地排版。

保留 `work/write_<编号>.json`。IBM 写入进程在文件稳定且结构完整后生成这份独立回执，绑定写入编号、操作、原窗口、工作副本、输出内容、目标与字节摘要。前台响应丢失时按原编号恢复。只有一份能打开的文件、没有对应回执，仍需保留断点。旧版 SPV 可以重开副本对照查看器，缺少写入回执的旧 PDF 须人工复核。

SPV 检查归档目录、注释边界、输出结构和成员 CRC。PDF 检查文件头、交叉引用位置和结束标记。重排时保留原生 `work/native.pdf`，发布前记录候选文件摘要。出现未知文件或摘要变化时保留现场，勿覆盖。`checkpoint` 的 `delivery` 是历史状态，`published_files` 会重新检查已交付文件和重排时保留的原件。检查每项 `intact`，未完成的操作另看 `pending_writes`。

## 弹窗与窗口变化

- `popup inspect --pid P --hwnd H` 核对 `owners`、`category`、`complete`、`messages` 与按钮。归属明确、内容完整且可取消时，`popup dismiss` 携原窗口标识、最新 `--token` 和唯一 `--button`。内容变化重新读。未知提示、覆盖、丢弃、许可或发送报告需先核实用户意图。见 [弹窗示例](../README.md#标准频率主对话框和子对话框)。
- 查看器切换后，确认仍为原工作副本及专用查看器，才用 `output designate --run-dir R`。句柄变化时仅对已保存、无弹窗的同一副本，先 `probe` 再 `rebind --pid P --hwnd H --run-dir R`。核实路径、维度、修改标记和查看器基线。`needs_prepare=true` 时再 `resume prepare`。丢失的未保存修改或输出应明确列为未恢复。
