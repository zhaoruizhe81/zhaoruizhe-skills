# ABB 喷涂、检色与两层码垛联调

[FinishLine 规划](../examples/line/inspection.json)使用两台 RobotWare 6.08 虚拟控制器。`FinishPaintVC/T_ROB1` 驱动 IRB2600 喷枪，`FinishPickVC/T_ROB1` 驱动 IRB6700 吸具。两件工件从进料位沿负 X 方向通过两段 Guide 400 滚筒。首件跳喷，保持灰色，放在托盘底层。第二件在交接位喷为青绿色，放在首件上方。完成计数在每件释放、撤离和应答复位后递增。

## 复现与定位

下文 `rsq` 代表在仓库根目录执行 `python3 -B scripts/rsq.py`。先看规划约束，再做离线预检和信号反例。每次 `--out` 使用新目录。

```sh
rsq capabilities coat_check
rsq capabilities full_cell
rsq preflight examples/line/inspection.json --out line-preflight
rsq simulate examples/line/inspection.json
rsq simulate examples/line/inspection.json --block CoatReady
rsq simulate examples/line/inspection.json --block Coated
```

正常推演退出 0。屏蔽 `CoatReady` 后，首件在 `approach.0.1` 等待 3000 ms 后超时。屏蔽 `Coated` 后，第二件在 `approach.0.2` 误选 `Bypass`，与已发生的喷涂动作冲突。两条反例都应退出 1。这些故障只注入离线推演。真实站内检色由工作站中的工件颜色触发。

在 [Windows 交互桌面](run.md) 运行下列命令，或按[分阶段流程](pipeline.md)分别执行 `build` 与 `reopen`。首跑完成后退出本次实例，再用全新目录和进程打开同一份包。复开只编译观察加载项，执行原包中的 `CellProcess.dll`、RAPID 和接线。保留其他虚拟控制器，只允许已核实来源的组件本次运行。

```powershell
rsq run examples/line/inspection.json --out records --install 'E:/Tools/RobotStudio6.08' --timeout 1800
```

已有 `.rspag` 和两轮原始记录时，以下命令直接在本地复验。`verify` 回读站内 PIM、活动控制任务和工具。`simulate --candidate` 复用包内指令做离线检查。`diff` 逐轮验收并检查运行独立性。`run --evidence` 还会复查指纹，成功后在 `line-review/` 写入 `run.json` 和 `delivery.zip`。

```sh
rsq verify examples/line/inspection.json records/FinishLine.rspag
rsq simulate examples/line/inspection.json --candidate records/FinishLine.rspag
rsq diff examples/line/inspection.json records/FinishLine.rspag records/first/first.json records/reopened/reopened.json --report line-diff.json
rsq run examples/line/inspection.json --evidence records --out line-review
```

## 取件前检色，吸附后判断握持时间

`process.coat_check` 需要喷涂任务，`bare_ms` 和 `coated_ms` 都为 500 至 60000 的整数毫秒，后者更长。`timeout_ms` 为 1 至 1800000 的整数毫秒，约束 `WaitDI diCoatReady`。两组分支都启用时，连同原有六对握手信号共十四对接线。检色与[下层支撑检测](vc.md)可以单独启用。

| 发送端 | 接收端 | 工作站与程序约定 |
| --- | --- | --- |
| `Coated` | `pick.diCoated` | 当前件可见且顶面中心距取件点不超过 1 mm 时，读取实际 RGB。灰色 `#D3D3D3` 为 0，其他颜色为 1。 |
| `CoatReady` | `pick.diCoatReady` | 检色锁存后等待 150 ms 放行。与支撑检测共用这段稳态等待。 |
| `pick.doCure` | `Cure` | 检色为 1 时高电平等待 1800 ms。 |
| `pick.doBypass` | `Bypass` | 检色为 0 时高电平等待 800 ms。 |

