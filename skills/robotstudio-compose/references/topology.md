# P33 从连接图生成闭环机构和传动轨迹

[`topology`](../scripts/robotics/topology.py) 读取一份独立的连接图规格。输入描述刚体、安装端口、关节、驱动和约束。求解器生成装配树，在世界坐标系中联立各回路，再把合格的轨迹导出为可由[现有控制器](control.md)重放的 `version=3` 工程。长度用米，时间用秒，角度用弧度。旋转按[装配约定](assembly.md)采用 `Rz @ Ry @ Rx`。

## 运行和复验

从技能根目录执行。使用 Python 3.10+、NumPy 和规划依赖。后两条命令另外使用 MuJoCo。每次生成选用新目录，报告放在证据目录外。

```sh
export OPENBLAS_NUM_THREADS=1
P="${PYTHON:-python3}"
"$P" -B scripts/rsq.py topology examples/topology/fourbar.json --out out-fourbar
"$P" -B scripts/rsq.py audit-topology examples/topology/fourbar.json out-fourbar
"$P" -B scripts/rsq.py run out-fourbar/plan.json --backend mujoco --out out-fourbar-v3
"$P" -B scripts/rsq.py audit out-fourbar/plan.json out-fourbar-v3/project.zip --backend mujoco
```

在 `PYTHONPATH=scripts` 的 Python 进程中也可直接调用。

```python
from pathlib import Path
from robotics import topology

plan = Path('examples/topology/coupled.json')
out = Path('out-coupled')
result = topology.run(plan, out)
review = topology.audit(plan, out)
assert result['ok'] and review['reproduced'] and review['archived_replay']
assert review['max_closure_m'] <= review['tolerance']
```

| 样例 | 观察点 | 本轮结果 |
| --- | --- | --- |
| [倾斜安装的四杆](../examples/topology/fourbar.json) | 四个转轴，切开 `Pin`，指定连杆位于基线的哪一侧 | 41 帧，周期 0.025 s。帧间闭合上界 0.03955 mm、0.000131 rad |
| [双回路升降机构](../examples/topology/coupled.json) | 带传动、偏置曲柄滑块和空间定长拉杆共享滑台。`Slide` 反向声明 | 241 帧，周期 0.01 s。位置上界 0.00956 mm |
| [定量进给](../examples/topology/transmission.json) | 外啮合、交叉带和右旋丝杠串接。输入正转一圈后退半圈 | 241 帧，工作台从 10 mm 到上限 22 mm，再回到 16 mm |
| [两圈转动](../examples/topology/between.json) | 仅一段插补，端点和中点都重合，四分之一处张开 | 0.0625 s 处误差 0.1 m，`interpolation` |
| [短拉杆](../examples/topology/unreachable.json) | 两正交滑块间距离保持 0.25 m，X 方向到 0.26 m | 0.2 s 闭合失败，`closure` |

成功返回 `ok=true`，命令退出 0。几何或运动条件失败时返回 `ok=false`、`first_unmet` 和每轮 `attempts`，退出 1。失败目录保留诊断，复验重现失败时 `reproduced=true`，仍退出 1。字段错误、输入冲突、证据损坏或输出目录已存在时抛 `ValueError`，CLI 退出 2。

## 连接图规格

输入 `version` 固定为整数 `1`，`name` 为工程名。必填 `dt`、`bodies`、`connections`、`tools`、`drives`。可选 `base`、`transmissions`、`seed`、`branches`、`tolerance`、`refinements`。ID 匹配 `[A-Za-z][A-Za-z0-9_]{0,30}`。刚体在自身命名空间中查重，连接和工具共用另一命名空间。两者均忽略大小写查重，保留 `base`，引用按原拼写匹配。只接受有限数，拒绝重复键、多余字段和布尔值代替数字。

