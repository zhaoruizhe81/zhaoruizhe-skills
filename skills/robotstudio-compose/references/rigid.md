# P41 通用刚体、夹具与负载

[三指搬运工程](../examples/coupled/grasp.json)用三个相隔 120° 的指爪夹起一根 150 g 的圆柱，竖直提升 70 mm，再沿滑轨横移 80 mm，停在空中保持。工件有六个自由度，夹爪靠接触摩擦承重。低摩擦反例里夹具仍会到位，工件却留在原台面，因此验收同时检查工件位置和接触力。

## 运行与复验

从仓库根目录执行，依赖见 [平台环境](platform.md)。以下数值来自 MuJoCo 3.17.0。运行目录用新路径，复验时指向同一次运行的目录。若需要 `--report`，放在运行目录之外。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py coupled examples/coupled/grasp.json --out grasp-pass
python3 -B scripts/rsq.py audit-coupled examples/coupled/grasp.json grasp-pass
python3 -B -m unittest discover -s tests -p test_grasp.py -v
python3 -B -m unittest discover -s tests -p test_rigid.py -v
```

下列命令从同一工程生成两个只改一项的反例。每条 `coupled` 和 `audit-coupled` 预期退出 1，复验报告中 `reproduced=true` 表示原失败已重现。正例运行和复验均退出 0。

```sh
mkdir grasp-cases
PYTHONPATH=tests python3 -B - <<'PY'
from pathlib import Path
from test_grasp import variants
variants(Path('grasp-cases'))
PY
python3 -B scripts/rsq.py coupled grasp-cases/slip.json --out grasp-cases/slip
python3 -B scripts/rsq.py audit-coupled grasp-cases/slip.json grasp-cases/slip
python3 -B scripts/rsq.py coupled grasp-cases/forbidden.json --out grasp-cases/forbidden
python3 -B scripts/rsq.py audit-coupled grasp-cases/forbidden.json grasp-cases/forbidden
```

| 工况 | 观测与验收 |
| --- | --- |
| 原工程 | 1.32 s 共 1320 个物理步。圆柱中心从 `[0,0,0.16]` 到 `[0.0799813,0,0.2298960]`，末态位置误差 0.106 mm。末 70 ms 内升降轴反力约 −1.4715 N，各指轴反力在 −4 ± 0.2 N 内。 |
| `slip` 将 `physics.loads.Slug.friction` 从 0.8 降为 0.02 | 夹具位置判据通过，工件离目标 106.30 mm。首个失败为 `check` 中的 `kind=load`，末段指爪和升降轴的接触反力均为零。 |
| `forbidden` 从 `physics.allow` 移除 `["C","Slug"]` | 约 9.94 ms 时扫掠发现禁触，第 10 个物理步末也测到 `shape/C/0` 与 `load/Slug/0` 接触。停机帧保留实际力、穿深和作用点。 |

v3 控制周期为 10 ms，物理步为 1 ms。三指阻抗控制以 4.35 mm 为闭合参考，指垫接触后实际位移约为 1 mm。`wait` 读取 A 指实测位置开关 `AtGap`，随后保持 60 ms，再按两段 `line` 提升和横移。末段保持 230 ms，`kind=load` 检查工件中心到 `[0.08,0,0.23]` 的距离不超过 1 mm，因此水平位移至少 79 mm、提升至少 69 mm。`kind=force` 检查末 70 ms 每个物理采样。试验到持物结束，未包含松爪和放置动作。

排查时先看 `result.json` 的 `first_unmet` 和 `checks`，再用 `scans.json` 定位控制动作。`steps.jsonl` 的首行记录初态，后续每行的 `command` 使用步首传感器值，同一行的 `state` 是步末实测。扫掠命中时间可能早于对应的物理步末，`sweep.first_unmet.interval` 给出查到接触的时间区间。

## 在 Python 中直接施力

将 `scripts` 加到 `PYTHONPATH`。下例使用 [三指恒力试验](../examples/rigid/tripod.json)，圆柱初始位于三个指垫之间，下方留有落差。`physics` 与闭环工程使用同一格式。`efforts` 和 `steps` 只用于这组独立试验。

```python
from planning import load
from robotics.assembly import Assembly
from robotics.rigid import Plant

