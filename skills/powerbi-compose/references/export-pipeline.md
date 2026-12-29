# Power BI Desktop 导出与补丁

<a id="environment"></a>
## Windows 环境

`gen`、`inspect` 和静态检查只需要 Python 3.10+。原生另存使用 PowerShell 7、已解锁的 Windows 交互桌面和安装在 `%ProgramFiles%\Microsoft Power BI Desktop\bin` 的 Desktop。实测环境为中文 Desktop 2.155.756.0。其他语言、商店安装和不同版本的对话框需要单独验证。

确保 Desktop 已启用 PBIP、PBIR，能够手工打开并另存这份报表。将 `scripts/pbip/SaveDialog.cs` 与 `desktop.ps1` 一起分发，PowerShell 通过 `Add-Type` 加载 Win32 接口。脚本按 PID 定位窗口，只关闭本次启动的实例。

可以切到其他应用，另存为流程不发送全局键鼠输入，也不要求目标窗口位于前台。实测前台事件显示，Desktop 启动、WebView2 选择菜单和系统对话框开关都可能改变前台窗口。若另一项工作依赖固定的前台焦点，请在不同会话运行。锁屏、服务会话和最小化状态未验证。

<a id="run"></a>
## 统一运行与故障定位

在技能根目录运行。`run` 要求为每一轮指定独立的新目录或空目录，忽略规格里的 `out`。输入 JSON 规格时，默认离线严格校验、生成并按原规格回读 PBIP，遇到警告也会停止。计算列、自定义 M 等静态未知项列在 `stages.validate.pending`。已有文件见[已有工程与缓存](#native-run)。

```sh
python3 -B scripts/pbipgen.py run examples/sales/spec.json --out build/offline-01
```

Windows 上按所需结果选择参数。`--export` 追加首次刷新、另存 PBIX 和 `inspect --spec` 绑定核对，保留 `inspect.txt`。`--checks` 已包含导出，还会重开 PBIX，在刷新前查询本地模型，写入 `capture.json`。验收通过后才用原始行离线复判并写 `recheck.json`。`checks.json` 若声明了 `spec`，应相对于检查配置指向本次规格。仅刷新可信数据源。

```powershell
# 自检与严格校验。检查 PowerShell、交互桌面、Desktop 和验收所需查询组件，不启动 Desktop
python -B scripts/pbipgen.py run examples/sales/spec.json --out build/probe-01 --checks examples/sales/checks.json --observe-example --preflight-only
if ($LASTEXITCODE -ne 0) { throw '请查看自检报告' }
# 核对自检时的路径与指纹，在新目录完整执行
python -B scripts/pbipgen.py run examples/sales/spec.json --out build/sales-01 --checks examples/sales/checks.json --observe-example --retry-from build/probe-01/run.json
```

`--observe-example` 只配合 `--checks` 用于仓库的三个中文示例，需保留 `tests/observe_examples.ps1`。它在重开验收前采集 `observations.json`。需要逐页截图时改用 [`--page-plan`](#pages)。其他交互可在 `--export` 后按[需求表](#requirements)记录实际操作，再单独 `verify --observations` 和 `recheck`。直接运行 `--checks` 而缺少必验交互记录会在 `verify` 报需人工确认，退出码为 1。

**读报告时先确认执行范围。** `passed` 仅表示本轮请求的步骤通过。`preflightOnly` 为真时，只完成环境和输入检查。`mode` 为 `offline` 时没有实机结果，为 `export` 时未查缓存。`verify` 模式下有需求表时，另看 `summary`、`pending` 和 `allPassed`。

- 标准输出和本轮 `run.json` 给出阶段、起止时间、输入、目标路径及原因。阶段启动前写入执行中状态。失败时看 `failedStep` 和 `error`，刷新诊断路径见 `stages.export.diagnostics`。未执行的后续步骤不产生通过结论。目标路径只是预定位置，以阶段结果和实际文件为准。
- 输出目录已占用时只向标准输出报告失败，目录内的旧 `run.json` 保持原样。已结束的运行可用 `--retry-from` 比对规格、显式 CSV、检查配置的路径和指纹，需保持导出、验收和示例观察选项一致。重试会从头执行。修改输入后省略该参数，另选新目录。
- 刷新沿用下文的单次重试规则。脚本正常结束或抛出错误时只关闭本轮启动的 Desktop。外部强制终止或超时后，先核对本轮目录、实例及日志，保留失败文件，不要批量结束其他报表进程。

<a id="native-run"></a>
### 已有工程与缓存

以下命令使用本地文件示意。把路径和计划替换为待测工程的实际路径与内部对象名。在 Windows 普通权限下执行，输出目录放在源工程之外。

```powershell
python -B scripts/pbipgen.py run input/Report.pbip --source-file data/source.xlsx --out build/refreshed --export
python -B scripts/pbipgen.py run input/Report.pbix --out build/cached --checks input/checks.json --page-plan input/pages.json
```

- **PBIP** 只支持单报表，入口指向同目录的 `*.Report`，`definition.pbir` 通过 `../*.SemanticModel` 引用同级模型，三者可不同名。拒绝重定向。工作副本排除 `.pbi`、`.abf` 和 `.pbix`。`--source-file` 只替换副本 `definition/expressions.tmdl` 中唯一的 `expression FilePath = "…"` 文本参数，其他 M 路径需单独核对。用 `--export` 或验收参数触发刷新和原生另存。
- **PBIX** 复制到本轮目录，指定 `--checks` 查已有缓存、`--page-plan` 采页面或同时使用两者。跳过刷新与导出，禁止 `--source-file`。需要换源时先用 Desktop 将工作副本另存为 PBIP。`--preflight-only` 只做预检，不能证明数据已加载或图表可用。
- **失败定位** 先查 `run.json` 的 `failedStep`、`category`，再看 `stages.readback.sourceIssues`、`stages.export.categories`、`modelErrors` 和诊断文件。脚本核对文件路径与本轮 PID，仅读取相应子引擎。刷新后查看 `<文件名>.pbip.model.json` 的表、分区、列和度量值错误及关系。即便界面显示完成，分区异常、编译错误或声明关系丢失也会阻止通过。重开查询后在 `capture.json` 的 `capture.model` 查看独立采集的 TOM 结果。脚本不自动修复公式和关系。

<a id="pages"></a>
## 在最终 PBIX 上逐页取证

只在采集端安装可选依赖。实测普通权限 Windows、Python 3.14.6、中文 Desktop 2.155.756.0。驱动使用 WebView2 接口，版本固定为 `0.3.1`。本机管理员启动时未开放调试端口。需保持桌面解锁、窗口展开，其他应用可遮住窗口。启动和关闭时 Desktop 仍可能短暂切到前台。

```powershell
python -m pip install pbidriver==0.3.1
python -B scripts/pbipgen.py run examples/multitable/spec.json --out build/pages-01 --page-plan examples/multitable/pages.json --checks examples/multitable/checks.json
```

`--page-plan` 与 `--observe-example` 互斥。输入规格或 PBIP 时先导出，已有 PBIX 直接使用副本。加 `--preflight-only` 检查驱动、Desktop 和计划格式，实际页面和读数要在运行时核对。`run` 采集 `pages/observations.json` 和 PNG，最后按 `--checks` 重开查缓存并复判。不带 `--checks` 时只验证页面计划，不做独立的 DAX 核对。

已有 PBIR 格式 PBIX 可直接取证。`--out` 必须是尚不存在的目录。以下示例使用上面生成的文件重新采集，结果独立存放。

```powershell
python -B scripts/pbipgen.py capture build/pages-01/MultiTableDemo.pbix --out build/evidence-02 --spec examples/multitable/spec.json --plan examples/multitable/pages.json
if ($LASTEXITCODE -ne 0) { throw '请查看 evidence-02/observations.json 的 pageEvidence.errors' }
python -B scripts/pbipgen.py verify build/pages-01/MultiTableDemo.pbix examples/multitable/checks.json --observations build/evidence-02/observations.json --report build/evidence-02/capture.json
python -B scripts/pbipgen.py recheck build/pages-01/MultiTableDemo.pbix examples/multitable/checks.json build/evidence-02/capture.json --observations build/evidence-02/observations.json
```

### 计划和输出

- `capture` 省略 `--plan` 等价于 `{}`，按 PBIR 页序采集所有可见页。`--spec` 额外按内部名查漏。隐藏页默认记录为「跳过」，用 `{"includeHidden":["p2"]}` 指定要采集的隐藏页。驱动要能看到对应编辑页签。显示名重复、页序或隐藏状态不符、实际视觉 ID 或类型与 PBIR 不符时停止，避免把别页当成目标页。
- [多表示例计划](../examples/multitable/pages.json) 的 `sequence` 指定一页 `page`、一个经典 `slicer` 和若干单值 `cards`，都用内部名。按 `initial`、`select` 中各项、`clear` 依次记录。名称与 `checks.json` 的 `step` 一致。要求初始未选择，每次单选一项并复核选中值，清除后卡片应恢复。
- [课程计划](retail/course-pages.json) 的 `matrix` 与 `sequence` 互斥。按 `slicers` 声明顺序选择 A、B，再清除 B、A，连同初始状态共五帧。两个选项都须唯一且可见。双选时在 `visual` 的非空单元格中匹配 `expect` 连续文本，清除后核对是否恢复相应状态。`focus` 单独采集目标焦点画面并核对返回，`expanded` 检查矩阵展开证据。
- [财务计划](retail/finance-pages.json) 的 `forecasts` 按 `页/视觉` 读取原生预测配置、预测线和区间。发现滚动或文字截断默认转人工复核。仅在明确接受局部检查时把目标加入 `visibleOnly`，复判报告 `pages.visibleOnly` 列出实际受限的视觉。不可将屏幕外的行列视为已核对，精确总数或明细另用 DAX 验证。
- 表格和矩阵需要含非空数据单元格的明细行。表头、行选择控件、合计行单独出现时均不足以通过。旧记录缺少 `rows` 时须重新采集。启动时连接中断或超时最多重连两次，`startupRetries` 按发生顺序记录每次重连前的异常类型，已执行的切片器操作不会重放。
- 若源数据证明双切片器筛选后同页附表应为空，参照[课程计划](retail/course-pages.json)在 `expectedEmpty` 中按表格内部名声明 `steps` 和 `headers`。步骤仅限「选择 A」「选择 B」「清除 B」。该步必须没有数据行且表头逐项相同，其他步骤仍要有明细行。主矩阵和 `fullTables` 目标不可使用此例外。
- 例如将 `"fullTables":["regions/region_store","products/sku_rank"]` 加入计划，同时从 `visibleOnly` 移出这些目标。采集器读取网格提供的行列总数和每次滚动后的坐标、文本及截断状态，并检查滚动后是否恢复初始视口。单个网格上限 100 万格，最多尝试 300 步，滚动循环限时 90 秒。`recheck` 重新拼合各视口，首帧不一致、同一坐标读数冲突、截断、缺格或缺少坐标均不通过。`pages.fullTables` 只表示覆盖当前筛选和展开状态下网格声明的全部坐标，折叠层级和模型中未加载的行仍需另验。
- `steps` 中的实际值来自可见卡片文本。支持数字、千分位、千、万、百万、亿和百分号。`27.46 千` 读作 `27460`，保留 `raw` 原文。显示值可能已舍入，精确数值仍用 DAX 独立验证。
- `pageEvidence` 保存计划、页面、诊断和逐帧记录。每帧含时间、采集方式、内部名、显示名、操作、尺寸、视觉索引、原件和 PNG 的 SHA-256。采集只打开临时副本，核对实例 PID 和文件路径，用独立 WebView2 目录和本机临时端口，退出后清理。仅在可信桌面上打开可信文件，勿共享调试端口。

### 如何判定失败

采集端核对渲染稳定性、加载提示、弹窗、选中页、PNG 解码与空白画面。不同页或不同选择得到字节相同的截图会报错，允许清除后与初始图相同。纯色设计或完全相同的页面可能需人工复核。`--clean` 仍可能显示切片器编辑边框。请另查文字裁切、对比度和可读性。

采集失败保留 `pageEvidence.errors`，不要把已落盘的部分截图作为成功证据。`run --checks` 在页面待验时仍尝试查询缓存。`verify` 和 `recheck` 核对清单、顺序、卡片原文与读数、PNG 文件头、尺寸和指纹。缺图或换图时 `pages.status` 为「待验」，交互读数不参与通过判定，整体返回 1，保留独立的 DAX 与绑定结论。离线复判无需安装驱动，须保留原始操作记录和同目录编号图片。

## 新工程首次刷新

在 Windows 上从 spec 生成工程，避免将 Mac 的绝对数据路径写入 Windows 分区。换机器后先检查各表 TMDL 的 `File.Contents`。以下命令在技能目录的 PowerShell 中执行。

```powershell
python scripts/pbipgen.py gen examples/sales/spec.json --strict --out build/sales
if ($LASTEXITCODE -ne 0) { throw '生成失败' }
python scripts/check.py build/sales/SalesDemo --spec examples/sales/spec.json --bindings
if ($LASTEXITCODE -ne 0) { throw '工程核对失败' }
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/sales/SalesDemo.pbip export
if ($LASTEXITCODE -ne 0) { throw 'Desktop 导出失败' }
python scripts/pbipgen.py inspect build/sales/SalesDemo.pbix --spec examples/sales/spec.json
if ($LASTEXITCODE -ne 0) { throw '导出文件绑定核对失败' }
pwsh -NoProfile -MTA -File tests/observe_examples.ps1 build/sales/SalesDemo.pbix
if ($LASTEXITCODE -ne 0) { throw '明细页采集失败' }
python scripts/pbipgen.py verify build/sales/SalesDemo.pbix examples/sales/checks.json --observations build/sales/observations.json --report build/sales/verify.json
if ($LASTEXITCODE -ne 0) { throw '销售验收失败' }
```

`export` 用于尚未加载数据的新工程，在工程旁另存同名 `.pbix`。目标已存在会停止。只刷新你信任的数据源。已有数据缓存的工程不要走首次刷新流程。脚本导出后仍需执行下方的重开验收。

手工操作时也遵循同样顺序。

1. 等待窗口标题显示目标文件名，检查是否有文档错误。
2. 定位「某些表包含不完整数据或没有数据」提示栏，点其内部的「立即刷新」一次。若同时显示「需要手动刷新一个或多个计算对象」，先加载数据。不要按按钮名称取第一个匹配项。
3. 等待加载结束和保存按钮恢复可用。加载过程中不要重复点击。多表工程即使只点一次也偶发「在计算过程中遇到了循环引用。」。仅当加载窗口已报告此错误并出现「关闭」时，`export` 会关闭错误窗口，等待数据不完整提示恢复，再试一次。第二次仍报错、出现其他错误或等待超时都停止导出。保留错误信息，核对 CSV 路径、日期键、活动关系和计算列依赖。
4. 在「文件 → 另存为 → 浏览此设备」里选「Power BI 文件 (*.pbix)」。核对目标目录与完整文件名，保存后重新打开验收。

## 另存为如何定位目标

1. 在本次启动的主窗口内查找文件选项卡 `Ribbon-file`、另存为选项卡和浏览按钮。WebView2 控件可能属于其他 PID，因此只限定主窗口的子树。前两项使用 `SelectionItemPattern.Select()`，浏览按钮使用 `InvokePattern.Invoke()`。
2. 在宿主 PID 下查找唯一可见的 `#32770` 另存为对话框。按扩展名匹配类型列表，向组合框直接父控件提交 `CBN_SELENDOK`。文件名框和地址栏的编号同为 `1001`，用 `Edit` 和 `ToolbarWindow32` 区分。
3. 仅允许在源文件所在目录另存同名、不同后缀的文件。回读类型、完整目录和文件名，发现目标已存在或路径不符就停止。核对通过后向该对话框提交 `WM_COMMAND/IDOK`，等待对话框关闭，再读取 PBIP 的报表引用或 PBIX 的容器条目。若地址栏只返回文件夹别名，请在完整路径可读的普通目录中操作副本。

Windows 可运行 `pwsh -NoProfile -MTA -File tests/test_save_as.ps1`，用系统文件对话框测试类型顺序、进程隔离、同名目录和目标保护。实际报表仍按下文重开验收。

## 刷新诊断

`gen --strict` 检查规格、字段绑定和本地源数据，不执行 M 或 DAX。自定义 M 中 `Table.RenameColumns` 的每对名称按原列名、新列名排列。映射写反时，生成器提示 `[待验]`，仍可生成工程。用下面的反例复验时，选择全新输出目录。

```powershell
python -B scripts/pbipgen.py gen tests/fixtures/reversed-m.json --strict --out build/reversed
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/reversed/ReversedMapping.pbip export
```

预期第二条命令返回非零，首次刷新停止，未导出 PBIX。`error.json` 应包含 `财务年报表` 和缺失的 `TotalAssets`，且 `attempt` 为 1、`retry` 为 `false`。

脚本在刷新失败或重试前将诊断目录写到标准错误。工程旁的 `<文件名>.pbip.refresh-<唯一编号>/error.json` 包含来源、时间、尝试次数、是否准备重试以及 UI 自动化可读的弹窗文字。`details` 中可见表名和具体原因，例如「财务年报」与「找不到表的“TotalAssets”列。」。加载期间右上角的关闭图标不代表任务结束。

首次打开报错记为 `attempt=0`。截图前后核对弹窗边界和覆盖区域的顶层窗口。无法安全截屏时只尝试让本轮 PID 的窗口直接绘制弹窗。归属不明或绘制为空白时不保留 `dialog.png`，在 `screenshotError` 记录原因。UI 自动化可能只读到标题，需结合首错图、源码和模型诊断。日志、截图和验收报告可能含业务数据及路径，分享前请检查。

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
- 查询可加 `"columnOrder":["行数","销售额"]`，逐列声明完整顺序。顶层可用 `workbook`、`pagePlan` 指向相对于检查配置的工作簿和计划，绑定文件指纹。`run` 须同时传入匹配的 `--page-plan`。工作簿指纹用于辨认输入，预期数值仍须独立复算。
- 顶层 `modelContract` 可写为 `{"tablesCount":2,"relationshipsCount":1,"relationships":[{"from":"订单[客户]","to":"客户表[客户]","active":true}]}`。计数与必需关系列表分别检查，`active` 可指定为 `false`。重判依赖原始模型证据，旧报告缺失时需要重新采集。
- 整数间精确比较，布尔值和字符串分别匹配。浮点数按十进制差额判断，取绝对容差与相对容差乘双方绝对值较大者的较大值。`verify` 和 `recheck` 默认绝对和相对容差各为 `1e-9`，`recalc` 默认相对容差为零。`absTol` 非负，`relTol` 在 `[0,1)` 内。
- 同一查询可设置 `"columnTolerance":{"销售额":{"absTol":0.005},"达成率":{"relTol":0.000001}}`。指定列只使用列内规则，省略项按零处理。此例销售额允许半分差额，金额规模再大也不会放宽阈值。三种命令都使用这些列规则。预期值应从源数据独立核算。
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

<a id="requirements"></a>
### 按需求逐项验收

仅含 `checks` 的旧配置继续只验 DAX。需要验证页面时，参照[多表检查文件](../examples/multitable/checks.json)加 `requirements` 数组及 `spec` 路径。`spec` 相对于检查文件解析。每项填写唯一 `id`、需求原文 `text`、布尔值 `required`、操作前提 `precondition`、证据类型 `type` 和目标 `target`。至少一项必验。一个要求包含多个读数时逐个拆开，例如清除筛选后分别检查销售额与数量。

| `type` | `target` | 预期从哪里来 | 实际证据 |
|---|---|---|---|
| `dax` | `checks` 中的查询名 | 对应查询的 `expected` 和容差 | 本轮报告 `#/checks/序号/rows` |
| `binding` | `页面内部名/视觉内部名` | `spec` 中的类型和完整投影 | 最终 PBIX 内对应的 `visual.json` |
| `interaction` | 同上，指定被观察的视觉 | 另填步骤名 `step` 和标量 `expected` | 该步骤实际看到的卡片值或文字 |

先在 Windows 打开导出的 PBIX，不刷新。多表示例依次观察初始、单选旗舰、单选标准、清除选择，每次只保留指定筛选，等两张卡片更新后再记读数。关闭时不保存。可手工记录，也可用 UI 自动化读取实际控件。`verify` 不会操作切片器，也不会拿 DAX 查询补写操作结果。

在操作前和关闭后执行 `(Get-FileHash -Algorithm SHA256 build/multitable/MultiTableDemo.pbix).Hash`。两次结果相同时，把实际 64 位十六进制值填入 `pbixSha256`。若不同，请对最终文件重新操作。旧记录缺摘要且没有同期独立文件指纹可核对时，需重新采集。

例如把下面的部分记录存为 `build/multitable/observations.json`。`source` 相对于记录文件，首次验收须指向本次 PBIX。`steps` 按需求表中步骤首次出现的顺序填写，同一步仅一条，各卡片分别写入 `actual`。可选 `note` 记录选中状态、显示单位和原文。以下示意仅有「初始」，其余六个读数仍待验。

```json
{
  "source": "MultiTableDemo.pbix",
  "pbixSha256": "替换为操作时的 PBIX SHA-256",
  "steps": [
    {"step": "初始", "actual": {"p1/c_total": 78460, "p1/c_qty": 351}, "note": "未筛选，卡片显示 78.46 千、351"}
  ]
}
```

```powershell
python -B scripts/pbipgen.py verify build/multitable/MultiTableDemo.pbix examples/multitable/checks.json --observations build/multitable/observations.json --report build/multitable/result.json
```

- `requirements` 逐项列出预期、实际、证据位置、状态及差异。`summary` 统计四种状态。未传 `--observations` 时交互标为「需人工确认」，传了但缺读数或缺查询结果时标为「未执行」。`pending` 列出待补项目、目标和前提。已观察但值不符为「失败」。
- 进程退出码由 `passed` 决定。所有必验项及未关联的原有查询都须通过，运行错误也会阻断。选验项未通过会令 `allPassed` 为 `false`。只有 `allPassed: true` 才表示所有列出的检查通过。
- 操作值按显示单位换算，直接比较，不继承 DAX 浮点容差。布尔值与数字分开。报表变更后重新操作和验收。控件读数不能证明文字无遮挡，版式仍需看图。

<a id="examples"></a>
### 三个示例的正反对照

在仓库根目录执行 `python3 -B -m unittest discover -s tests -p test_examples.py`，直接从 CSV 复算检查文件中的预期值。Windows 按本文开头的销售命令分别生成、回读、导出、采集和验收，替换示例目录和工程名。每个 PBIX 使用独立目录。检查文件及操作要求如下。

| 目录及检查文件 | 工程名 | 页面采集 | 模型对照 |
|---|---|---|---|
| [finance](../examples/finance/checks.json) | FinanceDemo | `p1/c3` 初始 65.33%，在 `p1/v1` 选择 2023 年条形后 64.49%，清除后 65.33% | `F1` 用净利合计除以营收合计。`F2`、`F3` 分别保留五年和前四年，验证选区内最新期。只筛单年查不出多期加总错误。 |
| [sales](../examples/sales/checks.json) | SalesDemo | 从 `p1/v5` 数量列按产品名读取旗舰A、标准B、入门C和合计，记录 849、593、371、1813 | `S1`、`S2` 核对总数和分组，`S3` 另外核对最终明细的三列绑定、顺序和激活状态。 |
| [multitable](../examples/multitable/checks.json) | MultiTableDemo | 依次记录初始、旗舰、标准、清除的双卡片读数 | `D1` 分别检查日历覆盖和一月销售额。日期表应将订单筛到 5,320。`D2`、`D3` 单独查询产品类别。 |

`pwsh -NoProfile -MTA -File tests/observe_examples.ps1 <示例.pbix>` 只操作自己打开的 Desktop 实例。它用 UI 自动化读取控件，关闭后检查 PBIX 字节未变，在文件旁新建 `observations.json`。脚本只适配原始三个文件名、示例数据及中文控件。财务按 2023 年营收 44.31 定位条形，多表按千换算金额。若控件、单位或语言变化，按实际读数手工采集。既有操作记录请保留在原目录，新一轮使用新目录。

`python -B tests/example_controls.py build/negative` 在尚不存在的目录生成三份故意改错的 PBIP。先用 `check.py --spec` 对照原规格，分别应报资产负债率公式不同、第三列 `active` 为假、缺 `rel_date`。仅作反例测试时继续导出，例如：

```powershell
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/negative/multitable/MultiTableDemo.pbip export
if ($LASTEXITCODE -ne 0) { throw '对照工程未导出' }
python -B scripts/pbipgen.py verify build/negative/multitable/MultiTableDemo.pbix examples/multitable/checks.json --report build/negative/multitable/capture.json
```

反例不套用正例的操作记录。除了检查非零退出码，还要在 `requirements` 中核对实际失败原因。财务 `F2`、`F3` 误用全期加总，销售 `S3` 数量列未启用，多表 `D1` 一月销售额误为 78,460。仅缺操作记录或 Desktop 启动失败不能算检出反例。

<a id="recheck"></a>
### 文件指纹与离线复判

`verify --report` 在启动 Desktop 前记录文件指纹，读取查询和视觉后再核对一次。`reportVersion: 1` 保留 `source`、`passed`、`checks`，另记以下信息。

- `files` 按角色记录字节数和 SHA-256，包括 PBIX、检查配置、传入的操作记录，以及配置中 `spec` 和其中每张表明确引用的 `csv`。只验 DAX 的配置也可指定 `spec`。所有声明的文件都需提供，未声明的文件和自定义 M 访问的外部数据不会自动追踪。CSV 摘要不能证明缓存来自这份 CSV。
- `capture` 记录采集开始时间、Desktop 版本和 `refreshed: false`。`checks` 按查询顺序保存 DAX、实际列名、原始行、预期和生效的容差。空结果集保留列名。执行失败看 `failedStep` 和 `error`，不转存数据提供程序的异常全文。查询、结果、操作备注与文件路径会出现在报告中，请勿在这些字段中填入凭据。

下例在没有 Desktop 的机器上也可执行。使用 `verify` 的原始报告，传回当时使用的操作记录。没有使用操作记录时省略 `--observations`。`--report` 指向新文件，复判输出记录原报告的 `evidenceFile` 指纹。

```sh
python3 -B scripts/pbipgen.py recheck build/multitable/MultiTableDemo.pbix examples/multitable/checks.json build/multitable/result.json --observations build/multitable/observations.json --report build/multitable/recheck.json
```

`recheck` 允许 PBIX 改名或整包搬迁。保持配置对规格和 CSV 的相对引用有效，操作记录保留原字节。复判核对文件指纹，按当前检查配置逐行比较原始结果，重新读取 PBIX 视觉绑定和操作值。历史 `passed`、`summary` 和需求状态均不参与判定。命令不执行 DAX、刷新或页面操作。

| 现象 | 处理方式 |
|---|---|
| `fingerprint` | 输入变化或缺少当时的操作记录。找回原文件，或对新文件重新采集。 |
| `evidence` | 版本不支持、报告缺指纹、采集作废或输入不可读。补齐文件或重新采集。 |
| `results` | 缺少查询、列或返回行字段，或查询定义不符。检查原始报告。 |
| `checks[].errors` 或需求未通过 | 按行号、列名、需求编号定位数值差异和待补证据。 |

文件摘要只核对字节一致性。它无法鉴别证据来源，持有整包的人可以重写报告和数据。来源存疑时请在可信环境中重新执行验收。

<a id="delivery"></a>
## 交付包与跨机刷新

三个命令均离线运行。`pack` 把指定内容写入临时 ZIP，解到新位置，检查文件、试建工程并复判随包证据，成功后才发布。目标 ZIP 必须是新路径，所在文件系统须支持硬链接。`unpack` 仅接受本工具生成的交付包，使用新目录，失败时清理本次解出的副本。`audit` 可重复检查已解包的目录。

| 交付目的 | `pack` 参数 | 接收端能核对的内容 |
|---|---|---|
| 只需看现有数据 | `--pbix 原件.pbix` | PBIR 格式、本地 `DataModel` 非空、ZIP 及报表结构。原文件逐字保留，数据源路径也保留。没有 `recheck` 时未验数字或交互。 |
| 换机生成工程 | `--spec spec.json --include-data` | 直接声明的 CSV 和内联数据，按规格在新位置生成工程并严格回读。 |
| 携带可编辑工程 | `--project 项目.pbip` | 按入口引用收取同级报表、模型及支持的静态资源，允许三者不同名。未提供规格时保留原路径，列出待确认的数据源。另加 `--spec` 可按规格迁移直接声明的 CSV。 |
| 携带原验收记录 | `--pbix 原件.pbix --checks checks.json --capture capture.json` | 用 `verify` 的原始采集报告重新判定。若当时有操作记录，加 `--observations observations.json`，截图随记录收取。若配置引用规格，必须原本就是 `"spec": "spec.json"`，并提供 `--spec`。 |
| 从已完成的验收运行中选择报表和证据 | `--run 运行目录/run.json --spec spec.json --checks checks.json` | 核对运行指纹，按运行目录读取 PBIX、采集报告、操作记录及截图。无需原机器的绝对路径。可另加 `--project`，不要重复指定 PBIX 或证据。 |

已有 PBIX 的验收运行可省略 `--spec`，此时运行目录须有唯一一份 PBIX。`checks` 引用的页面计划随包保存到 `inputs/pagePlan.json`，工作簿须显式加 `--include-data` 才会保存到 `inputs/workbook.xlsx` 或 `inputs/workbook.xlsm`。`audit` 按包内路径和原始采集指纹复判，保留检查配置的原始字节。工作簿包含未映射的工作表，分发前请确认整个文件均可交付。

以[页面取证](#pages)生成的多表工程为例，下面假定运行目录为 `build/pages-01`。`--include-data` 也控制规格直接声明的 CSV，必须是规格同目录或下级的相对路径，分隔符用 `/`。PBIX 缓存、内联行、截图、文件路径和采集行本身也可能含有敏感信息。

```sh
python3 -B scripts/pbipgen.py pack --run build/pages-01/run.json --spec examples/multitable/spec.json --include-data --checks examples/multitable/checks.json --project build/pages-01/MultiTableDemo.pbip --out build/delivery.zip
python3 -B scripts/pbipgen.py unpack build/delivery.zip --out "接收 目录.1" --local "刷新 副本.2"
python3 -B scripts/pbipgen.py audit "接收 目录.1"
```

`manifest.json` 登记包内文件的相对路径、字节数和 SHA-256。路径越界、重名、链接、文件缺失、额外文件或指纹不符均会失败。清单不证明发布者身份。工程只收取入口、引用的定义、支持的资源和仍有效的归属清单，排除 `.pbi`、未完成的工作目录及无关日志。工具会拦截常见明文凭据赋值，未扫描二进制模型内部，也无法识别所有密钥和个人数据。交付前仍要人工核对内容及分发权限。

1. 先核对 `passed`、`errors` 和 `recheck`。原目录不必在线。保持接收目录完整，缺少 CSV 时按 `csv` 和错误中的表名补回原文件。手工修改过模型或图表的工程不会被重新纳入生成器管理。
2. `unpack` 或 `audit` 加 `--local`，在包外全新目录建立工作副本。副本引用接收目录的 `inputs/`。只对分区模板与相对路径均匹配的 CSV 改写 `File.Contents` 根目录。遇到手工 M 差异时停止。自定义 M 不会自动收取源文件，检查 `project.external` 中列出的路径及外部源，在目标机器另行配置。再次搬家要从接收目录重新制作副本。

旧工程仅更换目录名时，严格回读可接受经软链接指向同一份 CSV 的旧绝对路径，其他 M 文本仍须一致。要去除旧路径依赖，使用 `pack --project` 配合原始 `--spec`、`--include-data`，再 `unpack --local` 到新目录，原件保留。
3. 静态回读通过后，在目标机器用 Desktop 打开副本、刷新、另存到新 PBIX。重新采集页面或交互，使用 `inputs/checks.json` 运行 `verify` 和 `recheck`。旧 `capture.json` 仅适用于原件。即使新旧数值相同，重新导出后也要核对文件身份。

<a id="diff"></a>
## 结构化检查和两版差异

以下命令在本机只读文件，输出 JSON 到标准输出。PBIP 使用工程入口，PBIX 需要含 `Report/definition` 的 PBIR 格式。省略 `--json` 时，PBIX 仍输出原有文本，PBIP 默认输出 JSON。

```sh
python3 -B scripts/pbipgen.py inspect build/sales/SalesDemo.pbip --json --spec examples/sales/spec.json
python3 -B scripts/pbipgen.py inspect build/sales/SalesDemo.pbix --json
python3 -B scripts/pbipgen.py diff old/SalesDemo.pbip new/SalesDemo.pbip
```

`schemaVersion` 当前为 `1`。`project` 取入口文件名，`pages` 和 `visuals` 按内部名索引，页面顺序看 `pagesMetadata.pageOrder`。`bindings` 展开页、视觉、角色及从零开始的 `index`，实际表达式仍在 `pages` 中。`--spec` 增加视觉清单和字段核对。JSON 模式遇到绑定或布局错误会列出 `errors` 并返回非零。缺页、路径与内部名冲突、旧版 `Report/Layout` 等读取失败会在标准错误中说明原因。模型单独看 `model.status`，`unknown` 时 `definition` 为 `null` 且有 `reason`。已读取而没有关系的模型则有 `relationships: {}`。

例如只打算改 `p1/c1` 的现有标题文字，按原文件确认标题所在路径后运行以下命令。

```sh
python3 -B scripts/pbipgen.py diff old/SalesDemo.pbip new/SalesDemo.pbip --expect /pages/p1/visuals/c1/visual/visualContainerObjects/title/0/properties/text/expr/Literal/Value
```

- `changes.added`、`removed`、`changed` 分列新增、删除、改动，保留 `category` 和相应的 `before`、`after` 值。对比的是原始 PBIR 和可读的模型定义。`bindings` 是查找索引，避免重复计数。数组按下标比较，交换两列可能涉及多个路径。
- `--expect` 可重复，每次精确匹配一条 `path`，不支持前缀或通配符。路径按 JSON Pointer 转义，键中的 `~` 写为 `~0`，`/` 写为 `~1`。新增或删除整个对象时，按报告列出的对象路径核对其完整内容。路径匹配只验证修改范围，仍要检查值是否正确。
- 默认预期零变化。`unexpected` 列出额外变化，`missing` 列出预期却未发生的变化。`review` 非空时 `passed` 为 `false` 且退出码为 `1`。生成器的 `logicalId` 和 `lineageTag` 另列于 `identifiers`，不计入预期路径。标识无法对比时该项为 `null`。
- `modelComparison` 为 `definition` 时比较本工具支持的 TMDL 子集，包含 M、DAX 文本及关系。两份 PBIX 只按解压后的 `DataModel` 大小和 SHA-256 报 `binaryEqual` 或 `binaryChanged`。字节变化需复核，不能直接断言计算变化。跨格式、缺模型或未支持的 TMDL 记为 `unknown`，仍可查看页面差异。Desktop 另存也可能改写主题、版本或资源声明。

检查范围限于报表定义 JSON、上述模型内容和生成标识。不会检查外部 CSV 内容、图片资源、整包可打开性或真实交互。PBIP 输出可能包含源路径、内联数据及 M 表达式，对外分享前检查内容。涉及模型数据时对最终 PBIX 重新 `verify`。

<a id="repair"></a>
## 局部返修已有 PBIX

源规格仍完整时优先在源工程修改。只有 PBIR 格式的 PBIX 时，先用 `inspect` 找到页面和视觉的内部名。比如要把销售示例 `p1/c1` 的标题从“销售额合计”改为“销售额（元）”，把以下内容写入 `patch.json`。

```json
{"p1/c1":{"expect":{"title":"销售额合计"},"title":"销售额（元）","titleSize":16}}
```

```powershell
python scripts/pbipgen.py inspect input.pbix
$plan = python scripts/pbipgen.py patch input.pbix final.pbix patch.json --preview | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '预览失败' }
$plan.targets | ConvertTo-Json -Depth 30
# 确认配置未变且页、视觉、属性和新旧值均符合要求后执行
python scripts/pbipgen.py patch input.pbix final.pbix patch.json --expect-sha256 $plan.files.source.sha256
```

`--preview` 只输出 JSON，不启动 Desktop、不落盘。`changed` 按有变化的视觉计数，`targets[].changes` 使用与 `diff` 相同的路径。新增属性只有 `after`，删除属性只有 `before`。`--expect-sha256` 只锁定输入 PBIX。配置改动后重新预览。`expect` 使用与修改相同的写法核对指定旧值，任一项不符时整批停止。重复执行时，若仍要求旧值，会因前提过期而停止。去掉该前提并用新输出路径，已匹配时得到原字节副本。

| 可修改项 | 行为与边界 |
|---|---|
| `title`、`titleSize`、`titleBold`、`titleAlign`、`titleColor` | 只写明确给出的属性。新建标题同时打开 `show`。已有隐藏标题保持隐藏。`title` 命令另用 `python scripts/pbipgen.py title input.pbix spec.json titled.pbix --preview`，只选规格中带标题的视觉，按页和视觉内部名精确匹配。 |
| `position` | 可指定 `x`、`y`、`width`、`height`、`z`、`tabOrder` 的子集。完全越界或缺画布尺寸时停止，部分越界见 `targets[].warnings`。与其他视觉的交叠另用 `inspect` 核对。 |
| `xAxis`、`yAxis` | 按画面方向设置 `start`、`end`、`fontSize`，横条图横轴是数值轴。只改一端时检查另一端。分类字段侧若要切连续轴，明确写 `"type":"continuous"`。只给适用的数值字段设置固定范围，PBIX 静态检查无法推断全部模型列类型。 |
| `sort` | 整体替换 `visual.query.sortDefinition`，应先用 `inspect --json` 读取原排序并保留需要的字段。 |
| `objects`、`vco` | 分别对应 `visual.objects` 和 `visual.visualContainerObjects`，按数组下标合并 `properties`，保留其他属性及选择器。复杂表达式按属性替换。避免与同一格式组的简写同时使用。 |

`patch` 允许用全局唯一的视觉名，重名时必须写 `页面名/视觉名`。无法匹配、重复指定、同名歧义或路径冲突会在启动 Desktop 前停止。命令行成品和记录都只写新文件，父目录须存在且支持创建硬链接。默认记录为 `final.pbix.changes.json`，可用 `--report` 指定其他新文件。保留输入文件作为撤回版本。兼容 Python 接口沿用原来的目标替换行为，需保留记录时使用命令行。

原生报表有变化时，Desktop 将临时副本另存为 PBIP，脚本核对原视觉再修改。Desktop 从缓存导出并重开，全程不发起数据刷新。发布前按预览复核 `Report/` 的定义和资源，未指定的页、视觉、图片或手工属性有额外变化就停止。记录包含输入和输出指纹、`definitionsVerified` 及 `modelComparison`。`binaryChanged` 只说明模型字节变化，业务口径仍需验收。

需要在发布前验证 DAX 或字段绑定时，预览和执行都加 `--checks checks.json`。即使没有结构变化，执行时也需 Windows 重开候选文件。必验项不通过则不发布。成功记录中的 `verification` 可单独保存为采集 JSON 供 `recheck` 对成品复判。必验交互留到成品另做，先用仅含数据和绑定的配置，再针对最终文件采集操作并用完整配置 `verify --observations`。不要复用不同指纹的记录。

如果没有 Desktop、文件格式不支持、保存超时或目标无法回读，保留原件和已有输出。先看具体错误。不要改写原生包里的 JSON 再直接重打 ZIP，实测有文件通过 CRC 检查仍被 Desktop 判为损坏。改表结构、DAX 和度量值见 `modeling-mcp.md`。