工作站在 `PickReady` 置位后执行 `sense_coat`，在 `PickDone` 到达后撤销传感器电平和放行信号。搬运任务先等待 `diPart`。第一次接近之前执行 `WaitDI diCoatReady` 和 `IF diCoated = 1 THEN ... ELSE ... ENDIF`。两个分支都保留在每件的备份程序中，各自置位、等待和复位。旁路或固化输出结束后才能接近。吸附后再依据 `diStacked` 选择 `DeckHold` 或 `StackHold`。批次顺序反转的离线测试中，检色分支随喷涂状态改变，支撑分支仍按实际层次选择。

`history[].inspection` 只在 `CoatReady` 上升沿记录工件 ID、可见性、世界位置和 RGB。复判将快照与停位、喷涂握手、实际颜色、锁存输入、互斥输出和机器人位置比对。脉宽按输出边沿测量，允许 75 ms 偏差，至少两帧高电平。每件 `release` 结果中的 `coat_branch` 和 `grip_branch` 还要对应[活动程序的等待行及查询时刻](vc.md#程序指针与分支验收)。`verify.coat_program` 和 `verify.grip_program` 可查看从备份解析出的两支时长和端口。

## 全站几何复验

`watch.full_cell=true` 在原有 `pairs`、`max_step_deg`、`max_gap_ms` 检查之外增加全站检查。只需指定常规检查的对象对，全站配对由观察器生成。省略 `full_cell` 即沿用指定对象对模式。规划不接受自行排除的碰撞对。

本例将 IRB6700 的 `Base`、`Link1` 至 `Link6`、`LinkD1`、`LinkD2` 和 IRB2600 的 `Base`、`Link1` 至 `Link6` 分别作为检测对象。每根连杆包含自身附属几何。另计吸具、单连杆 ECCO 喷枪、喷枪垫块、机器人支架、两段滚筒、托盘和两件工件。共 25 个对象、300 个无序对，包含机器人自碰撞和两臂之间的组合。无实体几何的工艺 SmartComponent 不参与配对。全站最多 64 个对象。当前校准库件的确切型号见样例 `assets`。

观察器在起点、每次 `Simulator.Tick` 和停止时对每对调用 `CollisionDetector.CheckCollision`。近失距取 0，忽略对象的可检测标记，保留隐藏物体的几何检测。每次观察独立计数，包括相同仿真时间的末帧。`watch.cell.contacts` 按对象对保存连续命中样本区间 `[起始序号, 结束序号)`，从 0 计数。`checks`、`hits` 和 `contact_counts` 分别保存每对检查次数、每对命中次数和每帧命中总数。`xyz_mm` 和 `joints_deg` 中的 `=` 表示与前一组数值完全相同。

复判从规划与 PIM 独立恢复对象、连杆、安装关系和相对偏移，重建无序对并展开全部区间。检查遗漏、重复、计数、采样异常、预算溢出和时间覆盖。全站时钟从 0 到末个 `history` 时刻，非重复采样的间隔为 24 ms，同时遵守规划上限。两臂六轴与常规记录逐组交叉核验，再用正运动学核对 TCP。吸具和所有工件按 Tick 记录位置，完成计数与真空边沿和常规记录相差至多一个 Tick。真空随动允许匹配当前或前一个 Tick 的吸具位置，距离不超过 1 mm。

检测命中后只按下列规则解释，原始命中仍计入 `raw_contacts` 和 `contacts[].allowed`。

| 接触类型 | 允许条件 |
| --- | --- |
| `joint`、`linkage` | 同一台机器人的相邻主链关节，或 IRB6700 的 `Link1–LinkD1`、`Link2–LinkD2`、`LinkD1–LinkD2` 配合。 |
| `base`、`flange`、`spacer` | 本机底座与自身支架，末端与直接安装件，或垫块与所支撑的喷枪。加装垫块后，喷枪与 `Link6` 不再属于直接配合。 |
| `not_yet_fed` | 有工件尚未入线，且可见件数、完成计数、隐藏件的初始位置都符合上料顺序。 |
| `vacuum`、`settling` | 吸具接触当前随动件，或真空边沿紧邻的停稳期中，两者在接触容差内重合。 |
| `roller` | 工件位于滚筒长度覆盖范围、宽度未越界，底面高度符合台面。 |
| `support` | 工件已到实际落位点，接触复算得到的托盘或已落位下层件。最终仍按 0.01 mm 容差核对支撑。 |

其余命中按首次出现的样本报告对象对和时间。指定对象对仍独立执行原来的零碰撞检查。报告 `watch.full_cell.scope=sampled`，`interpolated=false`、`continuous=false`。这里没有对 Tick 之间的几何做插补，也没有证明连续关节轨迹或实体设备的安全性。喷涂使用颜色变化，固化使用数字脉冲和等待，未模拟膜厚、温度、真空压力或材料变化。

## 实测和干涉反例

2026-12-27 在 RobotStudio 6.8.8148.134、RobotWare 6.08.0134 上建站和复开。最初直接装枪的 `line2` 两轮都从 0 ms 起出现 `nozzle` 与 `sprayer/Link4` 干涉，首跑 3065 帧、复开 3064 帧全部命中。复开还在 33456 ms 发生 J6 跳变 6.10794°，因此常规 `watch` 已在进入全站判断前阻断该轮。反例测试单独重放全站区间，核实两轮均有真实干涉。早期观察器缺少逐帧命中总数，这份记录只用于复现失败。

修订站 `line3` 将 `layout.nozzle.spacer_mm` 设为 75。IRB2600 搭配 `Tools/ECCO_70AS__03` 时支持 25 至 150 mm 垫块，沿法兰正 Z 放置 26 × 26 mm 截面的实体方柱。枪体随之偏移，程序工具 TCP 从 `[59, 0, 204]` 变为 `[59, 0, 279]` mm。垫块参与全部检测，关节单步上限保持 6°。两轮均通过严格验收，包内组件和候选包保持一致。

| 指标 | 首跑 | 独立复开 |
| --- | ---: | ---: |
| 仿真时长 | 73.632 s | 73.608 s |
| 样本数 / 最大间隔 | 3070 / 24 ms | 3069 / 24 ms |
| 全站检查次数 | 921000 | 920700 |
| 原始接触次数 / 未许可碰撞 | 57947 / 0 | 57961 / 0 |
| 搬运臂 / 喷涂臂最大单步角差 | 1.15766° / 3.13667° | 1.15926° / 3.13667° |
| 首件 `Bypass` / `DeckHold` | 768 / 816 ms | 768 / 792 ms |
| 第二件 `Cure` / `StackHold` | 1800 / 1272 ms | 1776 / 1296 ms |
| 喷嘴实测覆盖距离 | 617.176 mm | 613.885 mm |
| 末态最大支撑间距 | 0.000692 mm | 0.000692 mm |

两轮 `LoadMain` 对应的等待行依次为 17、31、49、63。修订版 `FinishLine.rspag` 的 SHA-256 为 `6a2057e8c31c00d419bc7cd3afc191ce75b943370701cc99eca498c4c0d86e32`。实测根目录为 `../robotstudio-compose-workspace/closed-loop/native`，`line3/` 可直接作为 `--evidence` 输入，`verified-line3-final/` 保存最终归档和报告，旧站需配套使用 `line2/plan.json`。完整实测输入在仓库外。下列命令同时检查成功站和原始失败站。

```sh
RSQ_TEST_LINE=../robotstudio-compose-workspace/closed-loop/native/line3 \
RSQ_TEST_LINE_COLLISION=../robotstudio-compose-workspace/closed-loop/native/line2 \
python3 -B -m unittest discover -s tests -p 'test_line*.py' -v
```
