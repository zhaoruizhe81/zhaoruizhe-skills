# 双臂供气调度与全站采样间碰撞复验

[ManifoldLine 规划](../examples/factory/dispatch.json)让两台 RobotWare 6.08 虚拟控制器同时前往准备位。IRB6700 搬运，IRB2600 喷涂。两臂在准备阶段共用一条虚拟气路，按实际请求和流量反馈轮换。两件工件依次进入滚筒，喷涂、检色、搬运并堆成两层。每件开始准备时，分度拨片沿世界 X 轴换位一次。

`watch.full_cell=true` 记录起点、每个仿真步及终点的全站对象对。加上 `watch.continuous=true` 后，再按**各刚体世界原点线性移动、姿态沿最短弧 SLERP 插值**，核对所有相邻样本区间。结论只对这种插值、采集到的几何和下述配合关系成立。原生记录给出虚拟控制器的离散状态，RobotWare 在采样之间的实际路径和连续关节轨迹仍列在 `pending`。

## 从规划到交付

在仓库根目录执行，下文 `rsq` 代表 `python3 -B scripts/rsq.py`。每个 `--out` 都用新目录，`--report` 放在准备目录和证据目录之外。

```sh
P=examples/factory/dispatch.json
rsq factory "$P" --out prepared
rsq audit-factory "$P" prepared --report schedule-review.json
rsq simulate "$P" --block PickGrant --report lost-grant.json
```

前两条应退出 0。第一条生成 `schedule.json` 和 `first/`。第二条用原规划在临时目录重建文件，核对运行标识、指令、生成代码、排程、八种阻断结果和文件清单。它针对**尚未执行的准备目录**，应在 Windows 编译之前运行。若预检判定必然超时，`factory` 保存失败的 `schedule.json`，复判也应退出 1。第三条演示丢失授权，首件等待至 30001 ms，无落位事件，预期退出 1。

在 Windows 交互桌面可用下面的命令执行双轮，或按[分阶段运行说明](pipeline.md)分别创建首跑、复开目录。首跑可直接使用准备目录的 `first/run.ps1`。核实安装位置和组件来源，保留已有虚拟控制器，首跑进程退出后再用同包独立复开。复开只编译观察器，使用包内的 `CellProcess.dll`、控制器备份和实际接线。

```powershell
rsq run examples/factory/dispatch.json --out records --install 'E:/Tools/RobotStudio6.08' --timeout 1800
```

已有原生证据时，`records/` 根目录放 `ManifoldLine.rspag`，可附字节一致的 `plan.json`。`first/` 和 `reopened/` 各自保留 `stage.json`、`launch.json`、`build.log`、`<阶段>.json` 和 `<阶段>.manifest.json`。截图仅用于查看。以下命令不启动桌面。

```sh
P=examples/factory/dispatch.json
R=records
rsq verify "$P" "$R/ManifoldLine.rspag"
rsq simulate "$P" --candidate "$R/ManifoldLine.rspag" --report candidate.json
rsq diff "$P" "$R/ManifoldLine.rspag" "$R/first/first.json" "$R/reopened/reopened.json" --report diff.json
rsq audit-factory "$P" "$R" --report review.json
rsq run "$P" --evidence "$R" --out delivery
```

`staged` 表示首跑材料就绪。原生 `audit-factory` 回读工作站、RAPID、EIO、站级指令和组件指纹，逐轮检查五份附件、任务指针、轨迹和会话独立性，成功时为 `accepted`。只收到一轮也会复算这一轮并报告失败原因，缺另一轮时不通过。只有严格归档返回 `delivered=true` 才交付 `delivery/delivery.zip`。退出 1 表示判据未过或证据不全，退出 2 表示命令输入或执行异常。

## 订单、抢占与反馈

`process.dispatch` 使用双臂、`process.steps`、全批喷涂和连续全站检测。订单按 `batches` 展开顺序逐件绑定，最多 8 件。`priority` 取 `pick` 或 `spray`，`pick` 和 `spray` 分别指定 1 至 8 个脉冲，`due_ms` 从仿真零时计且严格递增。交期以 `CompletedCount` 上升沿判断。规划单位为毫米、毫秒、度，统一对象图换算到米、秒、弧度。

| 字段 | 样例 | 作用 |
| --- | ---: | --- |
| `quantum_ms` | 650 | 一个供气脉冲的目标宽度，范围 400 至 5000 ms |
| `join_ms` | 6000 | 首个请求最多等待另一臂的时间，省略取 4000 ms，可设 0 至 30000 ms |
| `timeout_ms` | 30000 | 每件准备阶段总时限，同时约束 RAPID 的授权、复位及退出等待 |
| `spray_speed` | 80 | 喷涂臂准备位 `MoveAbsJ` 的速度参数，省略取 400。搬运臂准备速度固定为 400 |
| `shuttle.travel_mm` | 18 | 可选拨片在起点与正 X 偏移位置间往返，范围 1 至 100 mm。`object` 须引用独立的轴对齐箱体 |

