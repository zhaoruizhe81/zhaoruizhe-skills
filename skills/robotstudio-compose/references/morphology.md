# 从工具运动目标合成机械拓扑

`morphology` 接受两种需求。P40 `version=1` 给定一根输入轴的运动，搜索安装树和齿轮、带轮、丝杠传动。P49 `version=2` 给定工具轨迹和杆件资源，搜索平面关节图、输出挂点、闭合回路、驱动位置及各轴输入曲线。两者均导出完整的 [topology v1 原稿](topology.md) 和可由[统一执行器](workcell.md)运行的 v3 规划。外层动力学工程使用 `version=4`。

## 生成、复算和运行

在技能根目录使用安装了 [平台依赖](../requirements-platform.txt) 的 Python 3.10+。各次 `--out` 使用新目录，`--report` 放在证据目录外。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
P="${PYTHON:-python3}"
"$P" -B scripts/rsq.py morphology examples/morphology/branch.json --out out-branch
"$P" -B scripts/rsq.py audit-morphology examples/morphology/branch.json out-branch
"$P" -B scripts/rsq.py topology out-branch/topology.json --out out-motion
"$P" -B scripts/rsq.py audit-topology out-branch/topology.json out-motion
"$P" -B scripts/rsq.py execute out-branch/plan.json --action run --backend mujoco --out out-v3
"$P" -B scripts/rsq.py execute out-branch/plan.json --action audit --backend mujoco --project out-v3/project.zip
```

`out-branch/topology.json` 可直接作为 `topology` 输入。`out-motion/topology.json` 是求解后的图索引。两次生成的 `plan.json` 应逐字节相同。Python 使用 `robotics.morphology.run(plan, out)` 和 `audit(plan, directory)`，路径参数为 `Path`。

| 需求 | 本轮结果 |
| --- | --- |
| [旋转升降](../examples/morphology/branch.json) | 145 条记录中包含 2 个通过初筛的部分结构、141 条淘汰记录和 2 套合格机构。`J1` 装在机架上，`J2` 装在 `J1` 上。两轴均从 `Motor` 取力，分别反转四分之一圈和升高 10 mm 后返回。 |
| [两级进给](../examples/morphology/cascade.json) | 输入转半圈，工具须进给 5 mm。可用丝杠导程为 20 mm，搜索插入中间转轴，先减速一半再进给。增加 10 mm 导程的丝杠会选中少一根轴的方案。 |
| [摆臂遇阻](../examples/morphology/blocked.json) | 两端目标和拓扑运动通过，固定挡块在 0.0875 s 与摆臂发生穿入。生成和复验均退出 1，保留接触对象、时间和深度。 |

## P40 单输入传动需求

米、秒、弧度为基本单位。标识符遵循 [topology](topology.md) 的规则，工具名忽略大小写查重，保留 `base`、`Motor`、`J1` 至 `J8`、`Fixtures`。表内前六行均为必填项。

| 字段 | 取值和含义 |
| --- | --- |
| `version`、`name` | 整数 `1` 和工程名。 |
| `motor` | 输入转轴 `Motor` 的世界坐标 `[x,y,z]`，轴沿正 Z。电机、轴承和工具目标的各坐标分量限 ±100 m。 |
| `dt`、`drive` | `dt` 为 0.001 至 0.25 s。`drive` 沿用拓扑驱动的 `law` 和 `points`。时刻严格递增、对齐 `dt`，从 `[0,0]` 出发，至少有一次转角绝对值达到 `1e-6`。允许 2 至 33 个点、最多 128 个原始周期、总时长至多 4 s。 |
| `targets` | 按生成顺序给出 1 至 4 个 `{tool, poses}`。每个输入关键点对应一个世界目标 `[x,y,z,yaw]`。偏航连续计圈，正反转一整圈是两种目标。每个工具至少有一点相对首点的位置或偏航变化超过对应容差的两倍。 |
| `catalog` | `gears` 为齿数对，`belts` 为节圆半径对，均按输入、输出排序。`screws` 为每圈导程数组。三类均可省略，各最多 8 项，同类参数不得重复。齿数为 1 至 100 万的整数，半径至少 `1e-6`，单级转动比绝对值 0.1 至 10，导程 0.0001 至 1 m。空对象只试共用电机轴。 |
| `resources` | 必填 `joints`、`angular`、`linear`。活动轴数上限 1 至 9，含输入和中间轴。转速和移速上限各为 `1e-6` 至 100，分别用 rad/s、m/s。其余限制见下文。 |
| `bearings` | 最多 4 个中间轴候选安装点。每点至多占用一次，每次扩展可插入一根固定在机架的中间转轴。默认无中间轴。 |
| `tolerance`、`yaw_tolerance` | 位置容差默认 0.0001 m，偏航容差默认 0.001 rad。两者下限 `1e-8`，上限分别 0.1 和 0.5。 |
| `margin` | 选填 `angular` 和 `linear`，分别是每个转轴、移动轴**每端**的限位余量，范围 0 至 100，默认均为 0。 |
| `section`、`obstacles` | 轴座及杆件方截面边长默认 0.008 m，范围 0.001 至 0.2 m。最多 16 个 v3 箱体或圆柱障碍，尺寸分量 `1e-6` 至 100 m，随原稿写成固定刚体 `Fixtures`。 |
| `budget` | 最多考察 1 至 512 条扩展记录，默认 128。通过初筛的部分结构和失败记录也占预算。 |

`resources.depth` 限制从 `base` 到任一活动轴经过的关节数。`children` 限制同一父体的活动子轴数，包含机架上的分支。两者各取 1 至 9。`sweep` 和 `stroke` 分别限制单个转轴和移动轴最大的限位跨度。`reach` 限制活动父体到子轴零位、工具到所附刚体原点的最大安装距离，默认及上限 100 m。`volume` 限制运动实体的体积之和，同一刚体内的重叠部分重复计入，机架障碍不计。行程、转角、安装距离和体积上限均可取零。

`margin` 只扩展机械限位，驱动关键点、工具目标及速度上限不变。例如滑台行程为 0 至 10 mm，`linear` 余量 1 mm 会给出 −1 至 11 mm，计入 `stroke` 的是 12 mm。`angular` 余量 0.05 rad 会让半圈输入占用 `π + 0.1` rad 的 `sweep`。给出的余量不保证伺服跟踪通过，仍需实测。

## 机构生成和验收

[搜索器](../scripts/robotics/morphology_search.py)按 `targets` 顺序广度优先展开。每次可把工具刚性装到已有活动体、增加一个从动关节，或在可用轴承处先增加中间轴再增加从动关节。每个新关节的父体可选 `base` 或先前的活动体。传动输入独立选择已有转轴。逐项尝试齿轮内外啮合、带轮开口或交叉、丝杠左右旋及清单内的参数。传动比与符号沿输入链相乘。

将目标变到候选父体坐标系，用首点确定安装零位。移动轴用其余点相对首点的位移与给定行程拟合三维方向，取绝对值最大的分量为正以区分旋向。转轴都平行于 Z，在 XY 平面用 `p(t) − p(0) = (exp(iq) − 1) × (p(0) − c)` 最小二乘求轴心 `c`。所有转角都接近整圈时取首点为轴心。先核对资源、时间律峰速和新增工具的关键点误差。后续扩展不会修正已确定的目标或减少已用资源，因此剪去不合格的部分结构。

[验收器](../scripts/robotics/morphology.py)将完整候选写成独立原稿，实际运行 `topology.run`。驱动插补误差上限 0.001 rad，最多加密三轮。接着重新执行 v3 控制器和 [MuJoCo 接触复验](assembly-mj.md)，按轴名核对所有控制帧，额外淘汰首帧相邻刚体穿入。`measurements.json` 按原题指定时刻读工具世界位姿，以初始偏航和安装链各转轴实测角恢复整圈数。位置和偏航误差各加上引擎与控制帧工具位姿的全程对应峰值偏差后，与原题容差比较。

`search.json` 中 `candidates` 保留原稿、资源量、父记录、已分配工具数和首错。`prefix` 表示还需继续扩展。进入求解的完整候选另存 `motion`，进入接触复验的另存 `engine` 摘要和指纹。只有全部通过的候选进入 `ranking`，依次最小化活动轴数、运动实体总体积、按容差归一化的最坏工具误差和生成序号。`selected` 是从零开始的记录下标。`complete=true` 只表示本次离散范围按给定工具顺序走完。顺序、安装点、几何拟合方式和有限预算都会限制覆盖。

成功返回 `ok=true`、`status=selected`，退出 0。`delivered=false` 表示搜索阶段尚未交付工程。预算耗尽且没有合格方案时报告 `budget_exhausted`，搜索完仍无解时报告 `no_solution`，两种情况均退出 1，只留下 `source.json`、`search.json`、`result.json` 和 `manifest.json`。`audit-morphology` 从外部需求原始字节重新搜索、复跑所有入围候选并重排名次，逐字节核对整个文件集。若复验准确重现原先的无解记录，则 `reproduced=true` 且仍退出 1。格式错误、目录冲突、缺少依赖或证据变化退出 2。为复现浮点结果，请使用相同的数值环境。

## 单电机闭环样例

[generated.json](../examples/coupled/generated.json) 在 `version=4` 的 `morphology` 字段内嵌完整需求。`coupled` 先搜索并编译入选拓扑，再把传动约束交给刚体模型。伺服只向 `Motor` 施加扭矩。`J1`、`J2` 的运动由物理积分产生。控制周期 10 ms，物理步 1 ms。半秒转过半圈，保持 0.1 s，再按相同节拍返回。

```sh
"$P" -B scripts/rsq.py coupled examples/coupled/generated.json --out out-generated
"$P" -B scripts/rsq.py audit-coupled examples/coupled/generated.json out-generated
"$P" -B scripts/rsq.py execute examples/coupled/generated.json --action run --backend mujoco --out out-unified
"$P" -B scripts/rsq.py execute examples/coupled/generated.json --action audit --backend mujoco --project out-unified
"$P" -B -m unittest discover -s tests -p 'test_morphology*.py' -v
```

两组入口生成的文件逐字节一致。v4 的 `--project` 指向闭环证据目录。验收通过时统一入口报告 `status=verified`、`delivered=false`。本轮 1,200 个物理步通过三项跟踪、两项途经和一项终点检查。`steps.jsonl` 中可逐步核对 `J1 ≈ −Motor/2` 和 `J2 ≈ 0.02 × Motor/(2π)`。电机峰值扭矩约 0.222 N·m，两根从动轴的主动输出为 0。`Lift` 在 0.461 s 到达升高 10 mm 的目标容差内，1.061 s 回到初始位置容差内。

本轮实测 `J2` 位移约为 −0.0103 至 10.0103 mm，回程和去程均用到限位余量。[专项测试](../tests/test_morphology.py)还做了扭矩不足对照。只把 `physics.motors.Motor.limit` 降为 0.0001 N·m，搜索和 v3 控制重放仍通过，`J1` 和 `J2` 的峰值跟踪误差分别升至 1.566 rad 和 9.967 mm，两个工具均未到达中间目标，v4 判定失败。

v1 的目标只约束给出的关键时刻，接触检查覆盖所生成的运动。父体支臂在子轴安装处预留间隙。齿轮、带和丝杠按理想传动处理。例如 [mesh.json](../examples/morphology/mesh.json) 从两种齿数组合中选出 20/40 齿外啮合，两个同向转轴均装在 `base`，拟合中心距 90 mm。`morphology` 不验证齿形、实际啮合、走带、强度或制造公差。

## P49 从轨迹生成平面关节图

可以从 [inferred.json](../examples/morphology/inferred.json) 开始。它给出两处机架点、工具的三个位置和两种杆长，未指定活动铰点、连接顺序、驱动轴或关节角。两圆相交产生 4 个候选活动铰点，8 对端点可安装杆件。搜索检查了 70 种四杆组合、12 种工具挂法和 120 组驱动位置，其中 6 张图共 12 套安装方案通过。仅加入 [reroute.json](../examples/morphology/reroute.json) 中的挡块，6 套在装配零位穿入，入选方案改用另一组铰点。`search.json` 的 `space` 给出所有点、交圆依据、可用点对和工具挂点编号。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
P="${PYTHON:-python3}"
E=examples/morphology
"$P" -B scripts/rsq.py morphology "$E/hybrid.json" --out out-hybrid
"$P" -B scripts/rsq.py audit-morphology "$E/hybrid.json" out-hybrid
"$P" -B scripts/rsq.py topology out-hybrid/topology.json --out out-motion-hybrid
"$P" -B scripts/rsq.py audit-topology out-hybrid/topology.json out-motion-hybrid
"$P" -B scripts/rsq.py coupled "$E/hybrid-v4.json" --out out-physical-hybrid
"$P" -B scripts/rsq.py audit-coupled "$E/hybrid-v4.json" out-physical-hybrid
cmp out-hybrid/plan.json out-motion-hybrid/plan.json
cmp out-hybrid/plan.json out-physical-hybrid/plan.json
"$P" -B -m unittest discover -s tests -p 'test_topology_search*.py' -v
"$P" -B -m unittest discover -s tests -p 'test_morphology*.py' -v
```

