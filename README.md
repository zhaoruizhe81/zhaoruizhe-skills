# zhaoruizhe-skills

个人 ZCode / Claude Code skill 合集。每个 `skills/` 下的子目录就是一个独立的 skill，包含必需的 `SKILL.md` 和可选的脚本/资源。

## 结构

```
zhaoruizhe-skills/
└── skills/
    ├── example-hello/      ← 一个 skill = 一个目录
    │   ├── SKILL.md        ← 唯一必需文件（frontmatter: name + description）
    │   └── scripts/        ← 可选：辅助脚本
    └── ...
```

## 安装方式

### 方式一：整个 clone 后手动拷贝

```bash
git clone https://github.com/zhaoruizhe81/zhaoruizhe-skills.git
cp -r zhaoruizhe-skills/skills/<skill-name> ~/.zcode/skills/
```

### 方式二：sparse-checkout 只取想要的 skill

```bash
git clone --filter=blob:none --no-checkout https://github.com/zhaoruizhe81/zhaoruizhe-skills.git
cd zhaoruizhe-skills
git sparse-checkout init --cone
git sparse-checkout set skills/<skill-name>
git checkout
cp -r skills/<skill-name> ~/.zcode/skills/
```

### 方式三：让 agent 用 skill-installer 安装

直接对 agent 说：

> 从 zhaoruizhe81/zhaoruizhe-skills 安装 skills/<skill-name>

安装后重启 ZCode 即可在 skill 列表中看到新 skill。

## 如何新增 skill

1. 在 `skills/` 下新建目录，目录名 = skill 名
2. 写一个 `SKILL.md`，头部必须包含 YAML frontmatter：

```markdown
---
name: my-skill
description: 一句话说清这个 skill 做什么、什么时候该用它（agent 靠这段决定是否加载）
---

# My Skill

这里写给 agent 的操作说明…
```

3. 可选：把辅助脚本放进同目录的 `scripts/`，在 SKILL.md 里写明用法
4. 提交并推送：`git add . && git commit -m "add my-skill" && git push`

## Skill 列表

