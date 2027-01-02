# zhaoruizhe-skills

个人维护的 ZCode 与 Claude Code 技能合集，涵盖原型设计、文档与制图、数据分析和实验工具。每项技能都放在 `skills/` 下的独立目录里，入口是 `SKILL.md`，可按需安装。

## 安装

以下以渲染 UML 用例图的 `usecase-diagram` 为例。若要安装其他技能，把 `skill` 的值换成下方目录中的名称。

```sh
skill=usecase-diagram
git clone --depth=1 --filter=blob:none --no-checkout https://github.com/zhaoruizhe81/zhaoruizhe-skills.git
cd zhaoruizhe-skills
git sparse-checkout set --cone "skills/$skill"
git checkout main
```

选定安装位置后，复制整个技能目录。升级时先把同名旧目录移到技能搜索路径之外，避免新旧文件混用。`cases/` 下的可选实验按需下载。

| 客户端 | 安装位置 |
| --- | --- |
| ZCode | `~/.zcode/skills/` |
| OpenCode（个人） | `~/.config/opencode/skills/` |
| Claude Code（个人） | `~/.claude/skills/` |
| Claude Code（项目） | 目标项目根目录下的 `.claude/skills/` |

```sh
skill_dir="$HOME/.zcode/skills"
mkdir -p "$skill_dir"
cp -R "skills/$skill" "$skill_dir/"
```