样例保留[检色与分层握持](line.md)的 14 路接线。另加 `Pick` 和 `Spray` 各四路，合计 22 路。工作站发 `Prep` 和 `Grant`，控制器发 `Request` 和 `Flow`。两臂收到 `Prep` 后并行前往各自的 `j1`，停稳才请求。两侧都到达时按本件优先级选第一位。若只有一侧到达且等待已满，先到者可先用。

获准的控制器置 `Flow`，执行 `WaitTime` 再撤销 `Flow`。工作站观察到上升和下降后扣减配额并撤销授权，等待 150 ms 再选择下一位，优先交给另一条有请求且有余量的支路。前一支路仍在排队时换手计为一次抢占，切换只发生在完整脉冲之间。两侧脉冲用尽、请求复位、等待结束后才撤销 `Prep` 并允许进料。交期决定验收结果，现场授权取决于请求、余量和轮换顺序。

离线联锁把关节运动的耗时下界设为零，另按 TCP 路长与速度估算到达时刻，用理想脉宽排程。查看 `schedule.json` 的 `orders`、`minimum_ms`、`estimate_ms` 和 `warnings`。下界超过时限会阻断，仅估算超限会标记风险。逐个屏蔽八路气路信号的结果在 `blocked`，这些是离线故障注入。

原生复判从 `watch.cell.sweep.signals` 重建队列与授权，对照 `history` 和备份程序中的 `WaitTime` 行。每次脉冲都要有高电平期间的程序指针，最后 75 ms 留作异步读数余量。两路授权互斥，供气时请求和授权都须为高，请求或持有授权时六轴与准备目标的欧氏差小于 0.01°。两臂的六轴向量在同一个采样区间都变化超过 0.001° 才累计同动时间，全程须有同动记录。

| 复判量 | 时间条件 |
| --- | --- |
| 气路边沿 | Tick 边沿落在 `history` 最后旧值至首个新值之间，两端各放宽 24 ms。首个新值最多滞后 75 ms |
| 每件开始 | 距上件完成或零时至多 48 ms。准备期内逐帧核对进料位，准备时长允许多 24 ms |
| 授权与准备结束 | 相对请求到达、等候期满或间隔到期所决定的时刻，允许提前 24 ms 或滞后 72 ms |
| 流量与复位 | 授权至流量上升至多 72 ms，脉宽偏差至多 75 ms，下降至撤销授权或最后一次请求复位至多 48 ms |

## 全站几何与区间判定

本例包含 IRB6700 的底座、六根主连杆与两根平衡杆，IRB2600 的底座和六根主连杆，以及吸具、喷枪、垫块、支架、两段滚筒、托盘、两件工件、拨片和挡板。共 27 个对象、351 个无序对，包含自碰撞、两臂之间及机械臂与周边设施之间的组合。无实体几何的工艺组件不配对。原有 `watch.pairs` 仍独立检查。全站对象上限为 64，依赖样例所用的已校准库件。

`Watch.cs` 在起点、每次 `Simulator.Tick` 和停止时对每对做零近失距的原生碰撞检测，忽略可检测标记，保留隐藏物体。两次不同时间的相邻记录间隔为 24 ms。相同时间的记录依旧计数，几何或工艺信号出现跳变时阻断。`SweepWatch.cs` 额外写入 `watch.cell.sweep`。

| 字段 | 来源与核对方式 |
| --- | --- |
| `initial_aabb_mm` | 每个刚体的首帧世界轴对齐包围盒，来自 `GetBoundingBox(true)`。把八个角点转换到刚体局部坐标，求相对原点的包围半径。双轮逐件比对上下界，欧氏差小于 0.001 mm |
| `poses` | 每帧 `Transform.GlobalMatrix` 的世界平移与 `w,x,y,z` 四元数，`=` 沿用上帧。根据六轴正运动学、装配关系和工件位置交叉核对 |
| `gaps_um` | 按 `watch.cell.pairs` 排列，逐对保存 `[样本序号, 间距下界]` 变化点。`-1` 代表原生碰撞，须与 `contacts` 完全一致。两物体位姿都未变化时复用间距 |
| `signals` | 每帧八路数字量，核对准备、请求、授权、流量和拨片换位 |

端点间距先用 `CollisionDetector.CheckCollision` 在 50 mm、15 mm 两档筛选。未进入对应范围时只记 50000 或 15000 μm。其余非碰撞对调用 `MinimumDistance`，向下取整到微米。记录的是保守下界，零读数不足以证明分离。复判依赖观察器采集的原生库件外廓和间距，离线端没有重新构造 ABB 全部曲面。规划、候选包、每轮原始证据及其外部指纹应一同保管。

