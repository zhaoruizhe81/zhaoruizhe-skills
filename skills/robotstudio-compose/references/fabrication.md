# P50 固定轴传动的机械与制造初筛

[`fabrication`](../scripts/robotics/fabrication.py) 把 [P49 机构需求](morphology.md) 或 [topology v1 原图](topology.md) 与加工尺寸、支承位置、端部载荷绑定。先解原图、执行 v3 程序，再按实际端口布置齿轮、带轮、丝杠、轴和支承。输出包含逐级计算、插补段装配间隙、首帧 OBJ 和 SVG。通过表示在给定工况和本页假设下通过工程初筛，`delivered`、`verified_contacts` 和 `certified` 始终为 `false`。

## 运行与复算

从技能根目录运行。Python 3.10+ 环境需有 NumPy，重搜 `morphology` 另需 MuJoCo。每次生成使用新目录，报告放在证据目录外。

```sh
P="${PYTHON:-python3}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$P" -B scripts/rsq.py fabrication examples/fabrication/mesh.json --out fab-mesh
"$P" -B scripts/rsq.py audit-fabrication examples/fabrication/mesh.json fab-mesh --report fab-mesh-audit.json
"$P" -B scripts/rsq.py fabrication examples/fabrication/feed.json --out fab-feed
"$P" -B scripts/rsq.py audit-fabrication examples/fabrication/feed.json fab-feed
"$P" -B scripts/rsq.py fabrication examples/fabrication/crossed.json --out fab-crossed
"$P" -B scripts/rsq.py audit-fabrication examples/fabrication/crossed.json fab-crossed
"$P" -B scripts/rsq.py fabrication examples/fabrication/undercut.json --out fab-undercut
"$P" -B scripts/rsq.py audit-fabrication examples/fabrication/undercut.json fab-undercut
"$P" -B -m unittest discover -s tests -p 'test_fabrication*.py' -v
```

Python 入口为 `robotics.fabrication.run(plan, out)` 和 `audit(plan, directory)`，路径参数用 `Path`。命令退出 0 表示通过，1 表示机械判据未满足，2 表示输入、拓扑重放、数值范围或归档完整性错误。机械反例保留证据，复算后仍退出 1，另有 `reproduced=true` 和 `archived_replay=true`。

| 方案 | 来源及观察结果 | 生成 / 复算 |
| --- | --- | --- |
| [mesh](../examples/fabrication/mesh.json) | 重搜 [P49 分度机构](../examples/morphology/mesh.json)，选中 `Motor → J1`，20/40 齿，中心距 90 mm。91 帧、55 对，最小系数 2.492，受节点评估接触压强限制。 | 0 / 0 |
| [feed](../examples/fabrication/feed.json) | 外啮合、开口带、左旋三头丝杠。241 帧、153 对，平带节线长 883.405 mm，螺母中心自 110 到 122 再到 116 mm。最小系数 2.938，受带的牵引能力限制。 | 0 / 0 |
| [crossed](../examples/fabrication/crossed.json) | 引用未修改的[定量进给原图](../examples/topology/transmission.json)。241 帧运动学通过，两个同平面带跨相交，间隙下界 −1.5 mm，唯一失败项 `belt.crossing`。 | 1 / 1 |
| [undercut](../examples/fabrication/undercut.json) | 同为 90 mm 中心距和 −0.5 速比，改用 15/30 齿、模数 4。强度及装配间隙通过，标准齿条刀具下小轮低于 18 齿，触发 `gear.undercut`。 | 1 / 1 |

本次外部证据根目录为 `../robotstudio-compose-workspace/autonomy/fabrication`，同名子目录和 `*-audit.json` 分别保留生成物和复算结论。另有两份直接绑定 `mesh/topology.json` 的单条件反例。三份工程的 `kinematics.json` 和 `assembly.obj` 分别逐字节相同。

- `overload.json` 仅将 `loads.J1.torque_nm` 从 6 增至 24。输出平键挤压与齿面接触安全系数分别降至 1.316 和 1.246，均低于 1.5。
- `precision.json` 仅将 `shafts.Motor.shaft_um` 从 `[-17,-6]` 改成 `[-8,-6]`。配合间隙仍满足要求，2 μm 公差带超出该情景下 5 μm 的工艺能力。

