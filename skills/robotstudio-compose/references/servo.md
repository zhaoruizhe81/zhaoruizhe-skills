# 物理步伺服与传感器

`version=4` 工程用 `physics.dt` 作为积分与伺服周期。v3 程序每次扫描给出下一组参考位置，`coupled` 在两次扫描之间逐物理步插值。`Loop` 读取步首状态，只返回驱动轴的力或力矩。`Plant` 施加这些命令并积分，再实测位置、速度、执行器输出与接触反力。

## 运行与复验

从仓库根目录运行，输出目录须为新路径。依赖见[平台指南](platform.md)。

```sh
python3 -B scripts/rsq.py coupled examples/coupled/press.json --out press-run
python3 -B scripts/rsq.py audit-coupled examples/coupled/press.json press-run
python3 -B scripts/rsq.py coupled examples/coupled/impedance.json --out impedance-run
python3 -B scripts/rsq.py audit-coupled examples/coupled/impedance.json impedance-run
python3 -B scripts/rsq.py coupled examples/coupled/align.json --out align-run
python3 -B scripts/rsq.py audit-coupled examples/coupled/align.json align-run
```

[力控压紧](../examples/coupled/press.json)和[阻抗压紧](../examples/coupled/impedance.json)使用同一质量为 0.2 kg 的压头和相距 6 mm 的挡块。力控指定 −3 N 的接触反力，压头沿 +X 搜索。阻抗程序把平衡位置推进 12 mm，挡块使压头只走约 6 mm。剩余 6 mm 的弹簧压缩量乘以 500 N/m，对应约 3 N 的推力。

两份工程都要求末 0.1 s 的反力持续在 −3 ± 0.005 N 内，并检查最终位移、速度峰值和电机峰值。物理步为 1 ms，窗口含两个端点，共 101 个测量值。`result.json` 中 `force` 判据的 `actual.worst` 给出偏差最大的带符号反力。`steps.jsonl` 的首行是初态，后续每行的 `command` 使用上行 `state`，同一行的 `state` 是积分结果。复验重跑各物理步并比对证据。失败工程也能复验，`reproduced=true` 表示结论可重现，是否达标看 `ok`。

## 位置、力与阻抗

`servo` 和 `sensors` 各为一个对象，省略时用 `{}`。`servo.axes` 按驱动名配置，未列出的轴使用默认位置伺服。平移轴采用 m、m/s 和 N，转轴采用 rad、rad/s 和 N·m。每轴最终输出取 `physics.motors` 电机限值和可选 `servo.axes` 的 `limit` 中较小的双向幅值。重力及速度相关偏置 `state.bias` 一并计入限幅。`ki` 默认 0，`i_limit` 限制积分项的输出幅值，默认等于有效力限。进入饱和时冻结会进一步加深饱和的积分增量。

| `mode` | 控制规律与字段 |
| --- | --- |
| `pid` | 位置误差 `e = corrected − q`。显式增益使用 `kp·e + ki·∫e dt + kd·(vref − v)`。`vref` 来自相邻修正目标的差分，限制在轴速度范围内，首步和恢复首步为零。 |
| `force` | 必填 `sensor`、`target`。同轴 `force` 读数为外界施加在本轴上的广义力 `F`。令 `e = F − target`，输出 `−target + kp·e + ki·∫e dt − kd·v`，默认 `kp=0.2`。`targets` 在此模式给出搜索中心。允许偏离量 `travel` 默认移动 0.05 m、旋转 0.5 rad。 |
| `impedance` | 必填 `stiffness` 和 `damping`。弹簧阻尼力 `S = stiffness·e + damping·(vref − v)`，`e` 为位置误差。缺省时由真实机构承受 `S`。可成对指定正值 `inertia` 和同轴 `force` 传感器 `sensor`，此时给出期望加速度 `(S + F) / inertia`，电机力项同时扣除 `F`，用反馈模拟指定的标量惯量。 |

默认增益随构型和质量变化。令 `ω = min(140, 0.2 / dt)`，单位 s⁻¹。省略的 `pid.kp` 和 `pid.kd` 分别贡献 `ω²e` 与 `2ω(vref − v)` 的期望加速度。省略的 `force.kd` 贡献 `−2ωv`。自动项和虚拟惯量项共同通过 MuJoCo 的 `mj_mulM` 计算 `M(q)·a`，再叠加显式力项和偏置。位置模式同时省略 `kp`、`kd` 时约束预测的步末速度，并靠近行程端点降速。