使用前查看对应的 `SKILL.md`，按需安装依赖并配置外部服务。ZCode 可重启后查看技能列表，Claude Code 可用 `/skills` 检查加载情况。 [Claude Code 技能文档](https://code.claude.com/docs/en/skills)

## 技能目录

### 制图与可视化

| 技能 | 用途 |
| --- | --- |
| [er-svg-generator](skills/er-svg-generator/SKILL.md) | 生成带实体属性的 Chen 风格 ER 图，支持自动布局与 SVG、PNG 导出。 |
| [flowchart-json-renderer](skills/flowchart-json-renderer/SKILL.md) | 从 JSON 生成黑白流程图。 |
| [graphviz-diagrams](skills/graphviz-diagrams/SKILL.md) | 编写、校验和渲染 Graphviz DOT 图。 |
| [module-diagram](skills/module-diagram/SKILL.md) | 生成论文用的功能模块图和 WBS 树状图。 |
| [usecase-diagram](skills/usecase-diagram/SKILL.md) | 从 JSON 渲染 UML 用例图，支持系统边界、参与者和包含、扩展关系。 |
| [xmind-md-to-mindmap](skills/xmind-md-to-mindmap/SKILL.md) | 将 Markdown 转成 XMind 风格的思维导图，可导出 PNG 和 `.xmind`。 |

### 原型、文档与设计交付

| 技能 | 用途 |
| --- | --- |
| [ai-compose](skills/ai-compose/SKILL.md) | 从 JSON 离线生成多画板 `.ai`，自动检查串页、空白和文字遮挡，生成逐页预览总览。支持多字体排版、图片嵌入、SVG 导入、按对象改稿、差异热图和 CMYK PDF 导出。[安装与示例](skills/ai-compose/README.md) · [兼容性测试](skills/ai-compose/COMPAT.md) |
| [axure-homework](skills/axure-homework/SKILL.md) | 生成、修改和验证 Axure RP9、RP11 原型，支持 RP/1 和现有 `.rp` 工程。 |
| [html-to-sketch](skills/html-to-sketch/SKILL.md) | 将 HTML 页面转成分层 `.sketch` 文件，保留可编辑的文字层。 |
| [psd-compose](skills/psd-compose/SKILL.md) | 用 JSON 生成多画板分层 PSD，支持富文本、矢量形状、蒙版、调整层、共享智能对象和智能滤镜。可在 Photopea 中复验编辑结果并生成差异热图。[快速开始](skills/psd-compose/README.md) |
| [snippet-to-image](skills/snippet-to-image/SKILL.md) | [V9.8.2 插件架构](skills/snippet-to-image/docs/architecture-v9.md)在批量出图前检查输入。后项的 `theme` 与默认软件的专属参数冲突时，预检仍会保护场景图片和参数指向的文件。字体匹配失败后，修复配置即可在同一进程中重试渲染。用 `snip doctor --json` 检测字体，`snip plugin check` 检查入口。用 [`snip list`](skills/snippet-to-image/references/cli.md) 查看 38 款内置软件，`snip batch manifest.json` 批量出图，`snip plugin` [创建、试绘、打包和管理插件](skills/snippet-to-image/references/plugins.md)。支持代码、终端日志、SQL 结果、Jupyter 笔记本和软件界面，离线生成无标题栏、零外边距的 PNG，可分页、高清导出、按行或控件截图、加箭头和框选标注。运行 `snip render --app jy -o editor.png` 绘制[剪映专业版](skills/snippet-to-image/docs/jianying.md)工作区，也可从 SRT 和明文草稿生成字幕、时间线截图。[开发工具与终端图册](skills/snippet-to-image/docs/workspaces-v5.6.md)收录 VS Code、PyCharm、Dev-C++、Keil µVision、Python IDLE、CMD、PowerShell、Ubuntu GNOME 和 MySQL 的 42 张图。[Access 2019 图册](skills/snippet-to-image/docs/access.md)展示数据表、表设计、关系、查询、主子窗体和分组报表，可配合 MDB Tools 只读 `.accdb` 和 `.mdb`。[SSMS 18 和 19 图册](skills/snippet-to-image/docs/ssms.md)用成绩库展示表设计、多结果集、关系图、执行计划、权限和备份还原。支持 [Windows 10 和 11](skills/snippet-to-image/docs/windows-client.md) 桌面、加域、网络、资源管理器及系统管理工具，可搭配 [Windows Server 2019](skills/snippet-to-image/examples/ws-dashboard.png) 的 DNS、DHCP、IIS、AD、组策略和共享权限示例。支持[思科 Packet Tracer](skills/snippet-to-image/examples/pt-workspace.png)（配合 `packet-compose` 读取 `.pkt`）和[华为 eNSP](skills/snippet-to-image/examples/ensp-workspace.png)（`.topo`），也可从规划 JSON 画拓扑。另有 Hadoop、Spark、VMware、Wireshark、IDEA、Navicat、Xshell 及 AI 对话与创作界面。[样图](skills/snippet-to-image/examples/) · [能力表](skills/snippet-to-image/references/capabilities.md) · [回归报告](skills/snippet-to-image/docs/verification-v9.8.2.json) |

### 数据分析与报表

| 技能 | 用途 |
| --- | --- |
| [kaggle](skills/kaggle/SKILL.md) | 管理 Kaggle 竞赛、数据集与 Notebook。 |
| [orange-homework](skills/orange-homework/SKILL.md) | 创建和验证 Orange `.ows` 工作流，导出组件图和模型评估指标。 |
| [powerbi-compose](skills/powerbi-compose/SKILL.md) | 构建、扩展和验收可编辑的 Power BI 报表，支持 PBIP、PBIX、DAX、Desktop 导出、交互取证和数据复算。 |
| [spssq](skills/spssq/SKILL.md) | 离线生成、拆分与合并可编辑 SPV，复算统计结果并核对 SAV、OXML 和 SPV。可在 Windows 调用 IBM SPSS 后台引擎或操作原生界面。[安装与用法](skills/spssq/README.md) · [统计示例](skills/spssq/examples/inference/) · [兼容性](skills/spssq/compatibility.md) |

### 电路设计与仿真

| 技能 | 用途 |
| --- | --- |
| [circ-compose](skills/circ-compose/SKILL.md) | 按元件和网络生成可编辑的 Logisim-evolution `.circ` 工程，支持分层仿真、内部信号追踪、旧工程修改和自动布局。[快速开始](skills/circ-compose/README.md) · [电路示例](skills/circ-compose/examples/) |
| [proteus-compose](skills/proteus-compose/SKILL.md) | 用 JSON 生成 Proteus 工程，比较和局部修改已有工程，检查接线与布局。支持多 MCU、仪表读数、数字和模拟波形采集、协议解码与单变量批次。33 个顶层命令，Core 约 2.37 MiB，附计数器和四键八灯样例。用 `case` 搜索、按需安装和复判案例。[快速开始](skills/proteus-compose/README.md) · [14 个可选案例与下载](cases/proteus-compose/README.md) · [旧版工程、报告与录像](cases/proteus-compose/legacy.md) |

### 机器人与自动化

| 技能 | 用途 |
| --- | --- |
| [robotstudio-compose](skills/robotstudio-compose/SKILL.md) | 用 JSON 规划机构、控制程序和多机器人任务，在 MuJoCo 中复核轨迹、接触和力矩，或在 ABB RobotStudio 6.08 中生成、重开和验收原生工作站。[快速开始](skills/robotstudio-compose/README.md) · [示例](skills/robotstudio-compose/examples/) · [实测记录](skills/robotstudio-compose/TEST-RECORDS.md) |

### 网络实验与安全分析

| 技能 | 用途 |
| --- | --- |
| [ensp-compose](skills/ensp-compose/SKILL.md) | 从 JSON 规划生成华为 eNSP 工程，支持离线通信推演、故障模拟、增量验收和抓包取证。 |
| [opnet-compose](skills/opnet-compose/SKILL.md) | 用 JSON 构建 OPNET Modeler 14.5.A 原生工程，配置多子网、队列和 Proto-C 状态机，命令行仿真并从交付包复跑。支持离线查模型、查手册和绘图。[快速开始](skills/opnet-compose/README.md) |
| [packet-compose](skills/packet-compose/SKILL.md) | 从 JSON 规划或已有 `.pkt` 生成和返修 Cisco Packet Tracer 工程，支持离线推演、Windows 实机验收和交付包复核。可提取 `.pka` 题面、定位作答网络、另存配置并复核重开后的原生评分。[工程命令](skills/packet-compose/references/compose.md) · [PKA 活动](skills/packet-compose/references/pka.md) · [示例](skills/packet-compose/examples/) |
| [pe-dynamic](skills/pe-dynamic/SKILL.md) | 在 Windows 上观察 PE 文件运行时行为。 |
| `redteam-ops` | 红队行动流程参考。 |
| [winpe-static](skills/winpe-static/SKILL.md) | 静态分析 Windows PE 文件，检查文件结构、导入表和可疑指标。 |

### 开发与日常工具

| 技能 | 用途 |
| --- | --- |
| [qq-mail](skills/qq-mail/SKILL.md) | 查询 QQ 邮箱收发件，发送带中文附件名的邮件。 |
| [springboot2-crud-codegen](skills/springboot2-crud-codegen/SKILL.md) | 生成 Spring Boot 2 的 CRUD 代码。 |
| [xxt-automation](skills/xxt-automation/SKILL.md) | 管理学习通课程进度、作业待办、课件和音视频任务。 |
| [zip-mojibake](skills/zip-mojibake/SKILL.md) | 诊断中文 ZIP 文件名乱码，并按正确编码解压或重新打包。 |

## 新增技能

在 `skills/<skill-name>/` 下创建 `SKILL.md`。YAML 头部的 `name` 与目录名一致，`description` 写清用途与触发场景。

```markdown
---
name: my-skill
description: 说明这个技能能完成什么任务，以及何时使用。
---

# My Skill

说明所需依赖、操作步骤和验证方式。
```

可将脚本、示例和参考资料放在技能目录内，并从 `SKILL.md` 使用相对路径引用。新增技能后，在上方对应分类补一行。外部服务的配置示例可放在 `.env.example` 中，实际凭据保存在本地。引用第三方内容时，保留原作者、来源与许可证信息。