### 需求字段

| 字段 | 约束 |
| --- | --- |
| `version`、`name`、`dt`、`times` | 版本为整数 `2`。工程名遵循拓扑 ID 规则。周期 0.001 到 0.25 秒，2 到 33 个关键时刻，从零开始、递增且对齐周期，总长不超过 4 秒和 256 个原始周期。 |
| `anchors`、`sites` | `anchors` 必填，给 1 到 6 个机架铰点 `[x,y]`。`sites` 可给至多 10 个零位活动铰点。坐标分量限 ±100 m。工具首点的 XY 自动加入点集，允许多个工具使用同一活动点。 |
| `targets` | 必填 1 到 4 个 `{tool, poses}`。每个工具在每个时刻给出 `[x,y,z]` 或 `[x,y,z,yaw]`，同一工具维度一致。三个数只验位置，四个数另验连续偏航。Z 是随杆安装的测量点高度。工具名保留 v1 的限制，活动关节编号保留到 `J12`。 |
| `catalog.lengths` | 必填 1 到 24 种不重复的杆长，范围 0.001 到 100 m。同一尺寸可多次使用。任意两点的零位距离与目录值相差至多 `1e-9` m 即可候选，排除两端均在机架的杆。 |
| `catalog.intersections` | 可选至多 4 个不重复的半径对 `[r,s]`，半径均取自目录。以每对机架点、工具初始点为圆心求交，两个方向都尝试，距已有点不超过 `1e-9` m 时合并。只构造一轮。 |
| `resources` | 必填 `joints`、`drives`、`cycles`、`angular`。关节总数上限 1 到 12，含切口。`drives` 为 1 到 4 内的整数上下界，`cycles` 为 0 到 3 内的整数上下界。转速上限 `1e-6` 到 100 rad/s。 |
| `resources` 可选项 | `moving_drives` 限制安装在活动杆上的电机数，默认 4。`serial` 要求至少一个工具的路径经过回路且含指定数量的非回路关节，默认 0，两项均为 0 到 4 的整数。`reach` 限单杆长度，默认 100 m。`sweep` 限单轴含余量的总转角，默认 100 rad。`volume` 限全部运动杆件体积，默认 `1e6` m³。 |
| 其余选项 | `law` 沿用拓扑的四种时间律，默认 `smooth`。`margin.angular` 缺省按每端 0.05 rad 设计，显式空 `margin` 表示零余量。`closure_tolerance` 默认 `0.0005`，允许 `1e-8` 到 `0.01`，同时用于拓扑帧间误差和实体闭合。`section`、`obstacles`、`tolerance`、`yaw_tolerance` 沿用 v1。`budget` 默认 256，允许 1 到 2048。 |