```sh
F=../robotstudio-compose-workspace/autonomy/fabrication
"$P" -B scripts/rsq.py audit-fabrication "$F/overload.json" "$F/overload"
"$P" -B scripts/rsq.py audit-fabrication "$F/precision.json" "$F/precision"
```

## 输入和装配坐标

制造方案固定为 `version=1`。`topology` 和 `morphology` 二选一，可内嵌原稿，也可写成含 `path` 和 `sha256` 的对象。默认相对方案目录，`scope="examples"` 相对本仓库的 `examples/`。路径限定 `.json`，逐级拒绝符号链接、上行路径和目录越界。引用按原始文件字节验指纹，内嵌对象由外层方案原字节绑定，另按项目 `encode` 序列化为独立原稿。

选择 `morphology` 时还需 `topology_sha256`。每次运行和复算都对原需求重做搜索，核对选中的 **v1 原稿**，然后重新生成 v3。`mesh` 的选中原稿指纹为 `cd19597070951156bf540a4ff60bbe43b2c1900e7b8743c30c8a2d13ccfff863`。可用下列命令独立核对。`topology` 命令输出的同名图索引不适合作原稿。

```sh
"$P" -B scripts/rsq.py morphology examples/morphology/mesh.json --out independent-mesh
cmp independent-mesh/topology.json fab-mesh/topology.json
cmp independent-mesh/plan.json fab-mesh/plan.json
cmp examples/topology/transmission.json fab-crossed/topology.json
```

拓扑沿用 m、s、rad。加工尺寸为 mm，公差偏差为 μm，正负号相对公称直径。地架原点为安装坐标零点。公共正轴取首个活动连接在地架侧的世界方向，计入反向建边符号。将地架 X 轴投影到法面作为横轴，接近平行时选地架 Y 轴，按右手系补齐。`z_mm`、支承和螺纹区间是这个坐标系中的绝对轴向坐标。丝杠螺母位于移动端口，轴向位置为地架端口高度加 `1000 q`。`assembly.json` 保存世界基向量、原点、安装坐标和全帧端口重放最大误差。

| 必填字段 | 含义 |
| --- | --- |
| `material`、`process` | 选用钢材 `C45_normalized` 或 `42CrMo4_QT`，车间条件 `turn_hob` 或 `finish_grind`。 |
| `service_factor`、`min_safety`、`hours` | 工况放大系数 1 至 5，允许的最低安全系数 1.1 至 10，支承目标寿命 1 至 100000 h。 |
| `loads` | 覆盖所有末端输出轴。每个旋转末端填 `torque_nm`，每个移动末端填 `force_n`，均为正的阻力幅值。 |
| `shafts` | 覆盖全部转轴。每项含公称 `diameter_mm`（8 至 50）、两支点 `supports_mm`、轴和键连接轮孔的上下偏差 `shaft_um`、`bore_um`。 |
| `stages` | 以输出轴名为键，每项含原图 `kind`、`input` 及下表参数。全部传动须逐一对应，所有活动轴都须参与校核。 |

| 类型 | 参数和核对项 |
| --- | --- |
| `gear` | `teeth` 按输入、输出逐个匹配原齿数，各 8 至 160 齿。另填 `module_mm`、`width_mm`、`z_mm`、合计分度圆侧隙 `backlash_mm`。可选 `clocking_deg` 为从动轮相对理想齿槽中心的装齿误差，默认 0°。 |
| `belt` | `radii_mm` 和布尔值 `crossed` 匹配两节圆及方向。另填轮面宽 `face_mm`、带宽 `width_mm`、厚 `thickness_mm`、未拉伸周长 `free_mm`、带中面 `z_mm`。 |
| `screw` | `lead_mm`、布尔值 `left_hand` 匹配原导程与旋向。另填公称大径 `major_mm`、头数 `starts`（1 至 6）、螺纹段 `threads_mm`、螺母长度 `nut_mm`、是否要求自锁 `self_lock`。 |

同速比换齿数或带轮直径、改变旋向、漏级、无运动、无效工艺或直接填入结论都无法得到通过结果。原图的 `offset` 保持输出轴单位，重新按齿数、节圆或有符号导程逐帧比对 `q_out − offset − gain × q_in`，要求绝对值小于 `1e-10`。装齿时按该偏置校正从动轮相位。

