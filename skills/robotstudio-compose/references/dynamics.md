# P32 双指夹持动力学试验

[主例](../examples/dynamics/transfer.json)用两块平行指垫从侧面夹住 0.22 kg 的方块，抬起、水平搬运、转腕 0.45 rad，放到高出 20 mm 的台面后松爪并撤回。物料始终保留六个自由度。指垫和台面上的法向力、摩擦力及重力共同决定物料轨迹。

## 运行和复验

从仓库根目录运行。沿用平台的 NumPy 和 MuJoCo 环境，本次验证版本为 MuJoCo 3.17.0。输出目录须为新目录，`--report` 如需使用，写在证据目录外。

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B scripts/rsq.py dynamics examples/dynamics/transfer.json --out transfer-run
python3 -B scripts/rsq.py audit-dynamics examples/dynamics/transfer.json transfer-run
python3 -B -m unittest discover -s tests -p test_dynamics.py -v
```

Python 调用时将 `scripts` 加到 `PYTHONPATH`，并为本轮另选新目录。

```python
from pathlib import Path
from robotics import dynamics

plan = Path('examples/dynamics/transfer.json')
out = Path('transfer-python')
result = dynamics.run(plan, out)
proof = dynamics.audit(plan, out)
assert proof == dict(result, reproduced=True)
print(result['ok'], result['status'], result['first_unmet'])
```

成功试验返回 `ok=true, status=passed`，命令退出 0。某项判据失败仍保留完整记录，返回 `ok=false, status=failed`，退出 1。复验成功重现原结果时另有 `reproduced=true`，原失败案例仍退出 1。输入非法、证据变化或引擎异常时命令退出 2。

| 单变量对照 | 变化 | 本次运行与复验结果 |
| --- | --- | --- |
| [transfer](../examples/dynamics/transfer.json) | 指垫摩擦系数 0.8，每指上限 5 N | 通过。物料重 2.1582 N，平移时双指平均向上摩擦力 2.1629 N，松爪后目标台向上支撑 2.1582 N。 |
| [low-friction](../examples/dynamics/low-friction.json) | 指垫摩擦系数降到 0.02 | 0.409 s 首次检出单指法向力不足，物料留在源台。 |
| [weak-drive](../examples/dynamics/weak-drive.json) | 每指限力降到 0.5 N | 0.375 s 首次检出单指法向力不足，物料留在源台。 |
| [overload](../examples/dynamics/overload.json) | 物料加重到 1.5 kg | 0.397 s 首次检出单指法向力不足，物料留在源台。 |
| [no-support](../examples/dynamics/no-support.json) | 移除目标台 | 抬升、横移和释放通过。静置阶段无支撑，物料竖直加速度约 −9.81 m/s²。 |

这些案例共用关节参考曲线。主例共 2600 个积分步。以较高端点为基准，横移期间物料中心的最小提升高度为 99.50 mm。夹持期间物料中心与腕部 `Grip` 的最大相对偏移约 0.142 mm。数值来自这组模型和参数。

## 修改试验

独立规划 `version` 固定为整数 1，`name` 沿用 v3 标识符规则。JSON 上限 64 KiB，拒绝重复字段、未知字段和非有限数。长度、质量、角度、时间分别用 m、kg、rad、s。尺寸均为盒体局部 XYZ 全长，位姿为世界系中心 `[x,y,z,yaw]`。偏航绕世界 +Z，腕部直接在两个角值间插值。

| 必填字段 | 含义 |
| --- | --- |
| `gravity` | 沿世界 −Z 的重力加速度大小，0.1 至 30 m/s²。 |
| `part` | `mass`、`size`、`start`、`goal`。初始速度为零，起点和终点的水平距离须大于 `position` 和 `max_slip` 较大者的四倍。 |
| `gripper` | 每指的 `mass`、`size`、`stroke` 和与物料的 `friction`，以及两指完全打开时的内侧间距 `gap`。两指沿腕部局部 ±Y 相向运动。指垫高度小于物料高度，开口大于物料宽度。单指行程不足会导致试验失抓。 |
| `supports` | `source` 与 `target` 各自指定 `size`、`pose`、`friction`，或设为 `null` 移除该台面。没有隐含地面。台面顶高为 `pose[2] + size[2]/2`，正常放置时另加物料半高得到中心高度。 |

`assembly`、`control`、`checks` 可省略或局部覆盖。四项数组依次对应 `X,Y,Z,Yaw`，五项数组的第五项同时用于两个独立指轴。移动轴用 N、m/s，腕轴用 N·m、rad/s。完整默认值和取值范围见[参数与装配实现](../scripts/robotics/dynamics_model.py)。

| 选项 | 设置与默认值 |
| --- | --- |
| `assembly` | 四个滑台或腕部等效盒的公共尺寸 `size=[0.09,0.13,0.02]`、各自质量 `masses=[0.5,0.4,0.6,0.24]`、四轴行程 `limits` 与限速 `speeds=[1.2,1.2,1,4,0.5]`。起终位姿和搬运高度须在行程内。 |
| `control.dt` | 默认 0.001，可设 0.00025 至 0.001。各段时间为步长的整数倍，合计至多 6000 步。 |
| `control.seconds` | 依次为 `settle=0.1`、`close=0.18`、`grip=0.08`、`lift=0.42`、`carry=0.7`、`lower=0.42`、`open=0.16`、`retreat=0.36`、`rest=0.18`。 |
| `control.lift`、`control.release_gap` | 搬运高度为较高端点的中心高度加 `lift`，默认加 0.1。松爪前腕部参考高度为目标中心高度加 `release_gap`，默认加 0.004。 |
| `control.kp`、`control.kd`、`control.limit` | 位置增益 `[3500,3000,4500,3.5,800]`，速度增益 `[150,120,130,0.1,19]`，双向电机输出上限 `[45,40,35,1,5]`。 |
| `checks` | 最小提升高度 `min_lift=0.06`、每指最小法向力 `min_normal=0.25`、中心偏移上限 `max_slip=0.004`、位置误差 `position=0.003`、姿态误差 `angle=0.04`、静置线速度和角速度上限 `linear_speed=0.005`、`angular_speed=0.03`。 |

## 受力与判据

六个单位传动比电机跟踪五次插值的关节位置与速度。控制量为 `kp × 位置误差 + kd × 速度误差`，Z 轴另加空载升降部件的重力前馈。每个电机都受 MJCF `forcerange` 限制。仿真只写 `ctrl`，既不回填关节位置或速度，也不向物料施加额外力。物料使用 `freejoint`，不含吸附、焊接、跟随约束或指向物料的执行器。盒体质量和尺寸决定惯量，接触采用椭圆摩擦锥和两个切向摩擦分量，系数为零时仅保留法向约束。

[独立判据](../scripts/robotics/dynamics_checks.py)逐步读取状态和力，任何一步不满足相应要求都会留下失败记录。

- 核对电机实际输出与限幅指令、关节行程和速度、意外碰撞、接触穿深与摩擦锥。关节软限位容差为 0.0001 m 或 rad，物料接触穿深上限为 0.001 m。逐步核对 `m·(vₖ₊₁−vₖ)/dt = ΣF接触 + m·g` 和半隐式欧拉位置更新，前者允许 `max(1e-5 N, 1e-5 × 重量)` 的残差。
- `settle` 后半段和 `rest` 全段分别要求源台、目标台独自支撑物料。向上法向分力与重量相差至多 20%，同时检查三维位置、完整相对转角、线速度和角速度。
- 从 `grip` 到 `lower` 两指持续接触并达到法向力门槛。检查物料中心相对 `Grip` 的三维偏移和相对转角。横移全程须达到提升高度，脱离两个支撑，双指向上摩擦力每步至少为重量的一半，整段均值与重量相差至多 5%。还检查实际横移距离、到达位置和松爪高度。
- `retreat`、`rest` 要求两指均已离开物料，单指闭合位移不超过行程的 10%。静置时另查腕部撤回高度。

## 证据与适用范围

`plan.json` 保留输入原始字节，`resolved.json` 展开参数、轴序和各段步数。`assembly.json` 可直接传给 [v3 Assembly](assembly.md)，拓扑为 `X → Y → Z → Yaw` 加左右两条指轴分支，工具 `Grip` 在腕部中心。`model.xml` 是含执行器和接触的独立 MJCF，控制循环在 [dynamics.py](../scripts/robotics/dynamics.py) 中执行。

`trace.jsonl` 每行对应一个步首状态，末行是额外的终态前向求解。`tick,t,phase` 定位时刻。`ref,rate` 是关节参考值，`q,dq` 为实际值，`ctrl,force` 分别为限幅前指令和电机输出。六项轴序为 `X,Y,Z,Yaw,Left,Right`。`part` 是物料中心位置和四元数 `[x,y,z,w,qx,qy,qz]`，`twist` 是世界线速度和物料局部角速度。`contacts` 按接触物料的形体合并，缺项表示未接触。每项保留点数、法向力标量之和、作用于物料的世界系合力 `force` 和切向合力 `friction`、最深穿入 `depth`、单点摩擦锥最大超量 `cone_error`。`collisions` 单列意外接触对。

`verdict.json` 包括各判据最差值与时刻、首次失败、限力饱和步数、峰值驱动力、横移平均竖直摩擦力、两段支撑窗口末值、末态及各输入和轨迹的 SHA-256。复验从独立保管的外部规划重建模型，重新积分并逐字节核对六个文件。即使同时改写轨迹和摘要，重放仍会检出差异。证据目录内不得增删文件或放符号链接。逐字节一致性面向相同实现、引擎版本和数值环境，跨平台浮点差异可能导致复验失败。

本试验覆盖一个均匀刚性盒、两块指垫、两个可选固定支撑和固定拓扑的简化机构。只生成该拓扑的 v3 装配树，未接入任意 v3 控制程序、闭环传动或 RobotStudio 原生站。离散接触与软限位有数值误差，结果未校准真实指垫材料、电机特性或设备承载能力。