- `base` 是地架的世界位姿，默认六个零。`bodies` 将 1 至 44 个刚体 ID 映射到各自的局部实体数组。每个刚体含 1 至 16 个 v3 `box` 或 `cylinder`。`tools` 将 1 至 12 个工具名映射到 `{"link":"刚体ID","pose":[x,y,z,rx,ry,rz]}`，挂点也可为 `base`。
- `connections` 含 1 至 56 条边。每条边有 `id`、`kind`、`a`、`b`。两个端口必须属于不同刚体，每个端口形如 `{"body":"Arm","pose":[0.14,0,0,0,0,0]}`。省略 `pose` 表示刚体原点和原朝向。改变端口即可改变铰点、导轨方向或安装偏置。
- `revolute` 和 `prismatic` 另需端口坐标系中的单位 `axis`、严格递增的 `limits`、正 `speed`。限位是闭区间，分别以 rad 和 m 计，速度分别用 rad/s 和 m/s。活动关节共 1 至 12 个，含回路切口。`fixed` 仅有公共字段。生成树仍受原装配至多 32 个固定连接的限制。
- `point` 要求端口中心在三维世界重合，允许相对转动。`distance` 另需正数 `length`，约束两个中心的空间距离。这两类边只提供闭合约束。所有刚体必须能经 `fixed`、`revolute`、`prismatic` 连到 `base`。

记两端刚体的世界矩阵为 `Ta`、`Tb`，局部端口矩阵为 `A`、`B`。关节边的方程是 `Ta @ A @ M(q) = Tb @ B`。`M` 取绕轴旋转、沿轴移动或单位矩阵。反向遍历时交换端口并取 `M(-q)`，原始轴读数与行程符号保持不变。

建图时优先遍历驱动和传动引用的关节，再按声明顺序加入能连接两个连通分量的边。以 `base` 为根定向。每条非树边及其两端之间唯一的树路径形成一个基本回路，回路数为 `边数 - 刚体总数 + 1`，刚体总数包含地架。`topology.json` 记录带方向的树、回路和刚体到 v3 连杆的变换。图论回路数与独立标量约束数不同，例如平面内两点重合通常只贡献两个独立方向。

## 传动、驱动和分支

`transmissions` 是有向关系列表。输入必须为转轴。每条关系满足 `q_output = offset + ratio × q_input`，`offset` 用输出轴单位，默认 0。允许级联和分流。禁止传动成环、同一输出被重复指定、输出轴再作独立驱动或轴类型不符。各级限位按合成传动比折回源轴求交。

| `kind` | 参数 | 输出和传动比 |
| --- | --- | --- |
| `gear` | `teeth` 为输入、输出两个正整数齿数 | 转轴，外啮合为 `-N1/N2`，`internal=true` 时同向 |
| `belt` | `radii` 为两个正节圆半径 | 转轴，开口带为 `r1/r2`，`crossed=true` 时反向 |
| `screw` | `lead` 为每圈正导程，单位 m | 移动轴，右旋为 `lead/(2π)`，`left_hand=true` 时反向 |

每个 `drives` 键是一个独立驱动轴。值如 `{"law":"smooth","points":[[0,0.55],[1,1.15]]}`。关键点依次指定绝对秒数和关节读数，首时刻为 0，时刻严格递增、对齐原始 `dt`，各驱动总时长相同。相同位置的相邻关键点表示保持。转角连续计数，允许多圈运动。每段将时间归一到 `u ∈ [0,1]`，按下表的比例在两个读数间插值。

| `law` | 进度 | 单位区间峰值斜率 |
| --- | --- | --- |
| `linear` | `u` | 1 |
| `smooth` | `3u²−2u³` | 1.5 |
| `quintic` | `10u³−15u⁴+6u⁵` | 1.875 |
| `cosine` | `(1−cos(πu))/2` | π/2 |

`seed` 是未驱动、未被传动指定的独立被动轴初值字典，默认取行程内最靠近零的值。首帧以此求解，后续帧用上一点的隐式切向预测，再对堆叠的端口位置、旋转矩阵差和定长残差做有界最小二乘修正。保留切口关节变量及其限位。若多个装配分支都可行，应提供接近目标构型的初值。