## 几何与运动干涉

[几何实现](../scripts/robotics/fabrication_geometry.py) 和 [装配扫掠](../scripts/robotics/fabrication_assembly.py) 共用从控制重放取得的轴线与坐标。

- **外啮合直齿轮。** 20°、标准全齿高、零变位。分度半径 `r=mZ/2`，基圆 `rb=r cos α`，齿顶 `ra=r+m`，齿根 `rf=r−1.25m`。以 `t=√((ρ/rb)²−1)` 展开渐开线，半齿角为 `π/(2Z)−j/(4r)+inv(α)−(t−atan t)`，其中 `inv(x)=tan x−x`，`j` 为两轮合计侧隙。基圆以下直线近似过渡。每个齿距双向检查 48 个滚动相位，将本轮的齿面点投到对轮解析齿槽。`profile_probe.depth_mm` 是近似侵入指标，未给出连续齿面接触证明。
- **根切和啮合余量。** 无根切筛选要求 `Z≥ceil(2/sin²α)=18`。名义中心距为两分度半径和 `a`。取端口距离 `C` 加减中心距加工误差和两端最大配合偏心，按 `αw=acos((rb1+rb2)/C)` 计算两个极端。接触比 `ε=(√(ra1²−rb1²)+√(ra2²−rb2²)−C sin αw)/(πm cos α)` 至少 1.2。另查齿顶至对轮齿根间隙、作用线起点及端点是否越过可用齿面、侧隙和装齿角。极限侧隙取 `(j±2δ齿厚)C/a+2C(inv(αw)−inv(α))`，下界须容纳双倍装齿位移，上界不超过 `0.25m`。
- **平带。** 开口带取 `D=r1−r2`，交叉带取 `D=r1+r2`。解公切点、直线长 `√(C²−D²)`、包角 `π±2asin(D/C)`，交叉时两轮均取加号。总节线为两段直线加两侧圆弧。按中心距极限与自由长度 ±0.6 mm 算预紧力上下界，限制最小包角 120°、最小半径为 20 倍带厚。两个实体带跨独立检查，未假设交叉处存在导向托轮或轴向分层。
- **梯形丝杠。** 螺距 `p=导程/头数`，中径 `d2=d−p/2`，小径 `d1=d−p−2c`，`c` 随螺距选 0.25 或 0.5 mm。用 15° 单侧牙型、旋向和头数生成螺旋表面。核对同轴、轴颈直径、有效啮合长度、两端退刀余量和全部控制段的轴向行程。螺母最少长 4 个螺距，端面离螺纹边缘至少 1 个螺距。
- **装配。** 原图圆柱仅在同轴且节圆、宽度、中心面全部相符时由详细轮替代。其余几何保留在扫掠中。转子与本轴按一体连接处理。移动体需与螺母同轴、有至少 3 mm 壁厚且处于螺母轴向范围，才按已开安装孔处理。逐对列出所有功能配合及理由。其余对象在控制帧之间按关节线性插补，对轮和支承用外圆柱，对带跨用平面胶囊加轴向区间，对偏心实体用端点弦并增加 `min(2R,RΔq²/8)` 的弧弦误差界。主体箱体取投影外接圆。轴向与平面间隙下界取较大值，小于 0.2 mm 时保留最差区间。包络相交可能高估碰撞，负值不等同于实体精确穿深。

## 载荷、强度和制造条件

[计算实现及假设表](../scripts/robotics/fabrication_design.py) 按传动有向图从末端向驱动端折算工况载荷，同轴分支按幅值加和。力用 N，内部扭矩和弯矩用 N·mm，应力与弹性模量用 MPa。齿轮和带的效率假设为 0.97 和 0.95，丝杠效率由摩擦和升角计算。`stresses` 每条保留实际值、限值及两者之比，`minimum_factor` 是全部有效比值中的最小值，几何、制造、行程与寿命另行判定。