移动轴需要正的等效质量，旋转轴需要绕关节轴的正惯量。`Plant` 从实际形体、连杆质量和电机 `armature` 建模。配置 `inertia` 仅表示阻抗目标质量或转动惯量，单位为 kg 或 kg·m²。自动项保留轴间惯性耦合，自由负载与从动轴的指令加速度取零。传动约束、摩擦、接触、执行器饱和和反馈延迟仍可能造成偏差或超速，需用实测窗口验收。该实现覆盖单轴广义力与关节空间阻抗，未建模六维腕部测力或完整笛卡尔阻抗。

## 传感器模型与失效

`sensors` 以通道名为键，每步采集一包。`position`、`velocity` 分别读指定 `axis` 的 `q`、`v`。`effort` 读执行器实测广义输出，`torque` 将该选择限制到旋转轴。`force` 读有符号接触广义力，转动轴上是接触力矩。用于伺服的全轴位置、速度及偏置来自本体直接测量。给独立位置通道添加噪声只会影响读取该通道的规则。

几何通道的 `pose` 为 `[x,y,z,rx,ry,rz]`，旋转顺序 `Rz @ Ry @ Rx`，默认全零。填写 `tool` 时位姿相对该工具，省略时相对世界系。局部 +Z 是光轴，+X、+Y 分别沿图像右方和下方。`range` 默认 `[0,10]` m。几何名可用 `shape/Jaw/0`、`obstacle/0`、`load/Part/0` 等模型名称。

| `kind` | 测量与边界 |
| --- | --- |
| `distance` | 用 `mj_ray` 沿光轴求第一个可见表面，输出沿射线的距离。指定 `target` 时要求首个命中该几何体。遮挡物落在量程下限以内也会挡光。 |
| `vision` | 必填几何名 `target`。以目标几何中心在相机坐标中的 `(x,y,z)` 作针孔投影。`size=[宽,高]` 默认 `[640,480]`，垂直视场角 `fovy` 默认 π/3 rad。`f=高/(2 tan(fovy/2))`，`u=宽/2+fx/z`，`v=高/2+fy/z`。要求正深度、中心深度在量程内、像点在图内，且朝中心发射的首个命中为目标。`component` 选 `u`、`v` 或 `depth`，默认 `u`。 |

光线检查包括运动负载、静止障碍和安装支架。请把光心置于实体表面外。视觉只检验中心点的可见性，输出理想投影 `projection` 供诊断，再对选定标量生成带噪 `value`。这里没有图像识别、镜头畸变、材质反射及像素级部分遮挡。`no_hit`、`occluded`、`out_of_view`、`out_of_range` 等结果均为无效样本。

每个通道可选 `bias` 固定偏差、`noise` 高斯标准差、`seed` 整数种子，默认均为 0。通道名称和种子决定独立序列。即使丢包也按物理步推进随机序列。偏差和噪声的单位与 `value` 相同，偏差本身不会触发失效。`delay` 为非负整数步数，默认 0。`max_age` 为秒，默认 `delay × dt`。按到达时刻核对采样年龄，超时标为 `stale`。

`faults` 是按采样步排序且互不重叠的区间。`{"kind":"drop","start":120,"steps":3}` 丢失第 120、121、122 步的样本。`stuck` 重复上次有效采样的值、序号和时刻。两种故障都显式标记无效，随后经过同一延迟队列。卡死模型假设设备能报告失效。每路默认 `required=true`，纯诊断通道可指定 `false`，参与闭环的通道必须为必需通道。

## 在线修正、恢复与终止

[间距调整](../examples/coupled/align.json)用上移的工具测距，目标为 0.2 m。初始首个表面在 0.23 m，目标中心深度为 0.25 m。`servo.corrections` 的每条规则绑定一个位置或阻抗轴，每轴至多一条。

```json
{"axis":"Lift","sensor":"Gap","target":0.2,"gain":18,"mode":"integral","limit":0.04,"rate":0.1}
```