### 选图、反解和驱动选择

1. [图生成器](../scripts/robotics/topology_search.py)按杆数和点对组合顺序枚举子图。每根杆生成一个刚体。机架点上每根杆各有一根转轴。一个活动铰点上若有 `k` 根杆，按杆序取第一根作参考，形成 `k−1` 个相对转轴。剔除未连接到机架的部分、缺工具和无工具的悬空末端。每个固定点到目标的最短杆长总和给出可达半径上界。
2. 对连通图，记杆数为 `B`、转轴数为 `J`，独立回路数为 `C = J − B`。平面内每条回路要求两个位置分量闭合，约束独立时自由度为 `D = B − 2C`，因此需要 `D + 3C` 根转轴。搜索先按资源缩小杆数范围，再核对实际图的回路、自由度和约束秩。图记录、挂载记录和每一组驱动都消耗预算。
3. 以各杆相对零位的绝对转角为未知数，沿带符号的路径累加旋转后的杆向量。非树杆贡献闭合方程，工具贡献 XY 和可选偏航方程。每个时刻从上一解开始做最小二乘迭代，距离按最长杆归一化。剔除局部目标不足以确定姿态、零位回路退化、相邻关键点杆角变化达到 π、全程关键点行程小于 `1e-6` rad 的关节等情况。回路在弦杆端部有非共线相邻杆时，取初始有向面积绝对值最大的可用组合约束装配分支。
4. 从 `J` 根轴中枚举 `D` 根电机。各关键点把闭合雅可比与电机相对转角行堆叠，最小奇异值的全程关键点最小值为 `actuation_margin`，须超过 `1e-5`。按真实生成树与基本回路的并集识别混联路径。`joint_samples` 记录反解结果，只有选定电机的曲线输入正向求解。其余关节从零位开始按 [topology](topology.md) 的端口约束独立求解，再检查帧间误差、分支、秩、控制重放、接触和原题位姿。
5. 合格候选依次按关节总数、杆件总体积、移动电机数、驱动秩余量降序、最大归一化目标误差、生成顺序排名。`search.json` 的 `parent` 从电机选择回溯到工具安装和原始点对集合。入选档案增加 `graph.json` 和 `kinematics.json`，分别与独立 `topology` 运行的图索引和运动轨迹对应。`audit-morphology` 连同失败记录和排名逐字节重算。

