---
name: powerbi-pbip
description: 用 JSON spec 生成可用的 Power BI 报表工程（PBIP：TMDL 模型 + PBIR 画布），并处理 pbip↔pbix 的导出、反解与补丁。当任务要求「批量/可复现地生成 Power BI 报表」「pbip / pbir / tmdl 手写」「Power BI 自动化出图」「把 CSV 一键变成看板」「Power BI 作业/考核的实操题」「检查 pbix 里的表名列名/度量值/视觉绑定」时使用。含多表关系、计算列、DAX 度量值、层次、M 参数、多页、30+ 原生视觉、标题与筛选器，以及 Windows 下 pbip→pbix 的导出自动化序列。
---

# Power BI PBIP

PBIP 是纯文本工程：**TMDL** 描述模型（表/列/关系/度量值），**PBIR** 描述画布（页面/视觉 JSON）。
所以报表可以「写」出来，不必在 Desktop 里拖控件。

本技能提供三个能力：**生成**（spec → PBIP）、**反解**（pbix → 结构清单）、**补丁**（改已导出的 pbix）。

## 先判断走哪条路

| 目标 | 路径 |
|---|---|
| 从零做一份报表，交给 Desktop 打开即可用 | `pbipgen.py gen` |
| 已有 pbix，只想改字段/标题/格式 | `pbipgen.py patch` |
| 导出后标题丢失、需要补回 | `pbipgen.py title` |
| 想确认 pbix 里到底有什么 | `pbipgen.py inspect` |
| 要求最终交付一个 .pbix | 生成 → Desktop 刷新 → 另存为，见 `references/export-pipeline.md` |

## 快速上手

```bash
# 1. 校验（不生成文件）
python3 scripts/pbipgen.py gen spec.json --validate-only --strict

# 2. 生成
python3 scripts/pbipgen.py gen spec.json --out build/Demo
# -> build/Demo/Demo.pbip  build/Demo/Demo.Report  build/Demo/Demo.SemanticModel

# 3. 导出后用 spec 把标题补回 pbix（Desktop 会丢弃 title）
python3 scripts/pbipgen.py title out.pbix spec.json final.pbix

# 4. 抽查导出结果
python3 scripts/pbipgen.py inspect final.pbix
```

生成的 `.pbip` 用 Power BI Desktop 打开，第一次是空图 + 黄条，点一次「立即刷新」即加载数据。

## spec 最小骨架

```json
{
  "name": "Demo", "theme": "Innovate",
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

## 五条最容易踩的硬约束

1. **页面 `name` 必须 ASCII**（`p1`），中文只放 `display`。否则导出报「找不到 ActivePageN」，保存静默失败。
2. **标题写 `visualContainerObjects.title`**，生成器已处理；Desktop 导出会丢，必须 `title` 子命令补回。
3. **切片器字段不能带聚合**：用文本列，或 `"values_qrefs": ["表.列"]`。
4. **矩阵多级日期列**用 `_qrefs` 写三段（`表.列.变体.日期层次结构.年|季度|月份`），不要用真实 hierarchy。
5. **关系不能成菱形**：同一对表只能有一条活动路径，多余的加 `"inactive": true`。

其余 40+ 条实测坑见 `references/pbip-quirks.md`。

## 常用配方

```jsonc
// 多值 Y（组合图/柱形图并列多个度量值）
"y_field": ["销售信息表[销售收入]", "销售信息表[销售成本]"]

// 组合图：列 Y + 折线 Y2
{ "type": "combo", "category": "日期表[日期]",
  "y_field": "生产信息表[预算生产量]", "y2_field": "生产成本表[预算成本]" }

// 矩阵：行/列/值
{ "type": "matrix",
  "rows": ["科目余额表[一级科目]", "科目余额表[二级科目]"],
  "columns": ["时间表[日期]", "时间表[日期]", "时间表[日期]"],
  "columns_qrefs": ["时间表.日期.变体.日期层次结构.年",
                    "时间表.日期.变体.日期层次结构.季度",
                    "时间表.日期.变体.日期层次结构.月份"],
  "values": ["科目余额表[本期借方发生额]"] }

// 文本框（文案逐字照抄要求）
{ "type": "textbox", "text": "销售分析", "fontsize": 24, "bold": true, "align": "center" }

// 直线（shapeType 用英文）
{ "type": "shape", "shapeType": "line" }

// 日期表 + 时间智能
{ "name": "日期表", "dataCategory": "Time",
  "columns": [{ "name": "日期", "type": "date" }] }
```

## 导出成 pbix

没有纯代码通道（`pbi-tools compile` 已不可用），必须过 Desktop 的另存为对话框。
核心是纯键盘序列：

```
tab → alt+down → ↑×N → enter → alt+s
```

完整时序、刷新判定、落盘校验、故障处置见 `references/export-pipeline.md`。

## 验收

1. `gen --validate-only --strict` 零 error。
2. Desktop 打开无「你的报表存在无法解决的问题」浮窗。
3. 刷新后 `inspect` 里各视觉的 `queryRef` 与预期字段一致，标题非空。
4. 若交付 pbix：`DataModel` 大小与数据量匹配（几万行应在 100KB 量级）。
5. 视觉顺序（`tabOrder`）与要求清单顺序一致。

## 边界

- 只生成 **Import 模式**（CSV / 自定义 M / 内联行）。不生成 DirectQuery、增量刷新、计算组。
- 不负责**安装**自定义视觉对象（AppSource 之外的视觉需手工导入）。
- 不生成 RLS、数据源凭据、网关配置。
- 不保证视觉的像素级美观：位置/大小给了默认值，版式需按需调 `x/y/w/h`。
- `objects` 里的格式属性（字号、边框、条件格式）在官方 schema 中是自由区，
  不同 Desktop 版本对同一属性名的支持程度不同；写之前先用 `inspect` 看真实 pbix 里的写法。

## 参考

- `references/spec-reference.md` — spec 全字段与角色映射
- `references/pbip-quirks.md` — 40+ 实测坑与交付前自检清单
- `references/export-pipeline.md` — pbip→pbix 自动化导出、反解、补丁
- `references/opensource.md` — pbi-cli / pbip-forge / pbixray / pbi-tools / Tabular Editor 能力边界
- `examples/finance/`、`examples/sales/` — 可运行示例
- `examples/multitable/` — 多表 + 关系 + 计算列 + 标题的完整示例