令 `d = gain × (value − target)`。默认 `proportional` 让位置偏移量趋近 `d`，`integral` 每步累加 `d × dt`。`rate` 限制每秒偏移变化，`limit` 限制总偏移。叠加到原始目标后还要裁到轴行程内。增益正负取决于传感器方向。

必需通道的延迟队列未满时进入 `warming`。读到无效包默认立即停机。设置 `servo.recovery={"steps":5,"attempts":1}` 后，全程至多发生一次恢复，每次最多容许连续 5 个故障步。预热与恢复都在进入时锁存实测位置，全部轴切换为限力位置保持，清空积分并暂停修正，物理时钟和上层程序继续运行。样本全部有效后按当步参考恢复跟踪。间距样例的故障在第 122 步到达，第 125 步恢复。

`recovery.state` 可取 `warming`、`active`、`recovering`、`stopped`。`attempts` 是已用恢复次数，`steps` 是本次故障已保持的步数。终止时 `loop.recovering` 为真表示仍在预热或恢复，`coupled` 判 `recovery_incomplete`。超时、超次数或本体故障锁存首错并返回零命令，调用方停止积分。保持和锁停是仿真行为，未模拟真实设备的制动与断电过程。

## Python 接口和反例

下例直接调用 [Loop](../scripts/robotics/servo.py) 与 [Plant](../scripts/robotics/rigid.py)，读取独立的[间距试验](../examples/servo/align.json)或[压紧试验](../examples/servo/press.json)。这些文件只含单步试验参数。需要控制程序、窗口判据和档案复验时用上面的 `version=4` 工程。

```python
import sys
sys.path.insert(0, 'scripts')
from planning import load
from robotics.assembly import Assembly
from robotics.rigid import Plant
from robotics.servo import Loop

row = load('examples/servo/align.json')
a = Assembly(row['assembly'])
plant = Plant(a, row['obstacles'], row['physics'])
loop = Loop(plant, a.names, row['servo'], row['sensors'])
state = plant.state()
for _ in range(row['steps']):
    command = loop.step(state, row['targets'])
    failure = command['failure']
    if failure:
        break
    state = plant.step(command['efforts'])
    failure = state['failure'] or loop.check_travel(state, command['targets'])
    if failure:
        break
print(state['q'], command['samples'], loop.recovery, failure)
```

每个物理步的首尾都用该步原始 `targets` 核对力控行程，末步也要检查。`Loop.check_travel(state, targets)` 比较 `actual = abs(q[axis] − targets[axis])` 与 `limit = travel`。恰好到达限值允许通过。超限时返回 `force_travel`、原因、轴名、实测时刻 `t`、`actual` 和 `limit`，其余情况返回 `None`。步首 `step` 据此锁停。步后检查只读快照，不采样、不改变伺服阶段。调用方保留已经积分的命令和状态，记录故障后立即终止，无需再调用 `step` 或生成额外的 `stop.json`。

`targets` 须逐一覆盖全部驱动轴。每次调用都使用同一时刻的 `plant.data` 和 `state`，相邻调用间隔一个物理步。返回字典保留 `t`、`targets`、`corrected`、`efforts`、`axes`、`samples`、`events`、`recovery`、`recovering` 和 `failure`。`axes` 可查看模式、误差、积分力、限幅前输出和饱和状态。每个样本给出采样步 `seq`、采样时间 `t`、到达年龄 `age`、`status`、`valid` 与 `value`。只消费有效包。失效时 `failure` 含 `code`、`reason`、`t`。伺服锁停时，`stop.json` 保存未下发的零命令，`steps.jsonl` 保留此前已积分的步骤。

[闭环反例](../tests/test_coupled_servo.py)覆盖三种不同失效。力传感器加 0.5 N 偏差后，读数仍接近 −3 N，实际反力约 −3.5 N。阻抗例在第 313 步丢一拍并启用恢复，末帧反力达标，第 314 步短时失压仍导致整窗失败。压紧例在第 55 步起卡死 4 拍，仅允许恢复 2 拍，在 0.057 s 锁停并保留 `stop.json`。

```sh
python3 -B -m unittest discover -s tests -p 'test_servo*.py' -v
python3 -B -m unittest discover -s tests -p 'test_perception*.py' -v
python3 -B -m unittest discover -s tests -p test_coupled_servo.py -v
```