sample = load('examples/rigid/tripod.json')
a = Assembly(sample['assembly'])
plant = Plant(a, sample['obstacles'], sample['physics'])
state = plant.state()
for _ in range(sample['steps']):
    if state['failure']:
        break
    state = plant.step(sample['efforts'])
print(state['t'], state['loads']['Slug'], state['force'], state['failure'])
```

[恒力试验脚本](../examples/rigid/probe.py)把输入、实际编译的 MJCF、逐步测量和末态写入新目录中的 `input.json`、`model.xml`、`trace.jsonl`、`result.json`。每条命令最后一个参数为独立目录。

```sh
export PYTHONPATH=scripts
python3 -B examples/rigid/probe.py tripod rigid-hold
python3 -B examples/rigid/probe.py slip rigid-drop
python3 -B examples/rigid/probe.py bench rigid-bench
python3 -B examples/rigid/probe.py collision rigid-contact
python3 -B examples/rigid/probe.py overload rigid-overload
```

| 工况 | 预期退出码 | 实测 |
| --- | --- | --- |
| `tripod` | 0 | 三个独立滑轴各驱动一块固定指垫。0.4 s 提升 41.08 mm，末态各指法向力约 4 N，圆柱所受向上摩擦合力 1.480 N。 |
| `slip` | 1 | 仅将圆柱摩擦系数降至 0.02，圆柱脱离指垫，在 0.1565 s 撞到底部挡板。 |
| [bench](../examples/rigid/bench.json) | 0 | 摆臂、旋转探头和独立滑台同时运动，支架上有一个圆柱和一个组合箱体。两个自由工件均由支架承重。 |
| `collision` | 1 | 把挡块的世界 X 从 0.47 m 移至 0.33 m，滑台于 0.304 s 碰到挡块。 |
| `overload` | 1 | 将 `Turn` 的力矩上限从 3.5 降到 2 N·m，−2.4 N·m 请求在积分前被拦截，时钟停在 0。 |

## 配置约定

`Plant(a, obstacles, spec, *, transmissions=(), drives=None, transform=None)` 接受 [v3 Assembly](assembly.md)、障碍形体列表及 `physics` 字典。位姿为 `[x,y,z,rx,ry,rz]`，旋转顺序为 `Rz @ Ry @ Rx`。长度、角度、时间、质量使用 m、rad、s、kg。箱体尺寸为三轴全长，圆柱尺寸为半径和全高。

| `physics` 字段 | 含义 |
| --- | --- |
| `motors` | 唯一必填的顶层字段，键精确覆盖独立驱动名。每项必填双向上限 `limit`，可选关节黏性阻尼 `damping`、折算到关节的附加惯量 `armature`、干摩擦 `frictionloss`，三项默认 0。移动轴的力用 N，旋转轴的力矩用 N·m。 |
| `dt`、`gravity` | 默认 `0.001` 和 `[0,0,-9.81]`。步长范围 0.000001 至 0.01 s，重力为世界系向量。闭环控制周期须为物理步长的整数倍。 |
| `links` | 按连杆 ID 可选指定 `mass`、`friction`。省略质量时按 1000 kg/m³ 计算。多个形体以相同密度分配总质量，重叠体积重复计入，形体的局部偏移和方向参与质心及惯量计算。固定指垫或已安装工具的质量随上游关节运动。 |
| `loads` | 以负载 ID 为键，至多 64 个，每项必填 `mass`、初始世界 `pose`、相对负载坐标系的 `shapes`，可选 `friction`。允许 1 至 16 个箱体或圆柱组成一个自由刚体。负载从静止开始，重力、接触力和摩擦力决定运动。 |
| `obstacle_friction` | 可为 `obstacle/0` 等障碍设置系数，编号从 0 开始。各类表面的 `friction` 均默认 0.6。显式接触对和动态接触均取两侧较小值。填 0 时仅约束法向，正值须在当前引擎的 `mjMINMU`（本次为 `1e-5`）至 10 之间。低于下限的正值会在建模前报错，避免求解器自动抬高摩擦。 |
| `allow` | 默认空列表。最多 256 个明确的无序对，每项是两个不同刚体的连杆 ID、负载 ID 或 `obstacle/i`。固定指垫按指垫的连杆 ID 列出。许可只改变验收，仍求接触力。无通配、无父子安装穿入豁免。 |
| `max_penetration` | 许可对的穿深上限，默认 0.001 m，可设为 0 至 0.01 m。禁止对一旦测到接触即停。相同刚体内的形体及障碍彼此不参与碰撞。 |
| `transmission_tolerance` | 输出轴的绝对位置误差上限，默认 `1e-4`，范围 `1e-12` 至 `1e-3`，单位随输出轴为 rad 或 m。 |

`drives` 省略时全部活动轴都装电机。接入[传动拓扑](topology.md)时传 `drives=list(model.drives)` 和 `transmissions=model.ratios`，从动输出须排除在驱动列表外。齿轮、带轮与丝杠使用 MuJoCo 关节等式，按 `home` 换算相对坐标。每步用实测绝对位置重新计算 `q输出 − (ratio × q输入 + offset)`。闭链拓扑由 `coupled` 通过内部 `transform(xml)` 在编译前加入切边约束并检查闭合残差。单独传入生成树只描述该树。`plant.xml` 保存实际编译版本，`plant.model`、`plant.data` 用于读取引擎状态。

## 如何解读测量值

`state()` 返回独立的纯 Python 快照。`step(efforts)` 需要每个独立驱动的一条有限标量命令。积分仅写电机控制量，步末重新求解接触和位姿。`Plant` 检查初态和每个物理步末，`coupled` 另做跨步扫掠。直接恒力试验不覆盖两个离散时刻之间的短暂接触。

| 字段 | 解读 |
| --- | --- |
| `t`、`q`、`v` | 仿真秒数与按活动关节名索引的位置、速度。轴序按名称映射，支持分叉树和非零 `home`。 |
| `bias`、`effort` | 各轴广义偏置力与实测电机输出。从动轴的电机输出为 0。`bias` 包括重力和速度相关项，自由工件通过接触传力。 |
| `force` | 仅将接触约束力投影到各轴，排除传动、关节限位和干摩擦。正负号沿关节正方向，转轴读数是力矩。夹紧时三指沿正向运动，所以工件施加的反力为负。 |
| `tools`、`loads` | 工具和负载坐标系的六维世界位姿。组合负载的原点可与质心不同。 |
| `contacts` | 每接触点一项。`a,b` 对应 `geoms` 中的两个形体，`point` 为世界坐标。`force` 和 `friction` 是作用于 `b` 的世界系总力与切向力，作用于 `a` 时取负。`normal` 为法向力标量，另有 `mu`、`depth` 和 `allowed`。同一对可有多个点，合力须逐点按方向求和。 |
| `transmission_error`、`failure` | 每个传动输出的有符号残差，以及 `null` 或首个错误的 `code,reason,t` 和相关测量。后续调用保持停机。 |

行程允许 `1e-8` 的数值舍入，速度阈值为 `speed × (1 + 1e-6) + 1e-9`。行程、超速、电机、传动、禁触、穿深与摩擦锥异常分别记录 `limit`、`speed`、`effort`、`transmission`、`contact`、`penetration`、`friction`。MuJoCo 警告、时钟异常和求解异常分别为 `warning`、`clock`、`engine`。求解结果失去有限性时保留最后一个可读快照，故障时刻看 `failure.t`。

这些试验采用刚体、椭圆摩擦锥和有限刚度的接触约束，未校准实际材料、电机热限制、齿隙和夹具弹性。结果只对应所给模型、控制和运行环境。
