# 开源工具全景：能力、边界与选型

> 这一章是踩坑踩出来的地图。每个条目都标注了「能干什么」「不能干什么」「什么时候该选它」。
> 标 ⚠️ 的是有已知硬伤、用之前必须绕的。

## 一、总览

| 工具 | 语言/形态 | 能读 pbix | 能改 pbix | 需要 Desktop | 定位 |
|---|---|---|---|---|---|
| **PBIXRay** | Python 库 | ✅ 结构+DAX+数据 | ❌ | ❌ | 体检、反解 |
| **powerbi-modeling-mcp** | Node（微软官方） | ✅ 活模型 | ✅ 活模型 | ✅ | 建模主武器 |
| **pbi-tools** | .NET CLI | ✅ 提取 | ⚠️ 部分 | ✅ | 工程化、版本控制 |
| **Tabular Editor 2/3** | .NET 桌面 | ❌ 直接读 | ✅ 活模型 | ✅ | 手工建模、脚本化 |
| **DAX Studio** | .NET 桌面 | ❌ | ❌ | ✅ | 查询调优、性能分析 |
| **pbixray**（第三方分支） | Python | ✅ | ❌ | ❌ | 同上，更活跃 |
| **supergateway** | Node | — | — | — | MCP stdio→HTTP 桥 |
| **powerbi-desktop-bridge-cli** | Node（微软） | ✅ 状态 | ⚠️ reload | ✅ | 自动化截图、打开 |
| **powerbi-report-authoring-cli** | Node（微软） | ✅ PBIR | ✅ PBIR | ❌ | 报表页 JSON 校验 |

## 二、逐个说清

### 1. PBIXRay ⭐ 体检首选

- 仓库：<https://github.com/Hugoberry/pbixray>
- 安装：`pip install pbixray`

**能做**：不打开 Power BI，直接读 pbix 里的表清单、列 schema、**全部 DAX 度量值原文**、部分数据。

```python
import pbixray
p = pbixray.PBIXRay("report.pbix")
p.tables          # ['公司简表', '利润表10年', ...]
p.schema          # DataFrame: TableName, ColumnName, PandasDataType
p.dax_measures    # DataFrame: TableName, Name, Expression
```

**不能做**：任何写操作。改不了，也保存不了。

**什么时候用**：拿到陌生 pbix 的第一件事。先看清楚有几个表、多少度量值、DAX 怎么写的，再决定后面怎么动。
本技能 `pbipgen.py inspect` 用标准库读取报表定义，不依赖 PBIXRay。对已有 PBIX 的模型查询结果另用 `verify` 核对。

**实战价值**：本次靠它发现了「三个 pbix 是递进继承关系」——t27 里已经内置了 t26 的 12 个度量值，t28 里内置了 t26+27 的全部 28 个。这种结构光看文件是看不出来的。

### 2. powerbi-modeling-mcp ⭐ 改造已有 pbix 的主武器

- 仓库：<https://github.com/microsoft/powerbi-modeling-mcp>
- 安装：`npm i -g @microsoft/powerbi-modeling-mcp`
- 许可：MIT

**能做**：21 个工具组，覆盖 table / column / measure / relationship / partition / hierarchy / calculation_group / perspective / culture / function / query_group / security_role / calendar / named_expression / object_translation / trace / dax_query / connection / model / transaction / database。

支持三种目标：Power BI Desktop 本地实例、Fabric 工作区、PBIP/TMDL 文件夹。

**不能做**：

- **改不了报表页**。官方 README 明说 *cannot modify other types of Power BI metadata, such as report pages*。模型归它，画布归 PBIR。
- **只支持 stdio，不支持 HTTP**。跨机调用必须桥。
- **官方不支持 macOS**（本地实例部分）。

需要保留原 PBIX 模型并加表、加度量值、改 DAX 时，按[活模型指南](modeling-mcp.md)在工作副本上操作。

细节见 `modeling-mcp.md`。

### 3. supergateway ⚠️ 必须加 `--stateful`

- 仓库：<https://github.com/supercorp-ai/supergateway>
- 用法：`npx -y supergateway --stdio "<cmd>" --outputTransport streamableHttp --stateful --port 8931`

**作用**：把任何 stdio MCP server 转成 Streamable HTTP，让另一台机器能调。

**硬伤**：不加 `--stateful` 时，**每个 HTTP 请求都会新建一个独立会话**。表现是第一个请求 `Connect` 成功，第二个请求报 `Connection not found`。这个坑能浪费一小时，因为日志看起来一切正常。

**另注**：opencode 内置的 MCP 客户端在 gateway 重启后会卡在 `No valid session ID provided` 且无法自愈。解法是自写 fetch 客户端（见 `modeling-mcp.md` §二）。

### 4. pbi-tools ⚠️ compile 已不可用

- 仓库：<https://github.com/pbi-tools/pbi-tools>
- 安装：`dotnet tool install --global pbi-tools`

**能做**：`extract` 把 pbix 拆成源码目录（模型 + 报表），适合放进 git 做版本控制。

**不能做**：

