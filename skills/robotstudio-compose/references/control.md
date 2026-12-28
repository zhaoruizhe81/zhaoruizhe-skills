# v3 机构控制和可复用行为

给定工艺目标而未限定机器时，先看[从需求设计三轴机构](synthesis.md)。需要自行定义机构、并行任务或新的控制能力时，直接使用下列接口。长度用米，旋转用弧度，时间用秒。运行需要 Python 3.10+、jsonschema 与 NumPy。复核接触和首次建站还需要 MuJoCo。可在独立 Python 环境中执行 `python3 -m pip install -r requirements-platform.txt`。

## 先跑一个有反例的控制模块

下文 `rsq` 代表在技能根目录执行 `python3 -B scripts/rsq.py`。使用不存在的输出目录。报告用 `--report` 写在相应目录外。

```sh
rsq discover --kind assembly --module examples/mechanisms/indexer.json
rsq lint examples/mechanisms/gauge.json
rsq certify examples/mechanisms/gauge.json --block Acquire --backend mujoco --out effects
rsq simulate examples/mechanisms/gauge.json --block Permit
rsq run examples/mechanisms/gauge.json --backend mujoco --out gauge
rsq audit examples/mechanisms/gauge.json gauge/project.zip --backend mujoco
```

[摆臂测头](../examples/mechanisms/gauge.json)的 `Arm` 任务先等 `Gate` 许可，随后两次调用 [ProbeAt](../examples/mechanisms/indexer.json)。每次伸出、确认到位、采集、撤回，在该次调用自己的时间窗口内核对脉冲宽度和两根轴的位置。屏蔽 `Acquire` 时，模块应检出脉冲缺失。屏蔽 `Permit` 时，`Arm` 在 2 秒后超时，命令退出 1，尚未调用 `ProbeAt`。后一个故障只证明整机的等待超时有效。

`compile PLAN --out DIR` 写出解析后的程序、原始规划、依赖的能力文件与 MJCF 模型，不执行控制。v3 的 `simulate` 默认做运动学推演，`run` 默认由 MuJoCo 执行[子步姿态与几何接触复核](assembly-mj.md)。显式 `run --backend kinematic` 生成的 `project.zip` 供预览，`status=preview`、`delivered=false`，复验也保留这项限制。`audit` 从原始规划和模块重放，并逐文件比对归档。失败轮只留诊断。原生 `.rspag` 交付见[独立建站与复开](assembly-native.md)。

## 规划和节拍

程序可声明 `inputs` 并由[在线执行器](feedback.md)逐拍更新。外部读数、位置开关均只读，普通 `simulate` 的初始值不代表现场样本。需要运行时数字选择的 RobotStudio 工程见[原生分支](assembly-native.md)。

`version` 固定为整数 3。`name` 是工程名。任务、轴、工具、信号、模块和参数的名称以英文字母开头，后接字母、数字或下划线，最多 31 个字符。不同任务、输出信号和导出名分别禁止只差大小写。文件中的其他字段如下。

| 字段 | 约束 |
| --- | --- |
| `assembly` | [装配树、工具、限位和初始位置](assembly.md)。手工装配可分叉。`design` 搜索 XYZ 与 RPP，`morphology` 可生成[多驱动和闭链机构](morphology.md)。 |
| `program` | 任务名到非空动作数组的映射，1 至 32 个任务。每个关节和信号只允许一个任务写。使用工具时占用该工具到根节点的全部活动轴。 |
| `checks` | 全程要求，1 至 256 条。模块的局部要求在调用时另加。 |
| `modules` | 可省略，至多 16 个相对路径和 SHA-256 引用。 |
| `obstacles` | 可省略，至多 128 个世界系箱体或圆柱。 |
| `dt`、`timeout` | 可省略，默认 0.02 s、60 s。周期 0.001 至 0.25 s，时限至少一周期且至多 3600 s，总周期数不超过 10 万。原生接口的限制更窄。 |

初始关节取 `home`，程序输出初始为低。每个周期读取上一帧与当前输入，一起提交下一帧。即使交换两个任务在文件里的顺序，也不会让接收方提前看到输出。读信号需要程序写入方或声明的输入。输入与输出合计至多 64 路，`RSQ_Hold` 留给原生暂停。调用标记和条件选择不耗时，其他动作至少占用一帧，延时向上取整。

| `op` | 必填字段 | 行为 |
| --- | --- | --- |
| `joint` | `to` | 轴名到绝对关节值的字典，按关节限速同步插值。未指定轴保持。 |
| `move` | `tool target speed` | 由当前位置求逆解，按关节插值。`speed` 是 TCP 平移速度上限。 |
| `line` | `tool target speed` | 工具直线插补。三维目标只限制位置，六维目标要求末端保持起始朝向。对照帧点和帧内插补轨迹，偏差上限为 0.5 mm 和 0.0005 rad。 |
| `set` | `signal value` | 写布尔电平。 |
| `wait` | `signal value timeout` | 等待指定电平，到期仍不满足则记录首错并停止。 |
| `guard` | `joint value tolerance` | 检查当前轴读数。未到位即停，原生站还会读取实际关节。 |
| `delay` | `seconds` | 保持至少所给秒数。 |
| `if` | `signal value then else` | 匹配电平时选 `then`，否则选 `else`。两个非空动作数组都做静态校验。 |
| `repeat` | `count steps` | 按整数次数展开。 |
| `call` | `name args` | 引用已加载的导出，`args` 必须逐一满足签名。 |

