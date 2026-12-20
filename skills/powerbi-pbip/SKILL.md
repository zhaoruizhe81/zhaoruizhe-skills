---
name: powerbi-pbip
description: 用 JSON spec 生成可用的 Power BI 报表工程（PBIP：TMDL 模型 + PBIR 画布），并处理 pbip↔pbix 的导出、反解、补丁，以及改造别人给的 pbix。当任务要求「批量/可复现地生成 Power BI 报表」「pbip / pbir / tmdl 手写」「Power BI 自动化出图」「把 CSV 一键变成看板」「往已有的 pbix 里加度量值/表」「Power BI 作业/考核的实操题」「检查 pbix 里的表名列名/度量值/视觉绑定」「核验模型数据口径是否可信」时使用。含多表关系、计算列、DAX 度量值、层次、M 参数、多页、30+ 原生视觉、标题与筛选器，Windows 下 pbip→pbix 的导出自动化序列，以及通过 powerbi-modeling-mcp 直连 Desktop 改活模型。
---

# Power BI PBIP

PBIP 是纯文本工程：**TMDL** 描述模型（表/列/关系/度量值），**PBIR** 描述画布（页面/视觉 JSON）。
所以报表可以「写」出来，不必在 Desktop 里拖控件。

**三条产线，先选路再动手。**

## 0. 先判断走哪条路

| 场景 | 路径 | 关键工具 |
|---|---|---|
| 从零做一份报表（数据是 CSV / 内联 / 自定义 M） | **生成** | `pbipgen.py gen` |
| **已有别人给的 pbix，要往里加表、加度量值、改 DAX** | **改造活模型** | `references/modeling-mcp.md` |
| 已有 PBIR 格式的 pbix，只改标题、格式或排序 | **补丁** | `pbipgen.py patch` |
| 导出后标题丢了 | **补回** | `pbipgen.py title` |
| 想知道 pbix 里到底有什么 | **反解** | `pbipgen.py inspect` |
| 验收重开后未刷新的本地模型 | **运行 DAX 对照预期值** | `pbipgen.py verify` |
| 拿到一份陌生模型，不确定数字能不能用 | **先验口径** | `references/data-integrity.md` |

判断口诀：**文件是空的就 gen，文件是满的就 modeling-mcp，只是显示不对就 patch。**

`gen` 产出的 PBIP 模型是全新的（从 CSV 重建），**不会、也无法**继承原 pbix 里的既有度量值与表结构。
所以要「保留原模型 + 加东西」，唯一可行的是连上 Desktop 的活实例改内存模型（见 §5）。

## 1. 快速上手（生成产线）

使用 Python 3.10 或更新版本。分发时将 `scripts/pbip/` 与入口 `scripts/pbipgen.py` 一起保留。
`gen` 使用 `--out`、spec 中的 `out` 或项目名作为输出目录，按此顺序取首个有效值。重建会替换同名工程的生成文件并清理旧页面、视觉和表。手工维护的模型请放在独立目录。

```bash
# 1. 静态校验，检查拼写和绑定。此步骤不会执行 Power Query 和 DAX
python3 scripts/pbipgen.py gen spec.json --validate-only --strict

# 2. 生成
python3 scripts/pbipgen.py gen spec.json --out build/Demo
# -> build/Demo/Demo.pbip  build/Demo/Demo.Report  build/Demo/Demo.SemanticModel

# 3. 用 Desktop 刷新、另存为 out.pbix 后，先核对标题和字段
python3 scripts/pbipgen.py inspect out.pbix

# 4. 仅在标题确有差异时，在 Windows 交互桌面执行
python scripts/pbipgen.py title out.pbix spec.json final.pbix
```

首次打开 `.pbip`，只点「某些表包含不完整数据或没有数据」旁的「立即刷新」一次。若还有计算对象提示，先等数据刷新结束。加载中不要重复点击。若加载已因循环引用失败，按 `references/export-pipeline.md` 关闭错误窗口后最多重试一次。超时、其他错误或再次失败时停止导出。核对行数和关键指标后再另存。

原生 PBIX 有实际改动时，`patch` 和 `title` 需要 Windows、PowerShell 7 和 Power BI Desktop。运行时保留桌面焦点，脚本在临时副本上操作，另存为 PBIP 后修改视觉，再由 Desktop 导出并重开。原件与输出路径须分开。无变化时逐字节复制。详见 `references/export-pipeline.md`。

## 2. spec 最小骨架

省略 `theme` 使用浅色主题 `CY24SU06`。需要深色样式时可显式选 `Innovate`，并检查文字对比度。

