# Windows SPSS 窗口与文档操作

需要真实操作截图、修改可见文档或验证 IBM 可编辑性时使用。只需后台运行语法见 [引擎执行](engine-execution.md)。以下动作省略 `spssq` 前缀和 `--json`，`R` 是 `open` 返回的 `run_dir`，`P`、`H` 是本次目标的进程号和窗口句柄。

## 绑定工作副本

1. 在 Windows 交互桌面用部署解释器运行 `python scripts/selfcheck.py --require gui --json`。检查 64 位 Python、IBM 自带 Python、GUI 依赖、Java Access Bridge 和解锁状态。再用 `doctor`、`instances`、`windows` 确认实际环境。桌面操作串行执行。见 [安装说明](../README.md#在其他-windows-电脑安装)。
2. 隔离操作用 `open 文件.sav --new-instance --out 作业目录 --assignment-id survey-01 --question Q1`，将两个编号换为清单实际值。复用编辑器时先 `focus --pid P --hwnd H`、`probe --pid P --hwnd H`，要求 `matched=true`，核对 `document.path`、数据集、维度和 `modified`。确认已保存才在 `open` 中传这对句柄，去掉 `--new-instance`。前台窗口和 IBM 实际连接对象可能不同。见 [找到目标](../README.md#找到目标)。
3. 保存 `run_dir`、`editor` 和 `output`，每次分析使用独立副本。有断点先 [核实现场](recovery.md)。每次写操作前记录新的 `--action-id`，检查退出码和回读结果。`performed=true, verified=false` 时仍需确认界面变化。

## 取数和编辑

以下数据动作附 `--run-dir R`。`variables` 查落盘字典，未保存的属性用 `variable get`。`cell get`、`cell set` 处理单值，数值系统缺失用 `--value null`，字符串用 `--text`。仅在提交前、无对话框时编辑。见 [单元格和属性](../README.md#读写单元格和变量属性)。

`table read` 和 `table write` 使用 **从 1 起** 的行列及矩形数据。增删行列后重新定位。`table property` 省略 `value` 即读取。结构化参数优先用 UTF-8 `--params-file`，示例见 [区域与变量字典](../README.md#区域与变量字典)。`edit_state=dirty` 后用 `save-data` 另存并比对，确认 `saved` 和新绑定路径后分析。

## 每次分析只选一个提交入口

- **标准频率表**。依次 `dialog open frequencies`、`dialog set --variables 变量名`、`dialog inspect`，均附 `--run-dir R`。`set` 会重置选项。核实 `variables`、`display_tables`、`ok_enabled` 和 `ready`。题目要求过程截图时，先用下方 `evidence capture` 采集主对话框并检查绑定，再执行一次 `dialog submit`。检查 `output list` 和 `results.json`，按需 `output save`、`output export`。额外统计表、图表或警告会影响标准校验。见 [频率对话框](../README.md#标准频率主对话框和子对话框) 和 [截图与交付](../README.md#提交截图与输出)。
- **自定义选项或其他分析**。用 `menus` 读取本机标签，`menu` 按层级打开。通过 `windows --pid P --owner H` 确认子窗。`form inspect` 及后续 `form` 动作传实际目标 `--pid P --hwnd H`。从当前 `controls` 取 `path`、`name`、`role`。`select` 用零基索引，`transfer` 核对源列表、目标列表与按钮。用 `open-child` 打开子窗后复核归属，设置并 `continue` 后重读父窗。执行一次 `form ok` 后查查看器，若选 `form paste` 则查语法窗口。两者都不更新专用频率提交记录，勿追加 `dialog submit`。见 [通用控件参数](../README.md#通用菜单对话框和列表)。

## 按题号保留截图证据

用 `evidence capture --assignment-id survey-01 --question Q1 --pid P --hwnd H --run-dir R --out 新目录 --action-id ID`。作业编号和题号须与该副本一致，`H` 指向当前目标窗口。截指定透视表时选本次查看器，附 `--index` 和 `viewer list` 中可见透视表的索引。命令会定位该项。其他程序的补充截图仅针对已在前台、无遮挡的指定窗口，传精确 `--title`，去掉 `--run-dir` 和 `--index`。

保留同目录的 `screenshot.png` 和 `evidence.json`，用 `evidence verify 证据目录 --assignment-id survey-01 --question Q1` 离线复核。检查 [绑定等级](evidence-capture.md#离线复核)、`view`、`owners` 和 `index`，目检画面。仅 `assignment_sav` 可按清单自动验收。

## 通用输出与语法

这些动作均附 `--run-dir R`。`viewer list` 取本次索引和类型。`pivot get` 的行列**从 0 起**，改样式用 `pivot format`，保留原始数值。图表先 `chart inspect`，需要改 XML 时先 `chart xml` 获取当前 `token`。每次编辑后回读，重新 `output snapshot`，再按需 `output raw-save` 或 `output raw-export`。`validated=false` 时另核数值与版面。检查 PDF 中文、分页、截断，以及标准导出的 `pdf_method`。

`syntax list` 确认唯一指定窗口，读写使用最新 `token`。`replace` 用零基左闭右开区间。`syntax save` 只向新绝对路径保存 UTF-8 副本，原窗口仍可能有未保存的修改。运行语法需单独安排。详见 [查看器和语法参数](../README.md#通用查看器透视表图表和语法)。
