# ABB 虚拟控制器按下层工件选择握持时间

[两层码垛样例](../examples/vc/stack.json) 在工作站 `LayerTransfer` 中安装虚拟控制器 `LayerVC`，入口为 `T_ROB1/LayerMain`。两件工件同批、同列。首件落在托盘，第二件叠到首件上方。两次取件都执行完整的 RAPID 条件语句。首跑和独立复开使用同一个包、相同的输入规则和判据。

## 启用条件

在 `process` 下添加 `grip_check`，并将下列四对接线追加到原 `io`。搬运任务等待 `diPart=1` 后，从 `pick` 直接搬运至 `slot`，每件只取放一次，不支持 `release.via`。默认任务和 `transfer` 可直接使用这组设置。样例把 `transfer` 展开为运动、`delay`、`grip` 和 `release`，使吸附前和释放前各有一次明确的静止等待。省略 `grip_check` 和四对线即可沿用原有握手。

```json
{"grip_check":{"deck_ms":500,"stack_ms":1300,"timeout_ms":3000}}
```

| 发送端 | 接收端 | 作用 |
| --- | --- | --- |
| `Stacked` | `pick.diStacked` | 目标底面中心处存在已落件的顶面中心时为 1 |
| `GripReady` | `pick.diGripReady` | 取件位有件且支撑条件成立，等待 150 ms 后放行 |
| `pick.doDeckHold` | `DeckHold` | 真空开启后，空托盘分支的握持脉冲 |
| `pick.doStackHold` | `StackHold` | 真空开启后，叠放分支的握持脉冲 |

`deck_ms`、`stack_ms` 为 300 至 60000 的整数毫秒，叠放握持时间须更长。`timeout_ms` 为 1 至 1800000 的整数毫秒，约束 `WaitDI diGripReady`。预检会阻断确定短于稳态等待的时限。原有 `exchange.timeout_ms` 和 `cases.release.timeout_ms` 继续生效，后者覆盖取件请求到完成信号复位的整个区间。

## 实际控制顺序

1. 站内 `CellProcess.dll` 在 `PickReady` 置位后检查当前工件的可见性和顶面中心，按目标槽位顶面减去一件高度得到下方测点。它从之前各件的实时世界位姿中查找可见支撑件，两处位置检查均采用 1 mm 的三维距离容差。空托盘使用规划台面高度。缺件或上层缺少支撑时维持 `GripReady=0`。
2. 站内锁存 `Stacked`，等待 150 ms 才置位 `GripReady`。虚拟控制器在样例的 `approach.0` 步执行带 `\MaxTime` 的 `WaitDI`。到期仍未放行时走 RobotWare 的等待超时错误，生成的过程没有继续运行的超时处理分支。
3. 放行后，机器人下降到取件点。`settlePick` 等待 250 ms，`attach` 开启真空，`attach.1` 读取 `diStacked`。空托盘和叠放分支分别输出 500 ms 和 1300 ms 的互斥脉冲，脉冲结束后才起升。
4. 到达目标层后，`settlePlace` 等待 250 ms，`detach` 关闭真空。释放后保留原来的 150 ms 等待，撤离并置位 `PickDone`。工作站撤销两个输入和 `PickReady`，等待本件复位再计数。

```rapid
WaitDI diGripReady,1\MaxTime:=3;
! Approach and descend to the pick point.
WaitTime 0.25;
SetDO doVac,1;
IF diStacked = 1 THEN
    SetDO doStackHold,1;
    WaitTime 1.3;
    SetDO doStackHold,0;
ELSE
    SetDO doDeckHold,1;
    WaitTime 0.5;
    SetDO doDeckHold,0;
ENDIF
! Lift, transfer and descend to the slot.
WaitTime 0.25;
SetDO doVac,0;
WaitTime 0.15;
```

`when` 仍按批次在编译时展开。`grip_branch` 在每件的控制程序中保留两个分支。回读限定为上面的双脉冲结构，逐项核对条件、信号方向、两个输出的置位与复位、两段时间以及放行超时。其他形式的 `IF` 不进入验收。

## 两层码垛实测

初次实测时，首件吸附瞬间的 TCP 高度为 600.017973 mm，稳定后为 599.999797 mm。工件随吸具下降，放置后顶面高度为 599.982061 mm，底面相对托盘的间距为 −0.0179 mm。两次分支脉宽分别为 504 和 1296 ms，整站仍因接触误差超过 0.01 mm 而未通过。

修订后，两层顶面目标仍为 600 和 850 mm，接触容差仍为 0.01 mm。对比两包的 `Backups/LayerVC/RAPID/TASK1/PROGMOD/PalletCycle.mod`，仅多出四条紧挨 `SetDO doVac` 之前的 `WaitTime 0.25`。同一份修订包在 RobotStudio 6.8.8148.134、RobotWare 6.08.0134 中首跑和独立复开均通过，分别耗时 60.336 s 和 60.288 s。两轮所有真空边沿的 TCP 高度都与各自前一帧一致。

| 轮次 | 工件 | 下方支撑 | `Stacked` | 实际输出 | 脉宽 | 支撑间距 |
| --- | --- | --- | --- | --- | ---: | ---: |
| 首跑 | `Panel_1` | `tray` | 0 | `DeckHold` | 504 ms | +0.000237 mm |
| 首跑 | `Panel_2` | `Panel_1` | 1 | `StackHold` | 1272 ms | +0.000522 mm |
| 复开 | `Panel_1` | `tray` | 0 | `DeckHold` | 504 ms | +0.000237 mm |
| 复开 | `Panel_2` | `Panel_1` | 1 | `StackHold` | 1296 ms | +0.000522 mm |