```json
{
  "name": "Demo",
  "tables": [
    { "name": "订单", "csv": "data/orders.csv",
      "columns": [{ "name": "客户", "type": "text" }, { "name": "金额", "type": "int64" }] },
    { "name": "客户表", "csv": "data/customers.csv",
      "columns": [{ "name": "客户", "type": "text" }, { "name": "地区", "type": "text" }],
      "measures": [{ "name": "总金额", "dax": "SUM('订单'[金额])", "format": "0" }] }
  ],
  "relationships": [
    { "name": "r1", "from": { "table": "订单", "column": "客户" },
                      "to":   { "table": "客户表", "column": "客户" } }
  ],
  "pages": [{
    "name": "p1", "display": "第 1 页",
    "visuals": [
      { "name": "v1", "type": "clustered_column", "x": 20, "y": 60, "w": 560, "h": 300,
        "category": "客户表[地区]", "y_field": "客户表[总金额]",
        "title": "按地区销售额", "titleSize": 20, "titleAlign": "center" }
    ]
  }]
}
```

完整字段、角色映射、类型别名见 `references/spec-reference.md`。

## 3. 五条最容易踩的硬约束

1. **页面 `name` 必须 ASCII**（`p1`），中文只放 `display`。否则导出报「找不到 ActivePageN」，保存静默失败。
2. **标题写 `visualContainerObjects.title`**。Desktop 2.155.756.0 实测保留了三份示例的全部 18 个标题。先检查再决定是否修改。
3. **切片器直接绑定列**。数值列也会保留为 `Column`。表格等视觉可用 `"agg": "none"` 取消默认求和。
4. **多级日期使用真实列**。在日期表中建立年、季度、月份，再依次绑定。`_qrefs` 只覆盖投影名称。
5. **核对活动筛选路径**。同一起点到终点存在多条路径时，按业务选择一条保留，其他关系加 `"inactive": true`。

其余 40+ 条实测坑见 `references/pbip-quirks.md`。

## 4. 常用配方

```jsonc
// 年份用整数列，固定横轴范围，避免自动刻度延伸到数据范围之外
{ "name": "trend", "type": "line", "category": "财务年报[年度]", "y_field": "财务年报[营业收入]",
  "xAxis": {"type":"continuous", "start":2006, "end":2021, "showTitle":false, "fontSize":10} }

// 多值 Y（组合图/柱形图并列多个度量值）
"y_field": ["销售信息表[销售收入]", "销售信息表[销售成本]"]

// 组合图：列 Y + 折线 Y2
{ "type": "combo", "category": "日期表[日期]",
  "y_field": "生产信息表[预算生产量]", "y2_field": "生产成本表[预算成本]" }

// 矩阵：行/列/值
{ "type": "matrix",
  "rows": ["科目余额表[一级科目]", "科目余额表[二级科目]"],
  "columns": ["时间表[年份]", "时间表[季度]", "时间表[月份]"],
  "values": ["科目余额表[本期借方发生额]"] }

// 文本框（文案逐字照抄要求）
{ "type": "textbox", "text": "销售分析", "fontsize": 24, "bold": true, "align": "center" }

// 直线（shapeType 用英文）
{ "type": "shape", "shapeType": "line" }

// 日期表 + 时间智能
{ "name": "日期表", "dataCategory": "Time",
  "columns": [{ "name": "日期", "type": "date", "isKey": true }] }
```

## 5. 改造别人给的 pbix（活模型路线）

**核心认知：pbix 不是可以随便改的文件，而是一个正在运行的数据库。**
`DataModel` 是 xVelocity 压缩的 AS 备份流，Tabular Editor 官方文档明确写 *You cannot use Tabular Editor to directly load a .pbix file*。
所以正确的做法不是「解包改文件」，而是：**Desktop 打开 → 连上本地 AS 实例 → 改内存模型 → Ctrl+S 落盘**。

完整流程见 **`references/modeling-mcp.md`**，这里只列骨架：

```
Windows 装 MCP → supergateway 桥成 HTTP（必须 --stateful）→ 自写客户端调 21 个工具
→ Desktop 命令行打开 pbix → 从 msmdsrv 端口 Connect
→ table_operations 建表 → measure_operations 建度量值 → 验证 → Ctrl+S → 取回校验
```

三个必须知道的坑：

