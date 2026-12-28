# 刚体闭环的物理步间扫掠

[`Sweep`](../scripts/robotics/rigid_sweep.py) 检查 [`Plant`](../scripts/robotics/rigid.py) 两个实测构型之间的几何接触。例如，滑块和挡块沿运动方向都只有 50 µm 厚。滑块在第二个 10 ms 内从 10 mm 移到 20 mm，挡块中心在 13.17 mm。两个步端和步中点均无接触，连续检查在 `t=0.01317 s` 检出穿越。

## 调用与判据

用创建 `Plant` 的同一份 `physics` 字典构造检查器。构造时即检查初态，包括静止机架与障碍。每次实际积分后立即调用一次 `advance()`，保留物理步内时间较早的失败。电机保护等原因导致时钟没有推进时，沿用 `Plant` 的停机记录。

```python
from robotics.rigid_sweep import Sweep

sweep = Sweep(plant, physics)
state = plant.state()
failure = state['failure'] or sweep.summary()['first_unmet']
for efforts in commands:
    if failure:
        break
    previous = state['t']
    state = plant.step(efforts)
    failure = state['failure']
    if state['t'] > previous:
        hit = sweep.advance()
        if hit and (not failure or hit['t'] < failure['t']):
            failure = hit
report = sweep.summary()
```

`advance()` 通过时返回 `None`。一旦失败，后续调用返回同一条失败记录的独立副本。停止仿真由调用方负责。`summary()` 可直接写入 JSON。`ok` 只表示扫掠结果，`steps` 记录已送检物理步数，`candidate_pairs` 为模型中须检查的形体对数，`narrow_pairs` 为初态及随后各步进入窄相的累计对次，`nodes` 为实际复核的区间数，`samples` 只统计额外插值次数。`max_penetration` 以米计，`first_unmet` 保存最先发现的失败，成功时为 `null`。

| `code` | 含义 |
| --- | --- |
| `contact` | 未列入 `allow` 的对象发生接触。禁触对需要严格分离，相切也要检查。 |
| `penetration` | 许可对的穿深超过 `physics.max_penetration`，默认 0.001 m。仅对许可对沿用 `Plant` 的 `1e-12 m` 舍入余量。 |
| `ccd_unresolved` | 无法证明整个区间满足限制，或出现漏步、数值异常、预算耗尽。此项判失败，记录不含推测的穿深。 |

`physics.allow` 中每一项都是无序对象名对，例如 `["Pad", "Slug"]` 或 `["Slug", "obstacle/0"]`。`a`、`b` 指对象名，`geoms` 区分实际形体，如 `shape/Pad/1`、`load/Slug/0`。固定件并入最近的活动祖先或机架，组内形体免检，障碍彼此免检。机架与障碍分组独立。直接父子、两条活动分支、负载与连杆、不同自由负载都参与检查。初始重叠没有额外豁免。

## 如何排除整个区间

从实际 `qpos` 用 `mj_differentiatePos` 得到单位步长的位移，按编译后的关节地址区分移动轴、转轴和自由关节。自由负载用 3 个平移量和 4 个四元数分量表示姿态，切向量有 6 维。四元数差只能确定短弧。对当前 Euler 模型中单步转动达到半圈的负载，用实测步末角速度恢复转角，通过 `mj_integratePos` 回验末端四元数，允许等价的反号。所有中间构型都在独立的 `MjData` 上用 `mj_integratePos` 和 `mj_fwdPosition` 求得，主积分器的位姿、速度、接触力和时钟保持原值。

设时间按单个物理步归一化，`A` 为祖先转角绝对值之和，`S` 为沿链滑轴位移绝对值之和，`R` 覆盖沿链偏移、滑轴最大伸出量和实体外接半径。任意实体点的二阶导数模长至多为 `K = A (R A + 2 S)`。自由负载的世界平移对归一化时间为线性函数。长度占一步 `h` 的子区间内，实体点到两端对应点连线的偏差至多为 `K h² / 8`。

1. 取两端世界包围盒的并包围盒，按上述界向外扩张。在任意世界轴上已能证明全程满足该对穿深限制时，跳过窄相。
2. 复用 [`continuous.py`](../scripts/robotics/continuous.py) 的实体支撑投影。沿固定轴，投影穿深的上界为两端投影的线性插值加两形体的偏差界。各轴可能超限的时间窗没有交集，即可排除整段。仅一根转轴活动时，沿转轴的投影本身是线性的，贴合面可沿该方向直接验证。
3. 对纯平移箱体，使用两个箱体的面法向和非退化棱叉积求连续分离轴时间窗，在窗内复核。转动和包含圆柱的区间按关节路径二分。箱体、平行圆柱、轴向箱柱配合采用解析穿深。其余圆柱姿态向 `mj_geomDistance` 查询有符号距离，所得方向还须通过实体投影才能排除整段。

`method` 为 `initial`、`continuous_sat` 或 `adaptive`。`t` 与 `interval` 单位为秒。`t` 表示确认命中的采样时刻，未证实时取待查区间左端。同一步多对命中时取所获记录中较早的时刻。该时间和 `depth` 不保证是数学上的首次接触或最大穿深。每个候选区间最多二分 24 层，初态和每个物理步各有 8192 个窄相节点预算。极小间隙、斜交圆柱或大量密集接触可能导致保守失败。

检查范围限于闭环模型中的刚性箱体、圆柱及该物理步的构型插值。扫掠发现瞬时接触后不会额外施加冲量，也没有重建步内的摩擦力或重新求解闭链约束。接触力、传动误差、闭合误差等仍按原物理步测量。

## 聚焦复验

从仓库根目录使用安装了 NumPy、MuJoCo 及项目依赖的 Python，执行以下命令。

```sh
env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B -m unittest discover -s tests -p 'test_rigid_sweep.py' -v
```

测试使用真实 `Plant.step()`，覆盖两端无接触的薄挡块穿越、初态静态对、父子与固定延伸件、转动时伸缩、自由负载相向运动与整圈旋转、许可穿深、斜置圆柱、保守失败和连续 3000 步的重力支承。