- 直齿轮以 `Ft=T/r` 计算切向力。Lewis 弯曲近似 `Ft/(bm(0.484−2.87/Z))`，Hertz 线接触近似 `√(Fn E'/(πbR'))`，等效曲率由两轮节点的 `r sin α` 合成。两轮共用选定钢材。
- 平带以 `EA(L/L0−1)` 估算预紧力，欧拉带摩擦公式给出牵引差上限 `2F0 tanh(μβ/2)`。另查松边、紧边拉应力和离心拉力。平带情景取 `E=380 MPa`、许用 16 MPa、摩擦系数 0.32、密度 1150 kg/m³。
- 丝杠取 `tan λ=lead/(πd2)`，等效摩擦系数 `μ'=0.12/cos 15°`，提升扭矩 `Fd2(tan λ+μ')/(2(1−μ'tan λ))`。以摩擦角和升角比较自锁。核对芯部压扭组合、两端铰支 Euler 压杆失稳、青铜螺母牙面平均压强和滑动速度乘积。螺母情景限值为 12 MPa 和 1.8 MPa·m/s。
- 各轮的轴向位置参与两支点反力和弯矩上界计算。按轴径选平键宽、高、槽深，检查剪切、挤压、键长和槽底剩余壁厚。用轴下偏差扣除槽深估算有效直径，按弯、压、扭组合算 von Mises 等效应力。支承按轴径分组，取两端较大当量载荷 `P=max(R左,R右+1.6Fa)`，按全程绝对转角折算每小时转数，估算球支承 `L10=10⁶(C/P)³` 转。`hours` 用于比较寿命，未计往复微动磨损。
- 材料表中正火 C45 和调质 42CrMo4 分别假定屈服强度 310、650 MPa，齿根许用 145、260 MPa，接触许用 620、920 MPa。`turn_hob` 与 `finish_grind` 的最窄公差带为 12、5 μm，中心距误差 0.025、0.01 mm，单轮齿厚误差 0.035、0.012 mm。键连接的直径间隙在极限组合下须落入 4 至 55 μm。另核对库存模数、螺距、轮坯尺寸、齿顶厚和可加工牙底宽。所有表值均为本例初选情景，未核验材料炉批、供应商额定值或具体机床能力。

## 证据和适用边界

`source.json` 保留方案原字节，`topology.json` 保留原图。生成路径还保存 `morphology.json` 和 `search.json`。`graph.json`、`plan.json`、`motion.json` 与 `kinematics.json` 分别是图索引、v3 控制程序、运动学结论和刚体轨迹。`calculation.json` 保存尺寸、齿廓、载荷路径、强度、寿命及全部失败原因。`assembly.json` 保存替代关系、配合、逐对间隙和冲突。`result.json` 给出总判定，`manifest.json` 给出其余文件指纹。

`assembly.obj` 以世界坐标毫米导出首帧传动件，分对象保存轮孔、齿廓、带、轴、支承、螺旋牙及螺母套筒。`drawing.svg` 是按级缩放的装配投影和轴向剖面。原图工具、滑台和夹具在扫掠记录中保留，未作为加工实体写入 OBJ。支承及螺母按套筒显示，未刻出内螺纹、键槽、倒角和滚道。不可建立公切线或孔已切穿轮根时，失败件可能没有可导出的轮体。反例图只作定位诊断。

审计从外部原始方案和依赖重建整个文件集，逐字节比对，再重读归档程序与控制帧，复验刚体运动和全部机械计算。增删文件、符号链接、替换方案、重写轨迹或网格并更新清单均会失败。字节复现宜沿用相同数值环境。[专项测试](../tests/test_fabrication.py) 另从 OBJ 读回有向边、孔径、齿顶区段和螺纹头数，并覆盖整圈插补、工装、过载、错相、配合和改写清单。

适用范围为直接安装在地架上的同向平行固定轴、外啮合标准直齿轮、平面平带与同轴滑动丝杠。无传动边的 [P49 混联腕](../examples/morphology/hybrid.json)、移动轴座、内齿圈、斜齿、变位、闭环连杆及销轴载荷需另建模型。此处未求柔性带振动、轴承游隙动力学、丝杠临界转速、热变形、真实载荷谱、刀具进退与装拆顺序。实际投产前仍需结合材料证明、加工图、制造公差链和样机试验复核。结果不构成实物认证。