### 实测和反例

v4 使用 `morphology` 作为来源时，`physics.motors` 须恰好覆盖入选驱动。换题或改资源后先重新选型，再核对电机名。文件引用还要同步更新原稿 SHA-256。只有被选中的电机接受伺服输出。每个切口转轴由两个共轴点约束闭合，物理积分后用两侧刚体位姿恢复切口角，检查限位、速度、闭合和分支。`steps.jsonl` 保存实测 `closures`、带环时的 `closure_sigma_min`，以及关键时刻的 `target_samples`。`result.json` 的 `targets` 汇总原题样本数、误差峰值及实测被动雅可比的最小奇异值。零环的 `minimum_sigma` 为空。没有偏航要求的目标，其 `yaw_error` 为空。

| 实测入口 | 结构和结果 |
| --- | --- |
| [serial-v4.json](../examples/morphology/serial-v4.json) | 双轴串联，两工具。500 步，6 个定时样本，位置峰值 0.0371 mm。 |
| [parallel-v4.json](../examples/morphology/parallel-v4.json) | 两个机架驱动协同控制一个五杆回路。950 步，5 个样本，位置峰值 0.0538 mm。 |
| [hybrid-v4.json](../examples/morphology/hybrid-v4.json) | 7 张图、4 次挂载、28 组驱动中有 3 套可行。两回路共享 `J2`，切口 `J5`、`J8`，串接腕轴 `J7`。1,500 步，7 个样本，位置峰值 0.0395 mm，偏航峰值 0.000502 rad。 |
| [triple-v4.json](../examples/morphology/triple-v4.json) | 两个四杆回路与一个双输入五杆回路共用连杆，再串接腕轴。12 根轴中检查 220 组驱动，3 组通过。`J1`、`J2`、`J12` 出力，6 根树轴被动，3 个切口独立观测。1,580 步，两工具 14 个样本，位置峰值 0.0388 mm，实测被动最小奇异值约 0.0285。 |
| [stalled-v4.json](../examples/morphology/stalled-v4.json) | 只把双环例 `J2` 的力矩上限降到 `1e-5` N·m。选型与规划字节相同，0.4 秒时腕部误差 57.60 mm，偏航误差 0.294 rad。以 `target` 停机，保留初态和 400 个物理步。 |