`abb_sweep.py` 依据六轴与[机械臂模型](abb.md)复算底座、主连杆、法兰、工具和垫块。IRB6700 两根平衡杆共用朝向，按本库件零位坐标中的两个铰点 `(-349,0,638)`、`(111.26,0,735.63)` mm 检查与 `Link1`、`Link2` 的连接，并核对伸缩方向。铰点来自本型号的位姿标定。吸住工件时允许匹配本帧或前一帧的吸具位置和姿态，位置差至多 1 mm，角差小于 0.01°。另核对滚筒外廓、支架、箱体、固定件及拨片行程。箱体随动检查使用规划尺寸，导入的 STEP 件沿用原生测量。

### 分离依据

令区间参数 `t` 从 0 到 1，`d0`、`d1` 是两端的非负间距下界，单位为 mm。若中间某时刻发生接触，则同一对接触点从两端移动到该时刻的路程和至少为 `d0+d1`。所以当相对路程上界 `B` 满足 `B + 0.002 < d0+d1` 时，可以排除接触。各项角速度用每个归一化区间内的弧度数表示。姿态接近相差 180°、最短弧不唯一时停止判定。

| `sweep.methods` | 判定依据 |
| --- | --- |
| `stationary` | 两刚体均静止且两端间距下界都大于零 |
| `slab` | 对保持世界轴对齐的规划箱体，逐轴求投影闭区间重叠的时间范围，再与 `[0,1]` 求交。空集证明分离，非空集给出碰撞分数，擦边也计入 |
| `world` | 每个刚体取原点平移长度加转角乘包围半径，两体相加 |
| `relative` | 分别随 A、B 共动。随 A 时，令 `d` 为 B 减 A 的原点位移，`Δd` 为其端点差，取两端 `‖Δd − ωA × d‖` 的较大值，再加 `‖ωB − ωA‖ rB`。平移项是仿射向量的范数，最大值在端点 |
| `corners` | 在两端用包围盒八角点求相对点速度的最大值。对任一固定局部点，只有随姿态旋转的项非线性，线性插值余项上界为 `‖ωB − ωA‖ ‖ωB‖² rB / 8`。分别计算两种共动方向和世界系上界，取最小值 |