## 程序指针与分支验收

在两轮记录中，`history[].pointers["LayerVC/T_ROB1"]` 都指向备份 `PalletCycle.mod` 中实际执行的等待行。下表区分查询发起时刻和收到结果的采样时刻。输出脉宽按信号边沿单独计算。

| 工件 | 输出 | `LayerMain` 源码 | 首跑查询 → 观测 | 复开查询 → 观测 |
| --- | --- | --- | ---: | ---: |
| `Panel_1` | `DeckHold` | 第 21 行 `WaitTime 0.5` | 7272 → 7464 ms | 7296 → 7464 ms |
| `Panel_2` | `StackHold` | 第 43 行 `WaitTime 1.3` | 41160 → 41352 ms | 41136 → 41328 ms |

`verify.pointer_sources` 从包内任务清单、活动入口和实际模块重建过程、行列范围及每个条件两支的等待行。`accept` 逐帧检查任务集合和指针格式，要求每项任务出现至少两个不同的有效范围。对没有 `FOR` 的展开程序，完成前出现指针倒退也会失败。任务完成后控制器可能将指针复位到入口。

信号变化或距上次任务查询达到 500 ms 时，观察器刷新 `task_ms` 和任务状态。在没有未完成查询的情况下发起异步指针读取，将开始时刻记为 `pointer_query_ms`。首帧的 `pointers` 为空，`pointer_ms` 为 `null`。收到结果后 `pointer_ms` 对应之前发起的查询，缓存期间可以重复读取同一结果。复判检查 24 ms 仿真时钟、起始等待、任务刷新和查询顺序，拒收未来时间、超过 1000 ms 的旧指针或未发起的查询结果。

较早的 `LayerTransfer` 记录没有 `pointer_query_ms`，据 `task_ms` 和先前未返回的查询复原可行时窗，允许任务状态读取耗时 0 至 75 ms。新检色和全站检测记录逐帧要求查询字段，返回结果携带的 `pointer_ms` 须精确等于先前记录的 `pointer_query_ms`。每件高电平窗口内至少一次查询和观测都要落在实际输出对应的 `WaitTime` 上。报告的 `pointer_task`、`wait_line`、`pointer_ms`、`observed_ms` 可直接定位到源码与帧。其它分支、错误任务和无效行列均会阻断验收。

## 复现与反例

下文 `rsq` 代表在仓库根目录执行 `python3 -B scripts/rsq.py`。每次使用新的输出目录。

```sh
rsq preflight examples/vc/stack.json --out trials
rsq simulate examples/vc/stack.json
rsq simulate examples/vc/stack.json --block GripReady
rsq simulate examples/vc/stack.json --block Stacked
rsq simulate examples/vc/stack.json --block StackHold
rsq build examples/vc/stack.json --out first
```

正常预检、推演和建站目录生成预期退出 0。`grip_branches` 应依次给出 `DeckHold` 和 `StackHold`。屏蔽 `GripReady` 预期在 `Panel_1` 的 3000 ms 处超时。屏蔽 `Stacked` 时，第二件读取到 0，走 `DeckHold`，与推演中的支撑状态冲突。屏蔽 `StackHold` 则缺少叠放分支输出。三个反例均预期退出 1。缺线、接反、无效字段等输入错误退出 2。`--block` 只注入离线仿真，不会改变候选包或原生运行环境。

按[原生流程](pipeline.md)运行首轮并独立解包。取得 `records/LayerTransfer.rspag`、`records/first/` 和 `records/reopened/` 后，可在不启动 RobotStudio 的环境复判。

```sh
rsq verify examples/vc/stack.json records/LayerTransfer.rspag
rsq simulate examples/vc/stack.json --candidate records/LayerTransfer.rspag
rsq diff examples/vc/stack.json records/LayerTransfer.rspag records/first/first.json records/reopened/reopened.json
rsq run examples/vc/stack.json --evidence records --out review
RSQ_TEST_VC=records python3 -B -m unittest discover -s tests -p 'test_vc*.py' -v
```

在 `simulate` 的 `--candidate` 后加 `--block Stacked`，可复现第二件误选空托盘分支，预期退出 1。测试还会在临时副本中改动首件未执行的 `THEN` 分支、首跑的下层工件坐标和复开的互斥输出。另有反例逐一删除两轮的生成和启动附件，或改写指针与查询时刻后重算轨迹摘要，再验证[严格验收和历史回看](pipeline.md#只读复判历史记录)的差别。

`verify.grip_program` 取自控制器备份的活动入口，站级程序取自内嵌组件。两轮 `checks[].measured.grip_branch` 来自信号边沿。观察器在 `GripReady` 上升沿独立采集已落件的可见性与世界位置，写入 `history[].supports`，首件为空对象。复判按槽位、工件尺寸和快照复算支撑，与每件末态、`Stacked` 电平、唯一输出脉冲和静止区间比对。脉冲时长允许 75 ms 采样偏差，至少两帧高电平。未取得两轮独立记录时保留原生待验项。

虚拟传感器使用工件位姿，握持输出表示程序等待。实测范围涵盖虚拟站中的信号、停留及随动。两轮报告都保留全机碰撞和连续关节运动待验项。真空压力、吸力、实体传感器响应和安全回路需要另行验证。

[喷涂、检色与码垛联调](line.md)将握持判断与取件前的检色判断组合在同一搬运任务里，并采集全站对象对接触记录。