以下三个反例使用 `morphology` 与 `audit-morphology`。和上面的失速试验一样，生成与复验都应退出 1，复验报告还须有 `reproduced=true`。

| 反例 | 失败证据 |
| --- | --- |
| [workspace.json](../examples/morphology/workspace.json) | 0.4 秒要求工具距机架点 0 达 227.702 mm。`Bar1 + Bar3` 最多伸到 225 mm，位置容差为 0.1 mm，`workspace`。 |
| [dependent.json](../examples/morphology/dependent.json) | 仅允许机架电机时，两输入受同一四杆约束，`dependent_drives`。把 `moving_drives` 从 0 放宽为 1 后，新增两组可行驱动。 |
| [obstructed.json](../examples/morphology/obstructed.json) | 两种挂法的运动学均通过，0.13 秒均发生 `shape/Fixtures/0` 与 `shape/J1/0` 穿入，`contact`。移去挡块后两者通过。 |

**适用边界**　v2 搜索离散零位的平面二端杆、同向转轴和理想销接。杆件为分层方截面实体，未建销轴、轴承、电机壳体和层间连接实体。每处多杆铰点采用固定的参考杆约定。局部迭代、有限位姿集、安装顺序及预算会限制覆盖。`complete=true` 只说明已遍历本次离散空间。`workspace` 可给出具体几何上界，普通 `no_solution` 也可能源于分支、秩门槛或迭代未收敛。控制帧之间的运动由选定时间律和闭环决定，工具目标只约束题面给定时刻。动力学验收针对所选方案的一次运行，失败后不会自动重排其他候选。若直接把导出的 `topology.json` 当作 v4 来源，原始工具目标不在该图中，应另给外层验收条款。