| Skill | 说明 |
|---|---|
| [example-hello](skills/example-hello/) | 最小示例 skill，演示 SKILL.md 格式 |
| [arxiv](skills/arxiv/) | arXiv 论文检索（关键词/作者/分类/ID） |
| [cnki-citation](skills/cnki-citation/) | 检索中国知网(CNKI)文献并生成标准引文 |
| [docx](skills/docx/) | Word 文档创建、编辑与分析（来自官方 documents 插件，转载请注明原许可） |
| [ensp-labs](skills/ensp-labs/) | 华为 eNSP 实验自动化。用一份 JSON 校验网络规划，生成 .topo 工程、VRP 配置、规划表与拓扑图。支持离线启动预置、多块 EFZ 更新、控制台批量下发、AC 配置恢复、NAT 内网豁免、双栈 ACL、无线终端关联及抓包取证。附 A1 连锁园区示例和自动验收工具。 |
| [er-svg-generator](skills/er-svg-generator/) | 陈氏 ER 图的生成、渲染与布局优化（内置完整渲染器 `er/` 包，纯标准库；PNG 导出需 librsvg） |
| [flowchart-json-renderer](skills/flowchart-json-renderer/) | 从 JSON 生成黑白流程图（内置 Python 渲染器） |
| [graphviz-diagrams](skills/graphviz-diagrams/) | 创建、校验、渲染 Graphviz DOT/GV 图 |
| [html-to-sketch](skills/html-to-sketch/) | HTML 页面转分层 .sketch：文字层可编辑、背景单独渲染，可导入 Figma / Sketch / 即时设计（多页一文件，自动处理竖排与 CJK 大字重叠） |
| [irasutoya](skills/irasutoya/) | いらすとや 免费插画检索与批量下载（逆向 Blogger JSON feed，无依赖） |
| [jupyter-notebook](skills/jupyter-notebook/) | 创建/编辑 Jupyter 笔记本（.ipynb） |
| [kaggle](skills/kaggle/) | Kaggle 竞赛、数据集与 notebook 工作流 |
| [local-service-to-mcp](skills/local-service-to-mcp/) | 把本机已跑的服务（Docker/本地 HTTP）封装成零依赖 MCP server 并接入 opencode：含 stdio 模板、配置路径探测、三层验证与踩坑表 |
| [magpie-browser](skills/magpie-browser/) | 操作用户本人的真实 Chrome（共享登录态与标签页），需浏览器侧 Magpie 扩展 |
| [module-diagram](skills/module-diagram/) | 论文风格功能模块图 / WBS 树状图 |
| [orange-homework](skills/orange-homework/) | 生成、编辑、比较和验收 Orange Data Mining `.ows` 工作流。提供分类、回归、聚类、预处理和可视化示例，支持离屏导出画布、八种组件图和模型评价指标。 |
| [packet-tracer-labs](skills/packet-tracer-labs/) | Cisco Packet Tracer .pkt 实验文件工程：解密容器、手术式改写拓扑与配置；`pkt_lint` 读回 running-config 与结构化 IR，做四级验收（结构自检/加载准入/语义读回/运行时），覆盖 6.x–9.x 引用形态与四类 bring-up 缺陷 |
| [pe-dynamic](skills/pe-dynamic/) | Windows PE 动态逆向工作流（三线行为监控/Frida API探针/反反调试/trace找OEP脱壳，与 winpe-static 配对） |
| [powerbi-pbip](skills/powerbi-pbip/) | 用 JSON spec 代码生成 Power BI 报表工程（TMDL 模型 + PBIR 画布）：多表关系/计算列/DAX/层次/M 参数/多页/30+ 原生视觉；含生成前校验、pbix 反解与格式补丁、pbip→pbix 导出自动化；并支持用 powerbi-modeling-mcp 直连 Desktop 改造已有 pbix（加表/加度量值/改 DAX）与陌生模型的数据口径校验 |
| [ppt-master](skills/ppt-master/) | AI 驱动的可编辑 PPTX 生成工作流（含模板库，~120M） |
| [psd-compose](skills/psd-compose/) | 将 JSON 清单与素材装配为分层 PSD，支持活字、蒙版、智能对象、图层样式、回读校验与 Photopea 复验 |
| [qq-mail](skills/qq-mail/) | QQ 邮箱发信（支持中文附件名）/收发件查询 |
| [redteam-ops](skills/redteam-ops/) | 红队渗透八段链路编排、隧道与突破选型、成果验收判据（技能正文源自 dsh-purge v1.1.40，MIT） |
| [skill-creator](skills/skill-creator/) | 创建高质量 skill 的指南与脚手架 |
| [skill-installer](skills/skill-installer/) | 从 GitHub 仓库安装 skill（含私有仓库支持） |
| [snippet-to-image](skills/snippet-to-image/) | 将代码、中文文本、ANSI 终端输出和查询结果渲染为无标题栏、零边距 PNG。支持 Windows、Linux、macOS 终端风格和 10 种软件预设，可批量生成和分页。查看[终端样图](skills/snippet-to-image/examples/)、[Navicat SQL 高亮](skills/snippet-to-image/examples/navicat.png)和[结果表格](skills/snippet-to-image/examples/grid-light.png) |
| [springboot2-crud-codegen](skills/springboot2-crud-codegen/) | SpringBoot2 CRUD 代码生成器（黑盒 CLI） |
| [ssh-skill](skills/ssh-skill/) | SSH / SCP / SFTP 远程服务器操作 |
| [unsplash-download](skills/unsplash-download/) | 搜索并下载 Unsplash 图片 |
| [usecase-diagram](skills/usecase-diagram/) | UML 用例图渲染：JSON → SVG/高清 PNG（内置渲染器，支持图标/系统边界/include-extend） |
| [volcengine-seedream-imagegen](skills/volcengine-seedream-imagegen/) | 火山引擎 Seedream 文生图（Ark API） |
| [volcengine-tts](skills/volcengine-tts/) | 火山引擎豆包语音合成（Seed TTS） |
| [wikimedia-commons](skills/wikimedia-commons/) | 搜索并下载 Wikimedia Commons 自由版权图片（附作者/许可证/来源清单） |
| [window-use](skills/window-use/) | 桌面 GUI 自动化工具与知识库 |
| [winpe-static](skills/winpe-static/) | Windows PE 静态逆向七阶段工作流（壳检测/导入表威胁分类/IOC提取，含实测脚本；方法论提取自 binary-mcp、masriyan skill、REA） |
| [writing-skills](skills/writing-skills/) | 如何写好/验证 skill 的方法论 |
| [xmind-md-to-mindmap](skills/xmind-md-to-mindmap/) | 用 XMind 官网转换器+官方渲染引擎把 Markdown 转成思维导图 PNG（命令行，免登录） |
| [xxt-automation](skills/xxt-automation/) | 学习通多账号课程进度、作业待办、素材下载、附件暂存与提交、音视频续播（Node.js CLI） |
| [zip-mojibake](skills/zip-mojibake/) | 诊断与修复中文 ZIP 文件名乱码 |

> 注：`ppt-master`、`volcengine-*`、`skill-creator`、`zip-mojibake` 等在本地是通过符号链接安装的，本仓库存的是真实文件拷贝；含密钥的 `.env` 已全部剔除，使用前需按各自 `.env.example` / SKILL.md 说明自行配置。