检测保留原生接触。直接机械配合按站内装配和连杆清单生成，本例 19 对，包括 12 对相邻关节、3 对平衡机构、2 对直接法兰安装件、垫块与喷枪、底座与支架。完整清单见 `sweep.mates`。其他接触按[工件可见性、真空与支撑条件](line.md#全站几何复验)和相邻两帧运动分类。未进料件在入线前单列，吸附及边沿停稳须与当前件匹配，滚筒接触要求中心线和高度符合输送条件。支撑及吸具进退边界只允许短距离竖直运动，单步上界至多 10 mm，水平偏移小于 0.01 mm，转角小于 0.00001 rad。固定配合和获准的工艺接触计入 `exclusions`，不计为已证明分离。

`sum(methods) + sum(exclusions)` 必须等于 `对象对数 × (样本数 − 1)`。`collision` 表示插值箱体相交，`unresolved` 表示现有间距和运动界不足以排除相交。任一项非零都阻断验收。`problems` 按时间保留最早 100 个问题区间，`problem_pairs` 给出每对总数，`problem_spans` 保留每对同类问题的全部连续范围，区间序号采用 `[start,stop)`。原生端点已发现的未许可碰撞会先在离散检查中阻断。

## 实测结果和反例

2026-12-27 使用 RobotStudio 6.8.8148.134、RobotWare 6.08.0134。实测根目录 `W=../robotstudio-compose-workspace/autonomy/factory`。`accepted/` 含首跑 `a5` 和独立复开 `b7`。首轮进程为 38272，复开进程为 31680。首次尝试复开 `b5` 在解包阶段停住，同期 Windows 应用日志记录 `RobVC.exe` 的 `vckernel.dll` 异常 `0xc0000005`，原因未确定。`reopen-stalled/` 保留其启动与生成记录和日志，未产出轨迹，不计入验收。重试使用新工作目录、不同进程和同一份原包。

| 指标 | 首跑 | 独立复开 |
| --- | ---: | ---: |
| 首件 / 第二件完成时刻，ms | 46776 / 92064 | 46800 / 92112 |
| 两件交期余量，ms | 18224 / 37936 | 18200 / 37888 |
| 末帧时间，ms | 92064 | 92136 |
| 同动 / 供气累计，ms | 1584 / 4536 | 1584 / 4536 |
| 供气脉冲 / 抢占次数 | 7 / 2 | 7 / 2 |
| 样本数 / 重复时刻区间数 | 3838 / 1 | 3841 / 1 |
| 原生逐对检查 / 原始接触 | 1347138 / 72676 | 1348191 / 72749 |
| 对象对区间总数 | 1346787 | 1347840 |
| 证明分离 / 分类排除 | 1268932 / 77855 | 1269924 / 77916 |
| 未许可碰撞 / 未解 | 0 / 0 | 0 / 0 |

离线估算完成时刻为 45518、89860 ms，整批耗时下界为 57087 ms。两轮首件授权顺序均为 `Pick → Spray → Pick → Spray`。第二件仍指定 `pick` 优先，首跑 `Spray` 在 46824 ms 请求，等候期满后于 52848 ms 获准。`Pick` 至 55440 ms 才请求，因此实际顺序为 `Spray → Pick → Pick`。并行发生在首件进位阶段，工件仍逐件处理。气路为数字反馈，喷涂以颜色表示，未仿真气压、流体或膜厚，也未进行实体设备认证。

| 证据目录 | 改动与复判结果 |
| --- | --- |
| `crossing/` | 正例仅改 `guard` 世界 X，从 2140 改为 2109 mm。3840 帧中该对原生离散零命中，插值碰撞 2 次，未解 0 |
| `native/` | 早期喷涂臂准备速度 400，`join_ms=4000`。`sprayer/Link4` 与 `sprayer/Link6` 在 360 至 1488 ms 共 47 个未解区间，碰撞 0。保留失败站，正例将准备速度调至 80，等待窗加至 6000 ms |
| `intertick/` | 高速版同时移动挡板，0 至 24 ms 与 42672 至 42696 ms 发生两次插值碰撞，另有 47 个未解区间 |

单变量反例中，拨片和挡板沿 X 各厚 3 mm。拨片中心从 2100 到 2118 mm，挡板中心在 2109 mm，两个端点的原生间距均为 6000 μm。在 `[0,24]` 和 `[46800,46824]` ms 两个区间，X 投影重叠的分数都为 `[1/3,2/3]`，Y、Z 同时重叠。按约定线性移动，接触窗口分别为 **8 至 16 ms** 和 **46808 至 46816 ms**。这些时间由实测端点和箱体尺寸推得，观察器没有在窗口内部增加采样。两件都完成仍会被 `accept` 和 `audit-factory` 阻断。

```sh
W=../robotstudio-compose-workspace/autonomy/factory
rsq audit-factory examples/factory/dispatch.json "$W/accepted" --report check-positive.json
rsq audit-factory "$W/crossing/plan.json" "$W/crossing" --report check-crossing.json
rsq audit-factory "$W/native/plan.json" "$W/native" --report check-fast.json
rsq audit-factory "$W/intertick/plan.json" "$W/intertick" --report check-combined.json
RSQ_TEST_FACTORY="$W/accepted" RSQ_TEST_FACTORY_COLLISION="$W/crossing" \
RSQ_TEST_FACTORY_FAST="$W/native" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
python3 -B -m unittest discover -s tests -p 'test_factory*.py' -v
```

四次复判的预期退出码依次是 0、1、1、1。反例保留失败首跑及五份原始附件。`accepted-final.json`、`crossing-final.json`、`fast-final.json`、`intertick-final.json` 为对应复判报告。`strict-final.json` 和 `delivery-final/run.json` 记录正例严格归档。历史 [FinishLine](line.md) 仍用原始规划与 `closed-loop/native/line3` 复验，结果在 `history-recheck/`，其证据范围仍为采样时刻。

| 文件 | SHA-256 |
| --- | --- |
| `examples/factory/dispatch.json` | `4f0802acee4738812e306723e45cbca13074fb3165a53a597d79f07e1a1cba06` |
| `accepted/ManifoldLine.rspag` | `1e8568bf52b78f66e365b4179281921ee83f2ce0cb3476e2cf3e68644121a2c4` |
| 包内 `CellProcess.dll` | `f6dab161252db43dc3c8e3dc7aa79cdae0571159198b66c7c1d9896c33bad024` |
| `delivery-final/delivery.zip` | `8790f50252644a8affbbf815874e45ea05a0c49e0dd1fbae76ec691f9f0bcea5` |
| `crossing/ManifoldLine.rspag` | `e8b789df06521adf3de4a382f21b1d02652d42768b00a8141cdf7d718cd29086` |
| `native/ManifoldLine.rspag` | `d8723947f0bbf2ba46c829ec0c83f02d955bbc0e31826a9715ff0126038efbde` |
| `intertick/ManifoldLine.rspag` | `bd75fd148764c258b8fa7c7bb11cd6b768f0b9e24a675bf7588fc71e374380c7` |
