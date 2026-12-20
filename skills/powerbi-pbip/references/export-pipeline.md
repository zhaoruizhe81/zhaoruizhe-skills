# Power BI Desktop 导出与补丁

## Windows 环境

`gen`、`inspect` 和静态检查只需要 Python 3.10+。原生另存使用 PowerShell 7、已解锁的 Windows 交互桌面和安装在 `%ProgramFiles%\Microsoft Power BI Desktop\bin` 的 Desktop。实测环境为中文 Desktop 2.155.756.0。其他语言、商店安装和不同版本的对话框需要单独验证。

确保 Desktop 已启用 PBIP、PBIR，能够手工打开并另存这份报表。脚本会短暂占用前台键盘焦点。每次只运行一份，期间不要切换窗口。脚本启动独立进程并按 PID 检查焦点。运行结束只关闭本次启动的实例。

## 新工程首次刷新

在 Windows 上从 spec 生成工程，避免将 Mac 的绝对数据路径写入 Windows 分区。换机器后先检查各表 TMDL 的 `File.Contents`。以下命令在技能目录的 PowerShell 中执行。

```powershell
python scripts/pbipgen.py gen examples/sales/spec.json --strict --out build/sales
python scripts/check.py build/sales/SalesDemo
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/sales/SalesDemo.pbip export
if ($LASTEXITCODE -ne 0) { throw 'Desktop 导出失败' }
python scripts/pbipgen.py inspect build/sales/SalesDemo.pbix
python scripts/pbipgen.py verify build/sales/SalesDemo.pbix examples/sales/checks.json --report build/sales/verify.json
if ($LASTEXITCODE -ne 0) { throw '缓存数据验收失败' }
```

`export` 用于尚未加载数据的新工程，在工程旁另存同名 `.pbix`。目标已存在会停止。只刷新你信任的数据源。已有数据缓存的工程不要走首次刷新流程。脚本导出后仍需执行下方的重开验收。

手工操作时也遵循同样顺序。

1. 等待窗口标题显示目标文件名，检查是否有文档错误。
2. 定位「某些表包含不完整数据或没有数据」提示栏，点其内部的「立即刷新」一次。若同时显示「需要手动刷新一个或多个计算对象」，先加载数据。不要按按钮名称取第一个匹配项。
3. 等待加载结束和保存按钮恢复可用。加载过程中不要重复点击。多表工程即使只点一次也偶发「在计算过程中遇到了循环引用。」。仅当加载窗口已报告此错误并出现「关闭」时，`export` 会关闭错误窗口，等待数据不完整提示恢复，再试一次。第二次仍报错、出现其他错误或等待超时都停止导出。保留错误信息，核对 CSV 路径、日期键、活动关系和计算列依赖。
4. 按 F12。若出现「保存此文件」，选择「在文件菜单中查找更多位置以保存文件」和「浏览此设备」。从文件名框按 Tab 到类型，Alt+↓ 展开，选「Power BI 文件 (*.pbix)」。Enter 确认，Shift+Tab 回看文件名与扩展名，Alt+S 保存。对话框关闭后确认文件已落盘。

## 刷新诊断

`gen --strict` 检查规格与字段绑定，不执行 M 或 DAX。自定义 M 中 `Table.RenameColumns` 的每对名称按原列名、新列名排列。映射写反时，静态生成仍可能成功。请以 Desktop 实际刷新结果为准。

脚本在刷新失败或重试前将诊断目录写到标准错误。工程旁的 `<文件名>.pbip.refresh-<唯一编号>/error.json` 包含来源、时间、尝试次数、是否准备重试以及 UI 自动化可读的弹窗文字。`details` 中可见表名和具体原因，例如「财务年报」与「找不到表的“TotalAssets”列。」。加载期间右上角的关闭图标不代表任务结束。

若弹窗仍可见，脚本按弹窗边界截图到 `dialog.png`。窗口被遮挡、已关闭或超时可能缺少截图或文字，截图失败会保留原始错误。日志、截图和验收报告可能含业务数据及路径，分享前请检查。