`target` 取世界系 `[x,y,z]` 或 `[x,y,z,rx,ry,rz]`，旋转顺序见装配说明。`speed` 为 1e-6 至 100 m/s。`delay` 和 `wait` 时长为 1e-6 至 3600 秒。嵌套深度至多 12，全程序展开预算 4096 个动作，包含条件的两个分支和重复、调用本身。原生站运行中能响应暂停、关节失配与输出失配。声明 `native_choice` 后，站内驱动在指定帧读取一次数字输入并锁存分支。需要连续收样或多次判断时使用 `control`。

## 定义一个可复用的能力

跨工程保存版本和自动复验用[本地能力库](skillshelf.md)。`certify` 默认用 MuJoCo，验证通过后看 `certified`。显式 `--backend kinematic` 仅检查逻辑，`certified=false`。即使控制程序中途停止，也会复核已经执行的轨迹，较早的接触故障保留在 `first_unmet`，后续控制错误另列。

下面的 JSON 可独立放在规划目录中的 `flash.json`。一次 `Flash` 调用由三个动作和两条独立检查组成。

```json
{
  "version": 1,
  "exports": {
    "Flash": {
      "params": {"channel": "id", "width": "positive"},
      "steps": [
        {"op":"set", "signal":"$channel", "value":true},
        {"op":"delay", "seconds":"$width"},
        {"op":"set", "signal":"$channel", "value":false}
      ],
      "checks": [
        {"kind":"pulse", "signal":"$channel", "count":1, "minimum":"$width"},
        {"kind":"signal", "signal":"$channel", "value":false}
      ]
    }
  }
}
```

1. 用 `rsq discover --kind assembly --module flash.json` 读取导出和文件指纹。多个相互依赖的文件在同一条命令中分别给 `--module`。发现阶段检查所有导出、依赖、参数类型、循环引用和未执行的分支。
2. 把 `{"path":"flash.json","sha256":"实际指纹"}` 加入规划的 `modules`。只读规划目录及其子目录内的 JSON 文件。文件限 1 MiB，至多 64 个导出，每个导出最多 32 个参数，动作和检查列表各 1 至 256 项。禁止覆盖内置动作。修改文件后需更新指纹并重测。
3. 在 `program` 的任务中加入 `{"op":"call","name":"Flash","args":{"channel":"Inspect","width":0.2}}`。参数类型为 `id`、`number`、`positive`、`count`、`bool` 或 `pose`。`$参数名` 必须占据整个值，不执行字符串表达式或任意代码。`count` 是 1 至 4096 的整数。位置坐标的分量也可分别引用数值参数。
4. 用 `rsq certify PLAN --block Inspect --out cases` 验证。可重复给 `--block`，每个输出单独屏蔽一次。正常用例必须全部通过，每个导出至少执行一次。查看 `certification.json` 的 `invocations` 以及 `positive/`、`negative-*/` 的实际帧和结果。

认证逐次检查调用。`outputs` 只计入同一任务、该次调用窗口内由写入产生的上升沿，含嵌套子调用。已经为高时再写高不计。`observed` 单列读取到的其他信号。每次调用都要产生输出，且其每个输出在屏蔽后仍须经过对应写入点，由同一调用对该信号的局部判据检出故障。并行任务代发、换分支后跳过原写入点、只有另一次调用报错都不足以通过。纯运动或纯观察模块需要单独的轨迹反例，`certify` 的信号故障试验无法证明这两类模块正确。
5. 若机构来自自动设计，把入选 `plan.json` 复制到设计目录外，仅改 `program` 和 `modules`。用 `rsq audit-design REQUEST SEARCH_DIR --control alternate.json --fingerprint HASH` 重新搜索并按原题复核新控制程序，查看 `control_duration`、`execution` 和 `independent`。`duration` 仍是原始入选程序的时长。为新程序建站后加 `--evidence ROOT` 复核两轮实测，旧程序的原生站不适用于新程序。

## 选择判据

| `kind` | 必填字段 | 从实测帧得到的量 |
| --- | --- | --- |
| `at` | `tool target tolerance` | 结束时 TCP 误差。六维目标同时检查位置距离与相对转角，两者各用同一数值上限，单位分别为米、弧度。 |
| `visits` | `tool targets tolerance` | 按序命中的帧时刻，各目标至少有一个独立帧。 |
| `axis` | `joint value tolerance` | 结束时的关节读数。 |
| `signal` | `signal value` | 结束时的布尔电平。 |
| `duration` | `maximum` | 首尾时差。 |
| `pulse` | `signal count minimum` | 要求起止为低、完整脉冲数匹配且每次高电平达到最短秒数。 |
| `interlock` | `signal tool target tolerance` | 至少一次高电平。从上升沿到下降沿前，按高电平帧及其后整个控制周期核对位置和可选朝向。 |

检查 `move`、`line` 和 `interlock` 时，按相邻帧的实测关节值做匀速插值。含转动的周期取偶数个子步，单步时间至多 10 ms，祖先转轴角度变化绝对值之和至多 0.02 rad，每个移动轴至多 5 mm。纯平移的工具沿直线匀速移动，只需核对两个端点。各采样点用关节速度和力臂求 TCP 瞬时速度。原生站只采集控制帧，帧内轨迹由关节值复算。离散检查仍可能漏过采样点之间的极小越界。

局部判据只读从本次 `enter` 到本次 `leave` 的帧。全程检查、模块检查和设计需求复核分开保留。判据只覆盖声明的约束，面对原题还要核对未表达的工艺条件。上述执行流程未计算负载、驱动扭矩、加速度或工艺材料的物理变化。