1. **度量值名里的不间断空格（U+00A0）**。中文模型的 `03 00 现金流量小计` 可能用 NBSP 而非普通空格，手写 DAX 永远匹配不上，报错只说「找不到该度量值」。**必须先 `measure_operations List` 拿真实名，正则归一化后程序化替换，绝不手敲。**
2. **MCP 报 timeout 不等于失败**。`table_operations Create` 报超时后再建会提示「表已存在」。每次重试前先 List 核实。
3. **保存需要 Session 1 的窗口焦点**。SSH 在 Session 0 发不了 SendKeys，必须用 `schtasks /it` 把脚本投到用户桌面会话，`SetForegroundWindow` + `SendKeys("^s")`。

## 6. 数据口径校验（交付前的必做项）

**模型能算，不代表算得对。** 这是本技能最容易出事故的地方——曾有一份月度 YTD 模型，`利润表小计 = sum(金额)` 把四个季度的累计值相加，营收被放大四倍，差点交出「净利率 22.36%、ROE 29.45%」的假报告，而真相是三年连亏。

`inspect` 只验结构不验数字。**任何要写进报告的数字，交付前必须过 §`references/data-integrity.md` 的三项勾稽：**

1. 资产负债表平衡：资产合计 = 负债合计 + 所有者权益
2. 利润链条：营业利润 + 营业外收入 − 营业外支出 − 所得税 = 净利润
3. 抽样反算：取一个期间、一个实体，手算一遍与模型输出比对

三条过不了，就不要写报告。

## 7. 导出成 pbix

没有纯代码通道（`pbi-tools compile` 已不可用），必须过 Desktop。

在 Windows 交互桌面使用 PowerShell 7。销售示例先生成新工程，再自动刷新、导出和重开验收。

```powershell
python scripts/pbipgen.py gen examples/sales/spec.json --strict --out build/sales
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/sales/SalesDemo.pbip export
if ($LASTEXITCODE -ne 0) { throw '导出失败，请查看诊断目录' }
python scripts/pbipgen.py verify build/sales/SalesDemo.pbix examples/sales/checks.json --report build/sales/verify.json
```

刷新失败时查工程旁的 `*.pbip.refresh-*/error.json` 和弹窗截图。`verify` 使用独立的 Desktop 进程，查询本地模型，输出实际行和差异。预期值应从原数据独立复算。验收失败返回非零退出码。详见 `references/export-pipeline.md`。

## 8. 验收

1. `gen --validate-only --strict` 无错误或警告。出现未知字段时先按路径和拼写建议核查配置。
2. Desktop 打开无「你的报表存在无法解决的问题」浮窗。
3. 刷新后 `inspect` 里各视觉的 `queryRef` 与预期字段一致，标题非空。
4. 交付 PBIX 前重开，在刷新前查询行数、关键度量值和分组结果。`DataModel` 字节数不代表行数。检查表格明细、卡片标题和数值是否完整。
5. 视觉顺序（`tabOrder`）与要求清单顺序一致。
6. **数据口径三项勾稽全部通过**（见 §6），关键数字与手算一致。

## 9. 边界

- 只生成 **Import 模式**（CSV / 自定义 M / 内联行）。不生成 DirectQuery、增量刷新、计算组。
- 不负责**安装**自定义视觉对象（AppSource 之外的视觉需手工导入）。
- 不生成 RLS、数据源凭据、网关配置。
- 不保证视觉的像素级美观：位置/大小给了默认值，版式需按需调 `x/y/w/h`。
- `objects` 里的格式属性（字号、边框、条件格式）在官方 schema 中是自由区，
  不同 Desktop 版本对同一属性名的支持程度不同；写之前先用 `inspect` 看真实 pbix 里的写法。
- **本技能产出的是 pbix / PBIP，不是 HTML 报告**。要做 ECharts 网页版报告，那是另一条产线（见 `references/opensource.md` 末尾的指路）。

## 10. 参考

- `references/modeling-mcp.md` — **改造已有 pbix**：MCP 安装、桥接、建表建度量值、NBSP 解析、保存验证
- `references/data-integrity.md` — **数据口径校验**：YTD 累计陷阱、三项勾稽、抽样反算
- `references/spec-reference.md` — spec 全字段与角色映射
- `references/pbip-quirks.md` — 40+ 实测坑与交付前自检清单
- `references/export-pipeline.md` — pbip→pbix 自动化导出、反解、补丁
- `references/opensource.md` — 全部开源工具的能力边界、仓库地址与选型建议
- `examples/finance/`、`examples/sales/` — 可运行示例
- `examples/multitable/` — 多表 + 关系 + 计算列 + 标题的完整示例