`branches` 至多 12 项。每项的 `a`、`b`、`c` 均为端口，`normal` 为端口 `a` 坐标系内的单位向量，`side` 为整数 `1` 或 `-1`。要求世界系的 `side × normal · ((B−A) × (C−A))` 始终大于 `1e-12 m²`。例如四杆样例改用 `seed={"Elbow":-1.7,"Rocker":-2.1,"Pin":-0.88}` 并把 `side` 设为 `-1` 可走另一装配分支。只改符号会检出首帧分支不符。

## 复验覆盖到哪里

1. `dt` 允许 0.001 至 0.25 s。`tolerance` 默认 `1e-4`，范围 `1e-8` 至 `0.01`，分别用于位置（m）、相对转角（rad）和驱动轴时间律误差（相应轴单位）。`refinements` 默认为 5，可取 0 至 8。必要时全程周期折半，保持总时长和关键点时刻。周期下限和 v3 的 4096 动作预算同时生效。保留每轮首错，未获证实的结果不导出程序。
2. `plan.json` 用求解后的第一帧作为 `home`，每周期发出一条同步 `joint` 动作，附终点轴值、工具途经点、终点位姿和时长检查。`trace.json.axes` 是原图全部轴，`v3_axes` 只含树上的活动轴，二者顺序也可能不同。切口坐标随原图轨迹保存，不在树上重复安装同一刚体。
3. [复验器](../scripts/robotics/topology_verify.py) 执行 v3 控制器，核对真实输出的时刻和轴读数，再从树的正解重建每个刚体和工具的世界位姿。按原图端口分别计算闭合位置和相对角误差，核对切口限位、速度、传动比例及分支符号。各轴在每个周期内按关节值匀速插补，线性传动残差和行程极值可由端点界定。独立驱动和其传动输出另验理想时间律的峰值速度。
4. 对每条关节插值段，以归一时间沿树累计角速率绝对值之和 `Ω`。固定偏置长度 `L` 对端点加速度上界贡献 `Ω²L`，移动轴另加 `2Ω|Δq|`。长度为 `h` 的子区间上，曲线偏离端点连线至多为 `sup‖p''‖ h²/8`。定长约束还计算相对位置弦到原点的最短距离。旋转使用 `‖Ra−Rb‖F/√2 = 2sin(θ/2)` 换算误差界。驱动跟踪误差用各段时间律二阶导数上界计算。
5. 被动雅可比需满列秩，最小奇异值须大于 `1e-5`。初始检查各基本回路的独立贡献，帧点也检查额外驱动是否增加约束秩。子区间使用混合导数界限制雅可比变化，并以相对速度界限制有向面积变化。每段先检查中点，再按需要二分至多 8 层。若仍缺少闭合、秩或分支余量，则缩短控制周期或以 `unproven` 失败。`max_sampled_m`、`max_sampled_rad` 是采样峰值，`max_closure_m`、`max_closure_rad` 是计入帧间偏差后的上界。
6. `source.json` 原样保存输入字节，`result.json` 保存结论，`manifest.json` 记录文件指纹。`audit-topology` 用外部原始规格重建图与轨迹，逐字节比对完整文件集，再重读归档的控制程序和关节记录复算世界轨迹与帧间界。修改规划空白、重写轨迹后同时更新清单、增删证据文件均会被检出。字节复现宜使用相同数值环境。

这里验证给定初值附近、被动轴可由独立驱动局部确定的刚体机构。数值求解未收敛、冗余约束、奇异点和保守界过宽都可能使可装配机构落选。未穷举全部装配分支。误差界针对给定的分段线性轴轨迹，浮点运算未做严格区间舍入。轮齿、带和丝杠使用理想传动比，中心距、啮合形状、滑移、弹性、间隙、载荷和驱动力未求解。`point` 和 `distance` 只增加约束，实体碰撞需要另行建模。

拓扑结果的 `delivered`、`verified_contacts` 均为 `false`。独立的 v3 MuJoCo 复验检查所导出的树形装配与实体接触，闭环由预计算同步关节轨迹维持。修改控制程序或周期后，原拓扑证据随即失效。专项用 `"$P" -B -m unittest discover -s tests -p test_topology.py -v` 运行，覆盖[手算、分支、退化、传动、帧间反例和篡改](../tests/test_topology.py)。
