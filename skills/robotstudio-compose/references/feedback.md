# 在线控制与输入回放

[称重分流](../examples/control/inspect.json)中，`Present` 确认到料，下一周期锁存 `Mass` 的阈值判断。之后 `AtGate` 和 `Returned` 分别根据当前关节值和工具位置决定是否放行。改变[输入样本](../examples/control/samples.json)中第 3 周期的质量，保持规划字节相同，可观察到不同轨迹。

```sh
rsq control examples/control/inspect.json --inputs examples/control/samples.json --out weighed
rsq audit-control examples/control/inspect.json weighed
rsq control examples/control/inspect.json --inputs examples/control/samples.json --realtime --out paced
```

向 `--out` 提供不存在的目录。控制命令用 `version=3` 规划，NumPy 执行运动学，MuJoCo 复核已运行的轨迹与接触。`audit-control` 读取原始规划及其依赖模块，按采样顺序重新执行各周期，比较输出、决策、关节、时钟约束、轨迹和判据。规划、记录和另存的报告应分开保管。

## 输入和时间

在顶层 `inputs` 声明输入名称，最多 64 路。输入不可由 `set` 写入。

| `source` | 字段与触发条件 |
| --- | --- |
| `digital` | `initial` 为布尔值，`max_age` 为最大采样年龄，单位秒。 |
| `analog` | `initial`、`threshold` 为数值，另有 `max_age`。读数大于等于阈值时为高。 |
| `joint` | 指定 `joint`、`value` 与 `tolerance`，根据已执行的轴位置触发。 |
| `tool` | 指定 `tool`、`target` 与 `tolerance`，根据已执行的 TCP 正解触发。 |

第 0 拍从初始姿态开始。每一拍先收到当拍数据，再按同一输入快照处理各任务。任务间普通输出在下一拍可读。`if` 只在到达时选择一次。持续监测可用受限重复、`wait` 与联锁动作。关节和工具开关使用仿真反馈。没有外部采样时，数字量和模拟量仅能沿用尚未超期的初值或上次读数。

`--inputs` 是按 `tick` 严格递增的 JSON 数组，可跳过无样本的周期。每个元素与输入流的一行同形。每路每拍至多一条，`seq` 是递增的非负整数，`t` 是从本次起点开始的采样时刻，按控制时钟的秒数给出，不得倒退或晚于本拍。失效、乱序、未知名称、错误类型和超时会停止运行，保留最后已执行的关节位置，发送全低输出并报告 `stopped`。这是一种仿真故障响应，真实机械的失效状态需按设备单独设计。

## 逐拍连接

```sh
rsq control examples/control/inspect.json --stream --out live
```

程序每次先向标准输出写一行 `type=sample`，含 `tick` 和上一拍的 `state`。调用方回送一行并刷新，例如第 2 拍可写：

```json
{"tick":2,"samples":[{"signal":"Present","seq":0,"t":0.1,"value":true}]}
```

无采样也应回送该拍编号及空数组。随后读取 `type=command`，其中含轴位置 `q`、`outputs`、`done` 和 `stopped`。`done=true` 后停止写入，读取末行结果。未指定 `--report` 时末行为 `type=result`，指定报告时末行给出文件位置。单行最多 65536 字节。默认逐拍交互中每次等输入最多 5 秒。

Python 也可直接按需推进。以下代码从技能根目录运行，仅执行控制，不包含交付判定。

```python
import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts')
from robotics.feedback import Session

plan = Path('examples/control/inspect.json')
rows = json.loads(plan.with_name('samples.json').read_bytes())
inputs = {r['tick']: r['samples'] for r in rows}
ctl = Session.open(plan)
while ctl.trace is None:
    command = ctl.step(inputs.get(ctl.tick, []))
    print(command['tick'], command['outputs'])
```

## 软实时与复核边界

`--realtime` 采用单调时钟。第 `i` 拍从 `i × dt` 开始，输入到达和命令计算都应早于 `(i+1) × dt`。超期后不补发迟到命令。`samples.json` 中 `read` 和 `ready` 是相对本机启动的读入与计算完成时间。`peak_lateness` 是计算完成相对拍首的最大延迟，`missed` 统计到达或超过拍末的次数。调度会受主机负载影响，外部传输和机械执行时间不在计时范围内。复判核对已记录的时钟，不重演操作系统当时的负载。

在软实时模式中，外部样本的时间戳相对本机本次运行起点。到达时和运算完成时都要核对 `max_age`。即使还没有到拍末，过期也会阻止命令生效。流式运行的接触验证发生在已有轨迹上。控制停止和事后判据失败分别查看 `stopped` 与 `first_unmet`。本接口用于软件仿真和进程间联调，不直接下发到真实控制器。RobotStudio 站内的一次数字分支见[机构原生接口](assembly-native.md)，ABB RAPID 的实测握持分支见[虚拟控制器](vc.md)。
