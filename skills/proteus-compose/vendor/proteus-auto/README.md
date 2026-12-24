# proteus-auto

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Proteus 8.17](https://img.shields.io/badge/Proteus-8.17-2EA44F.svg)](#)

**proteus-auto** 是一个面向 Proteus 8.x 的声明式原理图自动化引擎与 AI Agent 接口库。它通过纯 Python 代码描述电路拓扑，自动完成元件引脚解析、信号流向排版、正交避障布线、原生 `.pdsprj` 工程合成、`.SDF` 网表校验以及 VSM 仿真出图。

---

## 项目简介

传统的 Proteus 原理图绘制依赖人工在图形界面中查找元件、摆放位置并逐根拖拽导线。而在自动化或 AI Agent 辅助设计场景下，基于屏幕坐标点击（GUI RPA）的方式极易受到分辨率缩放、视口漂移和引脚重叠的影响。

`proteus-auto` 将原理图设计抽象为标准的代码接口：开发者或 AI Agent 只需声明**使用哪些器件**以及**引脚之间的连接关系**，无需手动计算任何图纸坐标或导线折点，即可直接生成可在 Proteus 中打开并交互仿真的 `.pdsprj` 工程文件。

---

## 核心模块

* **动态元件库解析 (`core/lib_scanner.py`)**<br>
  仅在用户本地运行时按需以只读方式扫描已安装的 Proteus `.LIB` 库文件（不落盘缓存、不再分发任何库衍生数据），自动提取任意器件的外框尺寸、引脚坐标、出线朝向、多子件映射（如 `74LS00:A..D`）以及隐藏供电引脚（`VCC` / `GND`），无需手工维护引脚坐标表。

* **信号流分层布局 (`core/layout.py`)**<br>
  基于有向图的 Sugiyama 分层排版算法，自动区分信号源（时钟、逻辑开关）、核心逻辑芯片、反馈门电路与终端显示负载（数码管、LED），按信号流向自左向右分列排布，并将电源与地终端就近贴合在目标引脚旁。

* **正交避障自动布线 (`core/autorouter.py`)**<br>
  采用 50 thou（半格）精度的二维网格 A* 寻路算法。将所有已放置器件的外框设为障碍区，严格遵循引脚法向出线约束（Pin Stub）与拐弯惩罚，自动规划横平竖直的正交导线，并在多引脚网络中自动构建 T 型分支结点（Junction）。

* **原生工程合成与网表验证 (`core/dsn_builder.py` & `core/sdf_verifier.py`)**<br>
  基于两遍序列化机制生成 Proteus 8.17 原生 `ROOT.DSN` 与 `ROOT.CDB` 数据结构，驱动 Proteus 编译输出原生 `.SDF` 纯文本网表，对生成电路的实际连通性与代码声明的拓扑做集合相等校验，并支持自动启动 VSM 仿真导出高清原理图。

* **反向工程读取与智能查错 (`core/project_inspector.py`)**<br>
  支持直接读取任意现有的 `.pdsprj` 工程文件，反解析出全部元件坐标、导线路径与底层引脚指针（`wire_ptr`）。无需启动 GUI 即可自动检测 **视觉假连线/虚接**（导线紧贴引脚但底层未啮合）、**关键控制端悬空**（如 `74LS160` 的 `ENP/ENT/MR/LOAD` 悬空或锁死接地）、**LED 极性反接与数码管高低位颠倒**、**电源短路与多输出冲突**，并在原理图画布上自动绘制红色定位圈与诊断报告，帮助 AI Agent 直接“看懂并定位”用户工程中的错误。

---

## 快速开始

### 环境要求

* Windows 10 / 11
* 本地已安装 Proteus 8.17
* Python 3.10+（依赖 `numpy`、`Pillow`、`pywin32`）

### 安装

```bash
git clone https://github.com/AwAIreE/proteus-auto.git
cd proteus-auto
pip install -e .
```

### 代码示例

以下是一个使用 `74LS160` 和 `74LS10` 构建 7 进制反馈清零计数器并驱动七段数码管的完整示例：

```python
from core.schematic import Schematic

# 1. 创建原理图对象
sch = Schematic("74LS160 Mod-7 Counter")

# 2. 添加器件（自动从本地库解析引脚几何信息）
sch.add("U1", "74LS160")
sch.add("U2", "74LS10", part="A")
sch.add("DISP1", "7SEG-BCD")
sch.add("CLK1", "DCLOCK", properties={"FREQ": "2Hz"})

# 3. 声明电气连接关系（自动布局、自动避障布线）
sch.tie_ground("U1.D0", "U1.D1", "U1.D2", "U1.D3")
sch.tie_power("U1.ENP", "U1.ENT", "U1.LOAD")
sch.connect("CLK1.OUT", "U1.CLK")

sch.connect("U1.Q0", "U2.A", "DISP1.D0")
sch.connect("U1.Q1", "U2.B", "DISP1.D1")
sch.connect("U1.Q2", "U2.C", "DISP1.D2")
sch.connect("U1.Q3", "DISP1.D3")
sch.connect("U2.Y",  "U1.MR")

# 4. 生成 .pdsprj 工程 -> 校验 .SDF 网表 -> 运行仿真并导出 300 DPI PNG
artifact = sch.build_and_verify(out_dir="./out", tag="mod7_counter", sim_seconds=2.4)
print(artifact.sdf_result.summary_line)
```

---

## AI Agent 与 MCP 接入

本仓库内置了标准 Model Context Protocol (`stdio` JSON-RPC 2.0) 服务端与多平台插件清单，可直接接入主流 AI 编程助手。

### 1. Claude Code (`cc`)

```bash
claude plugin marketplace add AwAIreE/proteus-auto
claude plugin install proteus-auto
```

或者直接挂载 MCP 服务端：

```bash
claude mcp add proteus-auto -- python /path/to/proteus-auto/mcp_server.py
```

### 2. DeepSeek Harness (`dsh`)

```bash
dsh plugin add github:AwAIreE/proteus-auto
```

### 3. OpenAI Codex CLI (`codex`)

```bash
git clone https://github.com/AwAIreE/proteus-auto.git ~/.codex/skills/proteus-auto
```

并在 `~/.codex/config.toml` 中添加：

```toml
[mcp_servers.proteus-auto]
command = "python"
args = ["/path/to/proteus-auto/mcp_server.py"]
```

### 4. 通用 MCP 客户端配置 (Cursor / Claude Desktop / Antigravity)

```json
{
  "mcpServers": {
    "proteus-auto": {
      "command": "python",
      "args": ["/path/to/proteus-auto/mcp_server.py"]
    }
  }
}
```

### 提供的 MCP 工具

* `proteus_search_devices`：按关键词检索本地 Proteus 元件库中的器件型号与所属库文件。
* `proteus_inspect_device`：查询指定器件的尺寸包围盒、引脚编号、引脚名、坐标及外伸方向。
* `proteus_build_circuit`：根据 JSON 拓扑描述自动完成布局、布线、`.pdsprj` 工程生成、`.SDF` 网表校验与仿真截图导出。
* `proteus_diagnose_project`：反向读取任意现有的 `.pdsprj` 工程，自动排查视觉假连线、悬空控制脚、极性反接、输出冲突及与参考电路的拓扑差异，并生成带红圈定位标注的诊断图。

---

## 目录结构

```text
proteus-auto/
├── core/
│   ├── lib_scanner.py       # 本地 .LIB 元件几何与引脚动态解析
│   ├── models.py            # 核心数据结构定义
│   ├── layout.py            # Sugiyama 信号流分层自动布局器
│   ├── autorouter.py        # 半格二维网格 A* 正交自动布线器
│   ├── dsn_builder.py       # Proteus 8.17 .pdsprj (ROOT.DSN / ROOT.CDB) 合成器
│   ├── project_inspector.py # 反向 .pdsprj 读取器与智能病因诊断引擎
│   ├── driver.py            # 仿真控制、网表编译与高清画布导出驱动
│   ├── sdf_verifier.py      # 原生 .SDF 网表解析与拓扑集合校验
│   ├── preview.py           # 离线几何预览图渲染
│   └── schematic.py         # 顶层声明式 Schematic API
├── tests/                   # 核心模块单元测试脚本
├── skills/proteus-auto/     # Agent Skill 规范文件 (SKILL.md)
├── mcp_server.py            # 标准 MCP 服务端入口
├── index.js                 # DeepSeek Harness (Cordis) 插件桥接入口
├── pyproject.toml           # Python 包配置
└── LICENSE                  # MIT 开源许可与合规声明
```

---

## 开源许可与声明

本项目采用 [MIT License](./LICENSE) 开源。

本项目为独立的第三方自动化与文件互操作工具，与 Labcenter Electronics Ltd. 无关联。仓库仅包含纯 Python 与 JavaScript 源码，不包含或分发任何 Proteus 官方二进制程序或 `.LIB` 元件库文件，使用时需依赖用户本地合法安装的 Proteus 环境。
