# P51 柔性指垫、标定与夹持试验

[三指夹具](../examples/compliance/grip.json)夹住一个带三条凸台的 150 g 自由工件，提升 30 mm 后保持。每指六块表皮分别受力，中央一列遇到高出 0.4 mm 的凸台。要判断指垫能否贴合，可对照中央和两侧的压缩量、法向力，再看提升时工件是否跟随工具。

示例的[拟合曲线](../examples/compliance/train.json)和[留出曲线](../examples/compliance/holdout.json)均为 **合成数据**。几何、质量、材料参数和验收限值都是计算假设。下面的数值来自 MuJoCo 3.17.0 仿真，未做台架标定或实物试验。

## 运行与复验

在仓库根目录使用装有 NumPy、MuJoCo 和 jsonschema 的 Python。运行目录须为新路径，报告放在该目录外。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py compliance examples/compliance/grip.json --out grip-run
python3 -B scripts/rsq.py audit-compliance examples/compliance/grip.json grip-run
python3 -B -m unittest discover -s tests -p 'test_compliance*.py' -v
```

样例物理步长 0.5 ms，控制周期 10 ms。运行和复验均退出 0。共积分 1100 步，0.12 s 至 0.55 s 的 861 个采样时刻，三指各有 6 个单元同时满足承力和压缩要求。工件超过 25 mm 提升线后持续 0.191 s，末态相对初始高度上升 29.895 mm。监测窗内最大相对滑移 0.0067 mm。末态升降轴接触反力约 −1.4715 N，三指各约 −3.577 N。

| A 指末态，第一排 | 压缩量 | 单元法向合力 |
| --- | ---: | ---: |
| `cell/A/0/0` 左侧 | 0.532 mm | 0.408 N |
| `cell/A/1/0` 中央 | 0.923 mm | 0.972 N |
| `cell/A/2/0` 右侧 | 0.532 mm | 0.408 N |

中央与边缘相差约 0.391 mm。压缩量来自相对指座的位移。`state.contacts[].depth` 单独记录求解器允许的几何穿入，样例全程最大约 0.125 mm。

## 曲线与参数

外层 `version=1`，`experiment` 是完整的 [v4 闭环规划](coupled.md)。`calibration.train` 和 `calibration.holdout` 分别给出工程内的相对 `path` 和文件原始字节的 `sha256`。`max_error_N` 同时约束法向力和滑动阻力的逐点绝对残差。

两份曲线均用 JSON。`series` 标明批次，`kind` 填 `synthetic` 或 `measured`，`note` 记录来源、加载方式和测量约定。两批须同来源类型、同 `coupon`、不同批次。沿用真实数据时应另存原始仪器记录与独立分组依据，程序只检查声明和样点，文件指纹无法证明数据来自实物。

| 曲线字段 | 物理含义 |
| --- | --- |
| `coupon` | 单元宽 `width_m`、高 `height_m`、弹性层厚 `thickness_m`、相邻单元净间隙 `gap_m`，均以米计。`mass_kg` 是跟随表皮运动的等效质量，另外计入夹具惯量。 |
| `normal` | 每点记录压缩量 `compression_m`、压缩速度 `speed_m_s`、与相邻单元压缩差的总和 `neighbor_delta_m`、扣除试验机构惯性等影响后的抗力 `force_N`。压缩为正，卸载速度为负。 |
| `sliding` | 在不同正压力 `normal_N` 下测得的滑动阻力幅值 `shear_N`。两者均为牛顿。 |

对第 i 个单元，设压缩量为 $x_i$，四邻域差量为 $\Delta_i=\sum_{j\sim i}(x_i-x_j)$。单元抗力模型为

$$F_i=k x_i+c\dot{x}_i+g\Delta_i,\qquad T=\mu N.$$

程序只用训练集做无截距最小二乘，按训练集各输入列峰值缩放。样例恢复出 `k=900 N/m`、`c=3 N·s/m`、`g=180 N/m` 和 `μ=0.75`。留出集使用固定参数计算预测值。两份曲线逐点的预测值、残差、峰值、最坏点序号及均方根误差保存在 `fit.json`。样例留出法向力峰值误差低于 `2e-15 N`，反映合成数据与解析模型一致。

每批至少 6 个法向工况和 3 个滑动工况。采样须包含零压缩、正负速度和正负邻接差量。两批禁止重复法向输入三元组或滑动正压力。各批缩放后最小与最大奇异值之比须大于 `1e-4`。各项参数为正，各自的最大响应须超过指定容差。容差上限为训练集两类力峰值中较小值的 10%。留出输入、运行时的压缩量、速度和邻接差量幅值，以及单元法向合力逐项受训练集范围约束。分量范围检查不保证覆盖了所有联合工况。

## 动力学和验收

`pads` 容纳 2 至 8 个指垫。每项指定安装连杆 `link`、连杆局部坐标中的 `pose` 和网格 `grid=[ny,nz]`。局部 +X 朝向工件，表皮沿 −X 压缩，各格的 Y、Z 间距由样件尺寸与净间隙决定。每个方向最多 8 格，总计至多 64 格。连杆质量只计刚性指座，单元质量由 `coupon` 单独给出。须在 `physics.allow` 中逐指许可与工件接触。

每个单元都有独立质量、滑动自由度、刚度和阻尼，外侧四分之一厚度建成碰撞表皮。相邻单元之间的差动弹簧由 MJCF `fixed` tendon 实现。样例的 4 根驱动轴、18 个被动单元、21 条邻接弹簧和工件的 6 个自由度在同一 `Plant` 中求解。电机只写控制量，工件靠真实接触约束传力。为限制离散误差，物理步长须满足 $\mathrm{dt}\sqrt{(k+8g)/m}\le 0.5$。这个条件只限制单元网络的采样尺度。

每步对照表皮世界坐标与关节位移，重算 `k x + c v + g Δ` 并核对被动力，另用各接触点世界系力重算沿单元轴的投影。对单元自由度还检查 `M q̈ + bias = passive + contact`。几何、抗力、动力学平衡与接触投影的误差上限分别为 `1e-10 m`、`1e-8 N`、`1e-6 N` 和 `1e-6 N`。初态和步末核力，步间由[刚体扫掠](rigid-sweep.md)检查几何。

`grip.load` 指定自由工件，`tool` 指定随夹具运动的工具坐标系，重力沿世界 −Z。`max_strain` 限制压缩量绝对值与原厚度之比，最高 0.5。`max_pad_N` 限制每指总法向力。这两项全程有效。

从 `from_s` 起，每个物理步均检查以下条件。

1. 相对工具坐标系的工件原点与初态的距离须在 `max_slip_m` 内。
2. 每指至少 `min_cells` 格同时达到 `min_compression_m`，并且各格法向合力及沿压缩轴的接触反力均达到 `min_cell_N`。每指最大与最小压缩量之差须达到 `min_spread_m`。
3. 工件离开初始高度至少 `min_lift_m` 时，仅允许指垫接触工件。终止前须连续保持该高度至少 `hold_s`。保持时间按首末样点之间的时长计算。v4 原有的控制、动作与终态判据也须通过。

**摩擦边界同样适用于普通 v4 刚体。** 指垫表皮使用拟合的系数，刚性指座、负载、障碍各自使用 [rigid](rigid.md) 的配置。滑动摩擦须为 0 或在 `[mjMINMU, 10]` 内，本机 `mjMINMU=1e-5`。0 仅保留法向约束。动态接触和显式静态接触对都取两侧较小值。编译时回读系数、优先级、维度和显式对。每个接触点核对双切向系数和维度，按声明值检查摩擦锥，非零锥界只留 16 个末位单位的浮点余量。过小正值如 `1e-9` 在建模前报错。

本模型表示离散、单向、线性黏弹性指垫，邻接差动弹簧传递形变。工件和指座保持刚性。模型未涵盖连续体三维应力、切向材料形变、永久变形、温度、疲劳和损伤。夹持监测追踪工件原点，若还要求姿态，另在 v4 中给 `load` 六维目标。

## 反例与证据

```sh
PYTHONPATH=tests python3 -B - <<'PY'
from pathlib import Path
from test_compliance import variants
variants(Path('grip-cases'))
PY
python3 -B scripts/rsq.py compliance grip-cases/slip.json --out slip-run
python3 -B scripts/rsq.py audit-compliance grip-cases/slip.json slip-run
```

将命令中的 `slip` 换为下表中的工况名可逐项复验。表中每个反例运行和复验都应退出 1，复验给出 `reproduced=true`。结构错误、越界参数、重复工况、缺文件或指纹不符退出 2。

| 工况 | 变更与仿真结果 |
| --- | --- |
| `drift` | 留出曲线第 6 点抗力增加 0.1 N，超过 0.015 N 容差。拟合系数不变，积分前判 `calibration`。 |
| `strain` | 最大应变降至 0.08，25 ms 时单元 `cell/A/1/1` 达 0.08062，判 `material`。 |
| `overload` | 每指法向力上限降至 2 N，21 ms 时 A 指达到 2.023 N，判 `overload`。 |
| `slip` | 工件摩擦设为 0，163.5 ms 时相对工具滑移 1.054 mm，判 `slip`。 |
| `drop` | 移开初始支承，工件在闭合前下落。120 ms 监测开始时相对偏移 1.580 mm，判 `slip`。 |
| `unload` | 工件摩擦降至 0.02，158.5 ms 时 A 指仅 2 格满足承力条件，判 `grip`。 |
| `stiffer` | 两批合成曲线同时把单元刚度升至 1400 N/m，留出通过。A 指末段反力约 −3.834 N，超出原工程窗口，判 `check`。 |

`source.json`、`train.json`、`holdout.json` 保留原始字节，`layout.json` 给出单元数组次序和邻接边，`model.xml` 保存实际积分模型。按 `layout.json` 的编号读取 `steps.jsonl` 中的 `state.compliance`。`normal_N` 是各格法向力标量之和，`contact_N` 是沿压缩轴的有符号广义接触力，`passive_N` 是被动力。其余文件沿用 v4 的控制扫描、轨迹、结果与清单。标定失败时 `steps.jsonl` 为空。复验从原始输入重新拟合、建模并计算，逐字节比对文件和每一帧，也检查多余文件。请固定 Python、NumPy、MuJoCo 版本和数值库线程数。
