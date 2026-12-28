# 统一工作站模型和执行接口

Agent 可以用一套命令读取四类规划，查看设备和任务，选择后端，再用原始记录复验。`model` 保存规划、外部依赖和派生对象图。`execute` 重读原件，按对象图声明的能力调用对应执行器。各类规划保留各自的机械和控制语义。

## 从现有规划开始

在技能根目录执行。以下各输出目录和报告文件首次使用时应当不存在。依赖安装见[通用平台](platform.md)。

```sh
python3 -B scripts/rsq.py discover --unified
python3 -B scripts/rsq.py model examples/platform/transfer.json --out cell --report model.json
python3 -B scripts/rsq.py execute cell --action preflight
python3 -B scripts/rsq.py execute cell --action run --backend mujoco --out sim
python3 -B scripts/rsq.py execute cell --action audit --project sim/project.zip --report proof.json
```

`execute` 也接受原始规划路径和 `cell/cell.json`。省略操作时只做 `simulate`。需要确认与上次规划完全相同时，加 `--fingerprint HASH`，取值为先前独立留存的 `model.json` 中的 `fingerprint`。只读取待验目录内同时提供的指纹，不能证明来源。

## 读取对象

`cell.json` 是模型索引的保留文件名，`format` 必须是 `rsq.workcell/1`。传入目录和直接传入索引均检查格式。`family` 区分 `abb` 工艺站、`platform` 通用仿真、`assembly` 自建机构和 `coupled` 刚体闭环。`input/plan.json` 保留原件字节。STEP、机构来源或控制模块保留在 `input/` 下的原相对路径，设备绑定另存 `binding.json`。`inputs` 记录各自的 SHA-256。重新载入时会由原件解析依赖、编译动作和生成图，核对全部字段。

| 字段 | 读取方式 |
| --- | --- |
| `graph.nodes` | 用 `device/picker`、`link/Slide`、`tool/Probe` 等 ID 取设备、连杆、关节、工件、工具或信号。`parent` 为父对象，`datum` 说明参考点，`properties` 保留专属参数。 |
| `graph.clock` | 时间步和时限使用秒。事件调度无固定步长时 `step` 可为空。 |
| `graph.tasks` | 按 `task/名称` 读取执行设备和已展开的 `actions`。`op` 是动作，`args` 是参数，`refs` 是对象引用。条件分支和模块调用保留其上下文。 |
| `graph.signals` | 按 `signal/名称` 查 `writers` 和 `readers`。图上是声明的读写关系，是否出现边沿需查运行记录。 |
| `graph.checks` | 每项含类型、参数和引用。计划内的检查通过后，原题约束仍要另按[题面验收](requirements.md)或[设计需求](synthesis.md)核对。 |
| `graph.edits` | 对象 ID 下列出可改的值、单位、原字段单位和路径。只写这里允许的参数。 |
| `capabilities` | `routes` 是该模型实际可用的后端及操作，`defaults` 给出默认选择，`prepend` 列出可插入的步骤类型。 |

世界位姿 `pose` 依次为 `x, y, z, roll, pitch, yaw`，长度用米，角度用弧度。`local_x` 等编辑项相对父坐标系。工件中心、顶面和工具 TCP 由 `datum` 区分。`orientation_defined=false` 表示没有方向实测。没有空间位姿的对象不填坐标。`source` 可回溯到输入。多次展开的同一步可能共享一个源字段。`action/任务名/序号` 从 1 开始，改动动作数量后，应按新图重新取引用。

## 修改参数和前置动作

下面的代码将 `edit.json` 绑定到刚才保存的模型，给 `load` 任务增加 0.2 秒，让原顺序检查继续引用原来的动作。

```sh
python3 -c 'import json; d=json.load(open("model.json")); json.dump({"fingerprint":d["fingerprint"],"prepend":{"task/load":[{"op":"delay","args":{"seconds":0.2}}]}},open("edit.json","x"))'
python3 -B scripts/rsq.py model cell --changes edit.json --out revised --report revised.json
python3 -B scripts/rsq.py execute revised
```

同一操作也可直接通过 Python 调用。将技能的 `scripts/` 加入 `sys.path`，从技能根目录运行以下代码。

```python
import sys
sys.path.insert(0, 'scripts')
from robotics.workcell import load_cell
from robotics.execution import execute

cell = load_cell('examples/single.json')
updated = cell.save('raised', {
    'fingerprint': cell.fingerprint,
    'set': {'device/picker': {'clear': 1.4}},
    'prepend': {'task/pick': [{'op': 'delay', 'args': {'seconds': 0.2}}]},
})
print(execute(updated, action='preflight')['summary'])
```

