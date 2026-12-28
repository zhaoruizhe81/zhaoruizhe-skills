# P53　从闭环物理步复核工艺质量

`quality` 运行一次 [v4 闭环工程](coupled.md)，从 `coupled/steps.jsonl` 逐步读取工具的实测世界位姿、接触力、关节和负载状态，计算膜厚、焊缝热输入与熔合、去除深度或销孔配合。实测指 MuJoCo 积分结果。流量、电压、电流、砂带速度及材料数据由工艺段或工程参数给定。工艺计算单向读取刚体仿真，材料变化不会回写几何、惯量和控制器。

## 运行和复验

从仓库根目录执行。可沿用[闭环环境](platform.md)，复验时保持 Python、NumPy、MuJoCo 版本和数值库线程数一致。每次运行使用新目录，`--report` 如需指定，请放在目录外。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py quality examples/quality/spray.json --out coat-run
python3 -B scripts/rsq.py audit-quality examples/quality/spray.json coat-run
python3 -B scripts/rsq.py quality examples/quality/assembly-bad.json --out drop-run
python3 -B scripts/rsq.py audit-quality examples/quality/assembly-bad.json drop-run
python3 -B -m unittest discover -s tests -p 'test_quality*.py' -v
```

前两条喷涂命令退出 0，装配反例的两条命令都退出 1。`reproduced=true` 表示本次复验重现了原结论。输入不合法、档案不完整或复验字节不符退出 2。Python 入口为 `robotics.quality.run(plan, out)` 和 `robotics.quality.audit(plan, directory)`，参数使用 `Path`。

### 本批实测

以下记录使用 Python 3.14.10、NumPy 2.5.5、MuJoCo 3.17.0。控制周期 10 ms，物理步长 1 ms。九份工程的工具末点 `at` 和显式 `checks` 全部达标。四组常规反例均通过 v4 验收，再由工艺判据检出。前三组每对正反例的 `steps.jsonl` 逐字节相同。

| 工艺与规划 | 正例 | 过程反例 |
| --- | --- | --- |
| [喷涂](../examples/quality/spray.json) · [断流](../examples/quality/spray-bad.json) | 640 步喷出 0.768 mL，验收区干膜 46.15 至 54.90 µm | 两侧补喷，总量相同。中段停喷 160 ms，干膜 5.99 至 72.24 µm，400 格中 318 格超差。 |
| [焊接](../examples/quality/weld.json) · [降流](../examples/quality/weld-bad.json) | 1200 步，验收带内每格约 82.48 J/mm，估算熔合分数均为 1 | 0.45 至 0.75 s 电流从 120 A 降到 90 A。各格线能量仍在 60 至 95 J/mm 内，最低熔合分数 0.703，10 格共 5 mm 低于 0.98。 |
| [打磨](../examples/quality/grind.json) · [砂带停转](../examples/quality/grind-bad.json) | 横移 960 步，法向力 20.00 至 20.13 N，检验区去除 4.628 至 4.631 µm | 中段砂带停转 360 ms，压紧力及进给轨迹相同，去除量降至 2.207 至 2.211 µm。 |
| [装配](../examples/quality/assembly.json) · [压紧时丢包](../examples/quality/assembly-bad.json) | 最小径向余量 20 µm，500 个保压步均达标，末位插入深度约 6.003 mm | 第 213 步开始丢一个传感器包，0.214 s 底座反力降至 0.014 N，下一步冲到 3.626 N。控制整拍和末 100 ms 的反力检查均未检出这次波动。 |

[横移失压](../examples/quality/grind-slip.json)另查[旧试验 c05 的缺口](../TEST-RECORDS.md#刮涂接触和步长敏感性)。这是新的力控打磨试验，沿用横移期间每步查接触的方法。只将磨靴摩擦系数从 0.04 提到 0.1，末点误差约 0.140 mm，末 80 ms 反力达标，去除深度均在限内。但横移期间有 36/960 步脱离工件，最早在 0.193 s。v4 报 `pressure_loss`，工艺层按接触对独立查出 108 个压力超差步，其中包括脱离后的回弹。接触结果对积分步长、摩擦和控制增益敏感。

## 输入和时间轴

顶层固定为 `version=1`、`coupled`、`processes`。`coupled` 可内嵌完整 v4 对象，也可引用原始 JSON。`processes` 含 1 至 16 道独立工艺，每道给唯一 `id`、`kind`、`tool`、`workpiece`、`segments` 和下文所列参数。多道工艺共用一条实测轨迹，各自保存物理量。多次加工需要累计效果时，把各段放在同一工艺内。

`coupled` 或 `segments` 引用均写成 `{"path":"相对路径","sha256":"文件原始字节的 SHA-256"}`，见[外部电弧分段](../examples/quality/arc-dip.json)及[引用处](../examples/quality/weld-bad.json)。两种引用相对质量规划解析，路径须位于其目录内。v4 的机构和模块继续相对各自来源文件解析。修改被引用文件后，需由内向外更新指纹。保留原规划和参数文件以供复验。

`segments` 是按起点排序的 1 至 1024 个对象，时间单位为秒。`start`、`end` 须对齐物理步，`0 ≤ start < end`，同一工艺的段互不重叠。每段覆盖 `(start, end]` 的物理步末，积分使用该步首尾的实测数据。相邻段共用边界，步数只计一次。未声明的间隔停喷、停弧或停止累计打磨量，焊缝继续冷却。装配全程仍查冲击和配合。保压、打磨的正压力下限在每个声明步末检查。应把全部要求带压的时间列入工艺段。超出实测时长判 `incomplete_window`。沿用 v4 的 60000 步上限，单个平面网格最多 65536 格，每维及焊缝最多 1024 格，累计计算预算为各工艺的声明步数乘格数之和不超过 5000 万。

`workpiece` 指 v4 的固定箱体 `obstacle/序号`。坐标原点在箱体局部 +Z 面中心，X、Y 沿该面，Z 指向外部。平面区域 `region_m=[x0,y0,x1,y1]` 以米计，`cells=[nx,ny]`，区域须完全落在工件上。`fields.json` 的二维数组按 `[y][x]` 读取，`cell` 从 0 起按行编号。`coverage` 为区间内格数比例，验收要求每格都合格。每格输出面积平均值，格内极小缺陷需加密网格复算。

## 物理模型

### 喷涂沉积

喷涂和焊接均沿实测工具局部 −Z 向工件表面投射。`gap_m=[下限,上限]` 限制垂直站距，`tilt_rad` 限制入射偏角 θ，最大允许配置 1.4 rad。检查每个活动步的两个端点。根据实测关节和自由负载位姿，检查中心射线在喷嘴和工件之间受到的箱体、圆柱遮挡。射线两端各留最多 10 nm 的浮点余量。站距、角度或遮挡检查失败则记录不合格，并跳过该步的有效沉积或加热。以两端落点的中点作为步内中心，中心单步移动超过半个标准差判 `spot_step_m`，应减小物理步长。这里检查了步端中心射线，未计算束边遮挡、步间短时遮挡或多次反射。

`kind=spray` 的每段给 `flow_ml_s`，单位 mL/s。`transfer` 为正入射转移率，`solids` 为体积固含率，`spread` 为标准差与射程之比，三者均在 `(0,1]`。以射程 `d`、步长 `Δt` 计算圆对称高斯斑。

```text
σ = spread · d
ΔVdry = flow_ml_s · 10⁻⁶ · Δt · transfer · solids · cos θ       [m³]
G(a,b,c) = (erf((b−c)/(√2σ)) − erf((a−c)/(√2σ))) / 2
Δh = 10⁶ · ΔVdry · Gx · Gy / 格面积                             [µm]
```

`Gx`、`Gy` 分别对格子的两组边界积分。落在检验区外的体积不重新分摊。`dry_um` 限制逐格累计干膜。`sprayed_ml` 是供漆总量，`transferred_dry_mm3` 是有效步在无限平面上的干料体积，`region_mm3` 是区内干料体积。圆形斑和余弦修正适于近正入射。未建模扇形喷头、流挂、挥发动力学和雾滴相互作用。

### 焊接热输入与熔合

`kind=weld` 每段给 `voltage_V` 和 `current_A`。`seam_m=[x0,y0,x1,y1]` 定义直焊缝，`cells` 为沿缝等长分格数。以 `sigma_m` 为热源标准差，在沿缝方向和横跨 `width_m` 的带宽内按上式积分。`efficiency` 是热效率。每格长 `Δs` 米，接受功率 `P`，以一阶时间常数 `tau_s` 表示向周边散热。

```text
P = voltage_V · current_A · efficiency · cos θ · G沿缝 · G横缝   [W]
H = Σ(P · Δt) / (1000 · Δs)                                    [J/mm]
E新 = E旧 · exp(−Δt/τ) + P · τ · (1 − exp(−Δt/τ))                 [J]
m = density_kg_m3 · section_mm2 · 10⁻⁶ · Δs                      [kg]
f = clamp((max(E)/m − specific_heat_J_kgK · (melt_K − initial_K)) / latent_J_kg, 0, 1)
```

停弧间隔按 `P=0` 衰减。`heat_J_mm` 检查每格累计线能量，`fusion_min` 检查峰值储热折算的熔化质量分数。`arc_J` 是总电能，`input_J` 计入热效率和入射角，`seam_J` 再扣除带外能量。`section_mm2` 是要熔化的有效截面积，密度、定压比热、初温、熔点和熔化潜热分别用 kg/m³、J/(kg·K)、K、K、J/kg。此模型按格估算显热与潜热，忽略相邻格导热、熔池流动和相变组织。`unfused_mm` 只表示估算分数低于阈值的格长之和，实际熔深、气孔及接头强度需另测。

### 打磨接触和去除量

`kind=grind` 每段给有符号 `belt_m_s` 和正向压紧力范围 `force_N`。磨靴连杆使用单个箱体，TCP 在底面中心并与箱体同向。磨靴坐标轴须与工件轴平行同向，整只磨靴位于表面范围内。打磨和装配都要求 `physics.allow` 中有工具连杆与工件的接触对。取该对在步末施加到工具上的力，扣除摩擦分量后沿工件 +Z 投影，逐接触点累加正分量得 `F`。`zero_force_steps` 统计零正压力步，`detached_steps` 统计无接触点步，两者分别保留。

采用 Preston 关系。`preston_Pa_inv` 为需实测标定的系数 K，单位 Pa⁻¹。磨靴底面面积 A 取自刚体形状，名义压力为 `F/A`。砂带相对磨靴沿局部 X 运动，叠加 TCP 实际横移。

```text
Δl = hypot(Δx + belt_m_s · Δt, Δy)                            [m]
ΔV = K · F · Δl                                                [m³]
Δh = 10⁶ · ΔV · (磨靴与格子的重叠面积 / A) / 格面积              [µm]
```

按步内中点分配去除量。单步进给大于磨靴短边的一半判 `pad_step_m`。`removal_um` 限制每格累计去除深度。`removed_mm3` 累计整只磨靴的去除体积，`region_mm3` 只计检验区。砂带停转时进给仍可引起磨耗。假定底面压力均匀，额外带速只进入去除模型，未向接触求解器施加砂带切向牵引，未建模磨粒磨损及热损伤。

### 圆柱销插入与压紧

`kind=assembly` 使用单圆柱工具，TCP 在销底面中心，轴向与销一致。`mouth_m=[x,y,z]` 是孔口相对实测底座上表面坐标系的位置，正的 z 为孔深。底座承担实际接触反力，孔壁用解析几何检查间隙。初态销端须位于孔口或其上方。`pin_m` 和 `bore_m` 均为直径公差区间，`pin_m` 须包含实体直径。要求整个直径间隙区间 `[最小孔径−最大销径, 最大孔径−最小销径]` 落在 `clearance_m` 内。

从实测销端进入孔口起，逐步求销轴在销端与孔口处的横向偏心，取较大者为 e。倾角 θ 按销轴与孔轴夹角计算，倒向直接失败。保守径向余量 `最小孔径/2 − 最大销径/(2 cos θ) − e` 须非负。`peak_N` 约束初态及全程的底座法向力，含首次撞击。每个保压段另给 `force_N`，同时按 `depth_m` 检查销端至孔口的插入深度。`impulse_Ns` 为各声明段右端点法向力积分。模型适用于间隙配合和端面压紧，未计算孔壁摩擦、过盈变形、倒角导向或真实压装曲线。

## 查证据

- `source.json` 保存质量规划原始字节。`inputs/plan.json` 和配套依赖构成可单独复验的 v4 输入。内嵌时保留声明顺序提取，引用时保留原始字节。`segments-N.json` 保存第 N 道工艺的外部分段原件，N 从 0 起。
- `coupled/` 保存完整 v4 记录。`steps.jsonl` 首行是初态。控制参考 `scans.json` 和整拍 `actual.json` 可帮助定位故障，质量积分只读物理步。若 v4 提前停机，工艺层保留已实测的前缀。
- `history.jsonl` 按物理步和工艺声明顺序列出分段序号、落点或接触、带速等中间量。装配另保留段外状态，分段序号为空。`fields.json` 给出网格、各格物理量及装配范围。`result.json` 保留 v4 显式判据及各工艺结果。`first_unmet` 优先保留 v4 失败，其次按声明顺序取失败工艺。每道工艺仍有自己的 `first_unmet`。
- `manifest.json` 记录外层证据摘要并引用 `coupled/manifest.json`。复验以原规划重新求解，逐字节核对两层档案，拒收多件、缺件、符号链接或中途修改。需要独立验收时，运行前另行保管原规划及其指纹，避免原件与档案同时被替换。

样例参数用于演示和回归。用于现场前，应以同设备、材料及工况的称量、膜厚、金相截面、去除量或测力曲线标定，再用独立试件检验误差。以上仿真未做真机工艺认证。