## 重开验收

`python scripts/pbipgen.py verify report.pbix checks.json --report result.json` 新开一个 Desktop 实例，仅连接它启动的本地 `msmdsrv.exe`，在刷新前用 Desktop 随附的 ADOMD 库查询模型。脚本不保存报表。此流程面向含本地数据的导入模型，在线直连的查询结果不能证明文件已有缓存。仅对可信报表和查询执行。

```json
{
  "checks": [{
    "name": "销售汇总",
    "dax": "EVALUATE ROW(\"行数\", COUNTROWS(Sales), \"销售额\", [销售额合计])",
    "expected": [{"行数": 72, "销售额": 5966.1}],
    "absTol": 0.000001, "relTol": 0
  }]
}
```

- `checks` 至少包含一个查询，每项名称唯一，返回一个结果集。`expected` 为行对象数组，`[]` 表示预期无行，`null` 表示空值。别名 `[行数]` 写作 `行数`，表限定列 `Sales[产品]` 保留全名。多行按顺序逐列比较，DAX 中使用 `ORDER BY` 固定顺序。完整示例见 `examples/sales/checks.json`。
- 整数间精确比较，布尔值和字符串分别匹配。浮点数使用 `math.isclose`，默认绝对和相对容差各为 `1e-9`，可逐项覆盖。`absTol` 非负，`relTol` 在 `[0,1)` 内。预期值从源数据独立核算。
- 标准输出为 JSON。`--report` 可省略，指定时须使用尚不存在的文件路径。全部通过返回 0，差异、查询失败或运行环境缺失返回非零。参数或配置错误直接报错。报告包含实际行，请优先查询摘要和必要的分组。

关闭导出的报表，再打开 PBIX。**刷新前**查询行数与关键度量值，才能验证数据是否已随文件保存。例如在 DAX 查询视图执行以下查询。

```dax
EVALUATE ROW("行数", COUNTROWS(Sales), "销售额", [销售额合计], "销量", [销量合计])
```

| 示例 | 预期行数 | 还需核对 |
|---|---:|---|
| FinanceDemo | Fin 5 行 | 营业收入 192.92，最新期资产负债率 65.33% |
| SalesDemo | Sales 72 行 | 销售额 5,966.1，销量 1,813，产品明细有三行及总计 |
| MultiTableDemo | 销售订单表 36 行 | 销售额 78,460，数量 351，日期表 365 天，无未匹配日期 |

检查标题、卡片文字、表格列及切片器联动。原生导出的三份示例共 18 个配置标题均保留。`inspect` 展示容器条目与视觉绑定。实测 15,165 字节和 15,820 字节的 `DataModel` 都有数据，字节数不能代替模型查询。跨机传输时用 SHA-256 核对文件完整性。

## 已有 PBIX 修改标题、格式或排序

优先在源 spec 或 PBIP 中修改后重新导出。只有 PBIR 格式的 PBIX 时，按需使用以下命令，输入输出路径分开。

```powershell
python scripts/pbipgen.py inspect input.pbix
python scripts/pbipgen.py title input.pbix spec.json titled.pbix
python scripts/pbipgen.py patch titled.pbix final.pbix patch.json
```

`patch.json` 示例只改一张卡片的标题。

```json
{"p1/c3":{"vco":{"title":[{"properties":{"text":"最新年份资产负债率"}}]}}}
```

命令先按页和视觉解析目标。没有变化时复制原始字节。有变化时，Desktop 把临时副本另存为 PBIP，脚本只编辑对应的 `visual.json`，随后由 Desktop 从项目缓存导出并重开，全程不触发数据刷新。校验模型缓存、输出容器和补丁回读后才替换目标文件。Desktop 可能重写内部元数据，请按上节核对实际数据。

如果没有 Desktop、文件格式不支持、保存超时或目标无法回读，保留原件和已有输出。先看具体错误。不要改写原生包里的 JSON 再直接重打 ZIP，实测有文件通过 CRC 检查仍被 Desktop 判为损坏。改表结构、DAX 和度量值见 `modeling-mcp.md`。