原生规划的 `clear` 在新副本中写成 1400 毫米，延时为 200 毫秒。无法精确表示的整毫秒和整毫米每秒会被拒绝。ABB 工艺站只允许给 `pick` 和 `spray` 前置延时，每次处理该任务的工件时执行。通用仿真和自建机构还可前置 `set`、`wait` 和直线 `move`，例如下列步骤。引用须取自当前对象图，参数还要满足原生或仿真后端的规则。

```json
[
  {"op":"set", "refs":{"signal":"signal/Ready"}, "args":{"value":true}},
  {"op":"wait", "refs":{"signal":"signal/Permit"}, "args":{"value":true,"timeout":2}},
  {"op":"move", "refs":{"tool":"tool/Probe"}, "args":{"mode":"linear","target":[0.32,0.1,0.2],"speed":0.1}}
]
```

修改会重新编译并校验副本。共享字段在一次变更中只赋值一次。改动外部控制模块时，另存模块及引用它的规划并重算模块指纹，再重新载入。直接改 `cell.json` 会导致重载失败。新规划需取得匹配的新工程和实测记录。

## 选择执行方式

[v4 闭环工程](coupled.md)的 `family` 为 `coupled`。其只读图包含传感器、自由负载、驱动、原始拓扑和 `stage` 为 `design` 或 `measured` 的判据。`lint` 检查模型，`simulate`、`preflight`、`run`、`audit` 均走 MuJoCo。复验使用 `--project DIR`。闭环仿真通过标为 `verified`，`delivered` 保持假。其余三类工程的操作见下表。

| 操作 | ABB 工艺站 | 通用仿真 | 自建机构 |
| --- | --- | --- | --- |
| `lint` | 规划与任务联锁 | 规划和引用 | 装配与程序 |
| `simulate` | 离线工艺推演 | 默认运动学 | 默认运动学 |
| `preflight` | 离线工艺推演，可回读 `--candidate` | 默认运动学 | 默认 MuJoCo |
| `compile --out DIR` | 用 `stage` 生成原生目录 | 导出模型和解析规划 | 导出装配模型、模块与程序 |
| `stage --out DIR` | 首跑目录 | 仅已绑定的搬运任务 | 接触复核后生成首跑目录 |
| `run --out DIR` | 需 `--install` 或 `--evidence` | 默认运动学，可选 MuJoCo | 默认 MuJoCo，显式运动学只预览 |
| `audit` | 两轮原生记录 | 仿真工程或已绑定站的两轮记录 | 仿真工程或两轮原生记录 |

`--backend auto` 按表选择。仿真复验以 `--project DIR` 或 `--project DIR/project.zip` 中的后端重放。显式指定的后端必须一致。`--block SIGNAL` 在预检或推演中屏蔽一个信号，使用原信号名。通用仿真 `run --retry` 只试原规划授权的调整。专用搜索、报告、视频和诊断开关继续使用原命令。

```sh
python3 -B scripts/rsq.py model examples/platform/handoff.json --binding examples/platform/handoff-abb.json --out station
python3 -B scripts/rsq.py execute station --action stage --out stage
python3 -B scripts/rsq.py execute station --action audit --evidence records --out replay
```

绑定只用于[有对应 ABB 映射的搬运任务](bridge.md)。`stage` 不启动 Windows。要自动建站并复开，使用 `--action run --backend robotstudio --install INSTALL --out NEW`。已有 `.rspag` 及 `first/`、`reopened/` 时，按[ABB 流水线](pipeline.md)或[自建机构复验](assembly-native.md)组织 `records/`。`--evidence` 分支只读已有记录，输出写入独立的新目录。

## 判断结果

`ok` 只说明所选操作成功。`delivered` 表示已通过该后端交付流程，仍需看 `pending` 和原题。`model` 为模型指纹，`plan` 为原始规划摘要。`summary` 报告任务、动作和判据数量，按可用证据给出实际秒数或 `estimated_duration_s`。`first_unmet` 记录失败位置，`result` 保留原始后端报告。

- `preview`、`compiled`、`prechecked`、`staged` 都不代表已交付。自建机构的运动学预览即使成功重放也保持 `preview`。
- 同一份通用仿真 ZIP 可以对应不同的 ABB 设备绑定。它只证明通用规划。对于带绑定的模型，检查 `summary.binding_verified`，只有相应的原生首跑、复开和跨端核对通过后该值才为真。
- 原生复验缺少轮次或所需文件时，`status=pending` 并列出缺项。损坏的站包、记录失配或实测未达标会留下 `status=failed` 和 `first_unmet`，均退出 1。输入格式错误或不支持的后端组合退出 2。
- 所有 `--report` 使用新文件，放在模型、证据和输出目录之外。不要将复判输出写入待复判的目录。
