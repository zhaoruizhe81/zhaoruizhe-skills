---
name: powerbi-compose
description: 按 JSON 规格、Excel 工作表映射、CSV 或内联数据构建、修改和验收 Power BI 原生可编辑报表。适用于 Power BI 作业和看板、PBIP 工程增量扩展、PBIR 和 TMDL 检查、PBIX 返修、Power Query 与 DAX 建模、高级视觉、Desktop 刷新导出、页面截图和切片器联动验收、独立数据复算、版本比较与跨机交付。修改已有 PBIX 模型时使用配套的活模型指南。
---

# Power BI 报表制作与验收

每次先读 [GOAL.md](GOAL.md)，再读 [TODO.md](TODO.md)。确定用户要交付的文件、必须保留的修改，以及要核对的数字、页面和操作。只检查时保持输入只读。改动时保留原件，给新工程、成品和验收报告分别选新路径。

## 按手头文件选入口

在技能根目录运行 `python3 -B scripts/pbipgen.py --help`，在命令名后加 `--help` 查看参数。离线步骤用 Python 3.10+ 标准库，读取 Excel 时另装 `openpyxl==3.1.5`。下文 Windows 步骤使用已解锁的交互桌面、Power BI Desktop 和 PowerShell 7，先核对[环境与版本](references/export-pipeline.md#environment)。只在信任报表和数据源时打开或刷新。

| 任务和输入 | 操作与产物 | 保护和故障定位 |
| --- | --- | --- |
| 多工作表 Excel | 按[字段映射](references/data-integrity.md#excel)运行 `excel mapping.json --out 新目录`，将 `tables.json` 的表和关系加入同目录规格 | 核对来源行号和指纹。用 `recalc mapping.json plan.json` 直接从原工作簿复算 |
| 从零生成，提供 [spec.json](references/spec-reference.md) 和数据 | 离线 `run` 在新目录生成 PBIP 和 `run.json`。Windows 加 `--export` 另存 PBIX | 每轮独立目录。查[运行记录](references/export-pipeline.md#run)的 `failedStep`、`error` 和[刷新日志](references/export-pipeline.md#刷新诊断) |
| 返修已有 PBIP 工程 | 离线 `inspect --json` 盘点。追加对象用 `extend 工程.pbip 增量.json --preview`，核对后改用 `--out 新目录`，见[增量规格](references/spec-reference.md#原生预测与工程增量)。用 `diff` 对照两版 | 原件保留，新增计算和关系需在 Desktop 刷新、导出并重开验证。遇清单冲突按[安全重建](#rebuild)处理 |
| 只改 PBIX 的标题、格式、位置、轴或排序 | PBIR 格式可离线预览 `patch` 或 `title`。原生文件有改动时在 Windows 生成新 PBIX 和变更记录 | 先核对页、视觉、新旧值和原件指纹。遇重名、预期不符或额外变化查[局部返修](references/export-pipeline.md#repair) |
| 保留现有 PBIX 模型，加表或改 DAX | Windows 用 Desktop 打开工作副本，通过外部建模 MCP 修改并保存副本，重开查值 | 确认窗口、模型实例和保存路径都属于副本。超时先列出现有对象，见[活模型排错](references/modeling-mcp.md#troubleshooting) |
| 刷新已有 PBIP，或验收最终 PBIX | Windows 用 [run](references/export-pipeline.md#native-run) 复制 PBIP、按需换 `FilePath` 并刷新导出。输入 PBIX 时只验缓存和页面。单独查询用 `verify`，只采页面用 `capture` | 不保存原报表。核对 `failedStep`、模型关系和页面覆盖范围。离线用 `inspect`、`diff`、`recalc` 或 `recheck`，指纹不符时重新取证 |
| 交付已验收报表或可编辑工程 | 离线 `pack` 写新 ZIP，`unpack` 解到新目录，`audit` 复判。换机用 `--local` 建包外副本 | 核对数据分发权限，保留解包目录。查 `errors` 和 `project.external`，见[跨机交付](references/export-pipeline.md#delivery) |

生成范围为 Import 模型和[内置视觉](references/spec-reference.md#visual-types)。DirectQuery、增量刷新、计算组、行级安全、网关和凭据配置需另行处理。遇到现有模型中的这些设置，保留工作副本并先确认改动范围。外部工具见[选型参考](references/opensource.md)。

<a id="quickstart"></a>
## 从空目录跑销售示例

在技能根目录执行。`build/sales-quickstart` 须不存在或为空。重跑请在三条命令中统一换一个新目录。相对 CSV 路径从规格文件所在目录解析，`--out` 相对执行目录解析。

```sh
python3 -B scripts/pbipgen.py run examples/sales/spec.json --out build/sales-quickstart
python3 -B scripts/check.py build/sales-quickstart/SalesDemo.pbip --strict --spec examples/sales/spec.json
```

两条命令都应退出 `0`。目录内有 `SalesDemo.pbip`、`SalesDemo.Report/`、`SalesDemo.SemanticModel/`、`.SalesDemo.pbipgen.json` 和 `run.json`。报告应显示 `mode=offline`、`passed=true`、`stages.readback.visuals=8`。此时还没有 PBIX。

**反例，预期退出 `1`。** 故意拿财务规格核对刚生成的销售工程。应看到项目名期望 `FinanceDemo`、实际 `SalesDemo`，以及页面和字段差异。检查过程不修改工程。若报文件不存在，先核对路径，反例尚未复现。

```sh
python3 -B scripts/check.py build/sales-quickstart/SalesDemo.pbip --strict --spec examples/finance/spec.json
```

需要销售 PBIX 时，在 Windows 另开一轮。下面的 `--checks` 已包含导出、重开查询和离线复判。`--observe-example` 调用 `tests/observe_examples.ps1`，仅适配随附三个示例的中文 Desktop 控件。成功时看 `SalesDemo.pbix`、`observations.json`、`capture.json` 和 `recheck.json`，销售示例共 7 项。

```powershell
python -B scripts/pbipgen.py run examples/sales/spec.json --out build/sales-desktop --checks examples/sales/checks.json --observe-example
```

自有报表按[检查配置](references/export-pipeline.md#requirements)写明预期、必验项和操作步骤。需要逐页截图时用 `--page-plan` 代替 `--observe-example`，普通权限 Windows 另装 `pbidriver==0.3.1`。参考[单选卡片](examples/multitable/pages.json)或[双切片器与矩阵](references/retail/course-pages.json)。焦点模式、层级展开、预测与滚动范围见[页面取证](references/export-pipeline.md#pages)。`pages.visibleOnly` 所列视觉只核对可见区域。

<a id="rebuild"></a>
## 安全重建和局部返修

- `gen spec.json --validate-only --strict` 只校验输入。写入用 `gen spec.json --strict --out 新目录`，省略 `--out` 时依次采用规格的 `out`、项目名。生成器按规格新建 Import 模型，不继承已有 PBIX 中的表和度量值。数据源、关系、轴和别名见[规格参考](references/spec-reference.md)。
- **有生成清单**时，先关闭正在编辑工程的 Desktop。`gen` 只替换或清理 `.<项目名>.pbipgen.json` 登记且字节未变的文件。手工增补的对象、缓存和 PBIX 保留。发现冲突、旧工程缺清单或 Desktop 已重写定义时，另选目录生成，用[两版差异](references/export-pipeline.md#diff)逐项核对，再在副本合并手工修改。不要移植清单或重写摘要。
- **中断时**先确认发布进程已退出，完整备份输出目录和 `.pbipgen-<项目名>.work/`。`previous/` 中可能还有上版原件，`new/` 是暂存内容。按报错路径在副本恢复。按文件回滚，不要直接删除工作目录。
- **已有 PBIX** 预览用 `patch 原件.pbix 新版.pbix patch.json --preview` 或 `title 原件.pbix spec.json 新版.pbix --preview`。按 `页面内部名/视觉内部名` 定位。核对后去掉 `--preview`，用 `--expect-sha256` 指定预览里的 `files.source.sha256`。保留新版和 `.changes.json`，无变化时复制原字节。改表或度量值另看[活模型指南](references/modeling-mcp.md)。

<a id="readback"></a>
## 按最终文件验收

| 已有证据 | 能确认什么 | 还需核对什么 |
| --- | --- | --- |
| `run.json`、`check.py 工程.pbip --strict --spec 原规格` | 从磁盘回读本工具支持的模型、页面、视觉、绑定和布局。`--bindings` 展开各投影 | `preflightOnly=true` 仅自检。省略规格只做基础检查。静态检查不执行 M 或 DAX，见 `stages.validate.pending` 和[布局预检](references/spec-reference.md#layout) |
| `inspect 成品.pbix --json --spec 原规格`、`diff` | PBIR 页面结构和实际投影，可核对下标、聚合、别名与 `active`。两版比较可查改动范围 | 旧 `Report/Layout` 缺少 PBIR 定义。标题须另核对，`DataModel` 字节数或指纹不能证明业务结果 |
| [离线复算](references/data-integrity.md#recalc)与 Windows `verify --report` | 从 Excel、CSV 或内联行独立算预期，重开最终 PBIX，在刷新前对照行数、度量值和分组 | 金额用 `columnTolerance` 指定绝对误差。DAX 只覆盖列出的口径。表格需有数据行，滚动取证用 `fullTables` |
| `observations.json`、对应截图及[离线复判](references/export-pipeline.md#recheck) | 按文件指纹对照各步骤读数和绑定，`recheck` 使用原始采集行重新判定 | 人工看文字裁切、对比度、滚动和选中状态。单张截图无法证明筛选和清除均正确。文件变更后重新采集 |

交付时说明本轮 `mode`、实际执行的检查、失败和待验项。有需求表时分别看 `passed`、`allPassed` 和 `pending`。缺少必验交互记录时保留独立的数据结论，补齐证据后再验收。常见故障查[模型与画布排错](references/pbip-quirks.md)。