- `compile` 已不可用。输出的是 PBT（Report + Model），**PBIX 仅支持 report-only**，做不出完整的 pbix。
- extract 的模型部分依赖 Desktop 的未公开 API，**仅 Windows**。
- README 自己承认 *only works in conjunction with PBI Desktop (hence, Windows only) and requires the use of undocumented APIs*。

**什么时候用**：想把报表纳入版本管理时。不要指望它生成可交付的 pbix。

### 5. Tabular Editor ⚠️ 读不了 pbix 文件

- Tabular Editor 2（免费）：<https://github.com/TabularEditor/TabularEditor>
- Tabular Editor 3（商业）：<https://tabulareditor.com/>

**官方明确**：*You cannot use Tabular Editor to directly load a .pbix file.*

它连的是**正在运行的 AS 实例**。工作流是：Desktop 打开 pbix → TE 连 `localhost:<端口>` → 改 → Desktop 保存。

**什么时候用**：需要图形界面批量改模型、写 C# 脚本（TE3 支持脚本化）、或者做计算组这类 MCP 覆盖不到的高级操作。

本次没用它，因为 Windows 上没装，而 MCP 已经够用。

### 6. DAX Studio

- 仓库：<https://github.com/DaxStudio/DaxStudio>

**能做**：连本地 AS 实例跑 DAX、看执行计划、性能分析、导出查询结果。

**不能做**：改模型定义（只读为主）。

**什么时候用**：查询慢、想知道某个度量值为什么卡。本次没用到，但排查「四季相加」那个 bug 时如果有它会更快——直接看 Server Timings 就知道扫了多少行。

### 7. powerbi-desktop-bridge-cli

- 安装：随 `@microsoft/powerbi-modeling-mcp` 一起装上，命令 `powerbi-desktop`

```bash
powerbi-desktop status          # 列出实例、当前文件、是否有未保存改动、PBIR 页面
powerbi-desktop open <file>     # 打开 pbip/pbix 并等待 bridge 就绪
powerbi-desktop reload          # 重载当前 PBIR
powerbi-desktop screenshot <page-id>
powerbi-desktop screenshot-all
```

**价值**：`status` 能直接告诉你 `hasUnsavedChanges: true/false`，比盯着文件时间猜要准。`screenshot` 能出真实渲染图，比只看 JSON 强一个量级。

**前提**：Desktop 里要开启 Bridge 预览功能。

### 8. powerbi-report-authoring-cli

- 安装：同上，命令 `powerbi-report-author`

```bash
powerbi-report-author doctor                 # 环境自检
powerbi-report-author validate <path>        # 校验 .pbip 或 .Report 目录
powerbi-report-author catalog                # 视觉类型目录
powerbi-report-author formatting             # 格式属性查询
powerbi-report-author expr                   # PBIR 表达式编解码
powerbi-report-author preview-visuals        # 预览视觉
```

**价值**：写 PBIR JSON 时的活字典 + 语法检查器。`validate` 能在打开 Desktop 之前就抓出 JSON 结构错误。

### 9. 其他提到过的项目

| 项目 | 说明 |
|---|---|
| **pbi-cli** | 社区 CLI，能做一些提取与转换，成熟度不如 pbi-tools |
| **pbip-forge** | PBIP 生成辅助，功能与 `pbipgen.py gen` 重叠 |
| **pbixray 第三方分支** | 修了原版的一些解析 bug，社区在维护 |

这些小众工具**没有在本次实战中验证过**，列在这里只是让你知道有这些东西存在，别当权威。

## 三、选型决策树

```
你要做什么？
│
├─ 只是想知道 pbix 里有什么
│   └─ PBIXRay / pbipgen.py inspect          （不需要 Desktop）
│
├─ 从零做一份新报表
│   └─ pbipgen.py gen → Desktop → 另存为      （不需要原模型）
│
├─ 在别人给的 pbix 上加东西
│   ├─ 模型（表/度量值/DAX）
│   │   └─ powerbi-modeling-mcp 连接 Desktop 副本，按需使用 supergateway
│   └─ 报表页（视觉/布局）
│       └─ 已支持的视觉属性先用 pbipgen.py patch --preview，其他改动在工程副本中完成
│
├─ 要把 pbix 纳入 git
│   └─ pbi-tools extract（仅 Windows）
│
└─ 要排查某个查询为什么慢
    └─ DAX Studio
```

## 四、HTML 报告是另一条产线

本技能产出的是 **pbix / PBIP**。如果你的交付物是**网页版报告**（ECharts、Chart.js 之类），那是另一套工具链，不要硬塞进这里。

只有三条经验值得带过去：

1. **ECharts 4.3.0 不支持 `bar` 的 `borderRadius`**（5.x 才有）。写了不报错，但也不生效。
2. **ECharts 4.3.0 的 markLine label 不支持 `insideEndTop` / `insideStartTop`**，会回退到左端并向右溢出画布。改用 `position: "middle"` + 白底 padding。
3. **headless 截图必须关动画**。`setOption({ animation: false, ... })` 全局加，否则截到的是动画中间态，看起来像「图表坏了」——本次曾因此误判「柱状图完全空白」，实际是动画没跑完。
