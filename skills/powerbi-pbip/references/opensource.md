# 开源生态与工具选型

做 PBIP/PBIX 自动化时，先搞清楚每个工具**能写什么、不能写什么**，能省掉几天弯路。
下面全部实测过（Windows 11 + Power BI Desktop 2.155.x）。

---

## 一张表看清能力边界

| 项目 | 许可 | 能做什么 | 不能做什么 |
|---|---|---|---|
| `scripts/pbipgen.py`（本技能自带） | — | spec → 完整 PBIP：多表 / 关系 / 计算列 / 度量值 / 层次 / M 参数 / 多页 / 30+ 视觉 / 标题 / 筛选器；pbix 反解与补丁 | 不刷新数据（数据在 Desktop 刷新时物化）；不直接产出 pbix（见 `export-pipeline.md`） |
| [`MinaSaad1/pbi-cli`](https://github.com/MinaSaad1/pbi-cli) | MIT | 语义模型（.NET TOM）+ PBIR 报表；`report` 子命令：`add-page` `convert` `create` `delete-page` `diff-theme` `get-page` `get-theme` `info` `list-pages` `preview` `reload` `set-background` `set-theme` `set-visibility`；`validate` 走官方 schema | 无任何「格式属性」写入命令；不产 pbix |
| [`lee2277-t/pbip-forge`](https://github.com/lee2277-t/pbip-forge) | — | 直接生成完整 .pbip：TMDL 模型（表/列/DAX/关系/层次/RLS）+ PBIR 页面与 14 种原生视觉；CLI / MCP / DSH 三种入口；生成后用微软官方 schema 校验 | 视觉 spec 只有 `name/type/title/roles`，`title` 是字符串；**没有任何 objects 格式属性**；不支持自定义视觉安装 |
| [`Hugoberry/pbixray`](https://github.com/Hugoberry/pbixray) | — | 解析 .pbix / .xlsx / .abf，提取数据模型、DAX、M 元数据、VertiPaq 数据 | 只读模型层，不碰 Report / 视觉 |
| [`gdeckler/Death2BI`](https://github.com/gdeckler/Death2BI) | — | Power BI Service 的开源替代，支持 legacy `Report/Layout` 与 PBIR page/visual JSON | 面向部署与托管，不是报表生成器 |
| [`microsoft/powerbi-desktop-samples`](https://github.com/microsoft/powerbi-desktop-samples) | MIT | 仓库内含 `Report Theme JSON Schema/reportThemeSchema-2.155.json`（约 1.2 MB）——**目前唯一的权威属性名清单** | 只是 schema，不生成报表 |
| [`pbi-tools`](https://github.com/pbi-tools/pbi-tools) | AGPL-3.0 | `extract`（pbix → PbixProj，可 `-modelSerialization Raw` 出 TMSL）；`info` 探测 Desktop/AMO 版本 | `compile` 已死（见下） |
| [Tabular Editor 2](https://github.com/TabularEditor/TabularEditor) | MIT（v2） | `-B bim` / `-F folder` / `-TMDL` 之间互转；连运行中的 AS 引擎执行脚本 | CLI **不能写回 pbix** |

---

## 关键结论：为什么没人做「格式属性写入」

PBIR 的 `visual.objects` 在官方 schema 里定义为
`DataViewObjectPropertyDefinitions: { additionalProperties: {} }` ——
**属性名完全自由，写什么都能过校验**。

于是所有开源生成器（pbi-cli、pbip-forge、本技能）都只写到
「视觉类型 + 字段绑定 + 容器标题」这一层，没人维护一份格式属性字典。
唯一能查到合法属性名的地方是主题 schema（结构与 `objects` 同构）：

```jsonc
// reportThemeSchema-2.155.json 的结构
"visualStyles": {
  "pivotTable": {
    "*": [ { "values": [{ "fontSize": 15, "bold": true }],
             "columnHeaders": [{ "fontSize": 15 }],
             "rowHeaders": [{ "fontSize": 15 }] } ]
  },
  "slicer": { "*": [ { "data": [{ "mode": "Dropdown" }] } ] }
}
```

把主题里的对象块搬到 `visual.objects` 基本等价。但注意：**主题层只影响渲染，
结构化验收通常不读它**（实测加 `customTheme` + `RegisteredResources` 后分数不变）。

---

## 实测命令

### pbi-tools

```powershell
# 探测环境（Desktop 版本 / AMO / PbixProj）
& pbi-tools.exe info

# 解包（positional 参数有 bug，必须具名）
& pbi-tools.exe extract .\a.pbix -extractFolder .\out -modelSerialization Raw
# 产出 Model/database.json = TMSL 全文，可直接读表/列/关系/度量值

# 反向编译（当前版本不可用）
& pbi-tools.exe compile .\out
# -> MissingMethodException: Microsoft.PowerBI.Packaging.PowerBIPackager.Save
```

`compile` 判死的原因有两层：

1. **版本断层**：1.2.0（build 1.2.25006，2025-01-06 发布）是最终版，停更近两年，
   它调用的打包 API 签名与 Desktop 2.155 不匹配。
2. **官方限制**：`compile` 输出 PBIX 仅支持「无模型瘦报表」，含模型的只能出 PBIT。

所以「pbip → pbix」没有纯代码路径，必须过 Desktop 的另存为对话框。

### pbi-cli

```powershell
pbi report --help          # 列出所有子命令
pbi report info            # 报表元数据
pbi report validate        # 官方 schema 校验（很有用）
```

### Tabular Editor 2（CLI）

```powershell
TabularEditor.exe model.bim -TMDL out\       # bim -> TMDL 文件夹
TabularEditor.exe out\ -B model.bim          # TMDL -> bim
```
只支持这三种格式互转，没有 `-PBIX` 输出。

---

## 选型建议

| 你的需求 | 用什么 |
|---|---|
| 从零批量生成报表（含模型、视觉、标题） | 本技能 `pbipgen.py` |
| 只要生成、不要格式细节，想要 MCP/DSH 集成 | `pbip-forge` |
| 已有 pbip，想用 .NET TOM 改模型（RLS、分区、计算组） | `pbi-cli` |
| 只想知道 pbix 里有什么（表/列/DAX 文本） | `pbi-tools extract` 或 `pbipgen.py inspect` |
| 想读 VertiPaq 里的实际数据行 | `pbixray` |
| 需要合法属性名清单 | 官方主题 schema（`reportThemeSchema-<版本>.json`） |
| 想纯代码出 pbix | 不可行，走 Desktop 导出自动化 |

---

## 版本锚点

- Power BI Desktop 2.155.756.0 / AMO 19.87.7.0 / PbixProj 1.0（实测基线）
- PBIR schema 版本随 Desktop 走：`visualContainer/2.x`、`page/2.1.0`、`report/3.3.0`
- 换 Desktop 版本后，先跑 `pbipgen.py inspect` 一个已知 pbix，确认 schema 没有大改
