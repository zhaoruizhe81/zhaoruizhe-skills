# 规划字段与建模约定

用 [Schema](../plan.schema.json) 检查结构，再运行 `lint` 检查字段之间的关系。规划 SHA-256 取原文件字节，换行或空格变化也会让旧包与证据失配。保留实际生成时的规划副本。

## 坐标和资产

- `target` 把两项版本都设为 `6.08`。`name`、对象名、控制器名与过程入口采用字母起头的 ASCII 标识符，最多 31 字符。保留 `world`、`Panel_*`、`*_stand`、`SprayPalletProcess`。
- `assets` 可写 ABB Library 相对路径并省略 `.rslib`，也可写长宽高 `[x,y,z]` 生成实体。仅工件和吸具可使用 STEP，写成 `{"step":"assets/part.stp","size":[600,400,250],"sha256":"文件的64位小写十六进制指纹"}`，路径限定在规划目录内。工件原点取顶面中心，吸具取接触面中心，局部 +Z 指向法兰。首跑导入时核对尺寸和原点。工件在两轮播放前都要测量包围盒和顶面中心。已有[工件实测样例](../examples/cad/cad.json)，STEP 吸具仍需现场验证。
- `frames` 和 `layout` 的 `pose` 为 `[x,y,z,yaw]`，先绕局部 Z 轴转动，再在父坐标系平移，沿父链合成到世界。长度毫米、角度度、时间毫秒。`layout` 中机器人给基座，托盘及输送机给转向后包围盒的顶面中心。正高度的机器人自动补 550 × 550 mm 支座。工具由法兰确定位置，`piece` 由工序确定位置。
- 例中输送机外框长 3033 mm，中心距 3043 mm。护栏最高 945 mm，滚筒 `surface` 是世界高度 775 mm，工件高 250 mm，所以工件顶面走在 1025 mm。建站时沿库件中心线向下发射 240 条射线核实工作面。其他输送机需扩展适配器。
- 取件工具 `tcp` 等于吸具高度，喷枪 `tcp` 取 `library`。示例中的灰色箱体吸具仅表示几何和吸附关系。

## 工位、任务与信号

先运行 `rsq capabilities`，或用 `rsq capabilities transfer` 看单个动作的输入、结果与证据。写新规划时，用 `controllers` 将实例 ID 映射到 `{"name":"PickVC"}`。在 `tasks.pick` 和可选的 `tasks.spray` 里分别指定 `controller` 实例 ID、`robot` 与 `tool` 布局名、`task`、`entry` 和 `actions`。入口需避开 RAPID 保留字、信号、内置速度、生成的点名及工具名。

[分控](../examples/mixed.json) 时每个实例使用 `T_ROB1`。[同控](../examples/shared.json) 时两个任务引用同一个实例 ID，搬运使用 `T_ROB1`，喷涂使用 `T_ROB2`，入口不同。实际备份须能回读两个机械单元、各自的运动规划器和任务程序。共享控制器上的 `spray.diPart`、`spray.doDone` 分别映射为 `diPaint`、`doPaintDone`。规划仍用逻辑端口名。

`io` 每对从发送端指向接收端。`pick.diPart` 接收 `PickReady`，`pick.doVac` 和 `pick.doDone` 分别写 `Vacuum` 和 `PickDone`。喷涂角色对应 `SprayReady → spray.diPart`、`spray.doSpray → SprayOn`、`spray.doDone → SprayDone`。端口前缀跟任务角色走，改实例名无需改线。每个输入只有一个写入方。

旧规划可将 `name`、`robot`、`tool`、`task` 和 `entry` 写在 `controllers.pick`、`controllers.spray`，由编译器展开默认任务。站级工艺在 `process.actions` 和旧版 `process.steps` 中二选一。两种写法均产生同一格式的 `actions.json`，包含指令、世界系目标点、逐件分支和步骤索引。

## 编排动作

每步给同层唯一的 `id`、`op` 和下表参数。`actions` 中的顺序就是该任务的顺序。按批次逐件展开，喷涂任务只为需喷涂的工件展开。一次仿真中各任务通过信号同步。站级动作同一时刻只调度一件。

| 位置 | `op` 及参数 | 作用 |
| --- | --- | --- |
| 通用 | `repeat` 给 `count`、`actions`，`when` 给 `spray` 布尔值和 `actions` | 有界重复 1 至 32 次，或按该件是否喷涂展开分支。最多八层，每个任务最多 12000 条底层指令。 |
| 通用 | `delay` 给 `ms` | 延迟后续动作，按仿真毫秒计。 |
| 控制器 | `joint`、`linear` 给 `point`、`speed` | `MoveAbsJ` 或 `MoveL`，采用 Schema 中的 RAPID 速度档位，单位 mm/s。到点停稳。 |
| 控制器 | `wait`、`set` 给 `signal` 和 `value`（0 或 1） | 等待 `diPart`，或写本任务 DO。`wait` 可加 `timeout_ms`，显式超时编成 `WaitDI` 的 `MaxTime`。 |
| 搬运 | `grip`、`release` | 在已到达的点置位、复位 `doVac`。真空命令与工件是否实际随动分开检查。 |
| 搬运 | `transfer` 给 `from`、`to` | 接近、下降、吸附、停留、抬升、转移、下降、松开、停留、撤离。中转时串联两次，也可用底层动作逐步编排。 |
| 工作站 | `convey` 给 `segment` | `feed` 从来料位到喷涂位，`transfer` 从喷涂位到取件位。 |
| 工作站 | `exchange` 给 `task`，可给 `timeout_ms` | 等待 Done 为 0，置 Ready，等 Done 为 1，撤 Ready，等 Done 归零。默认每次等待沿用对应判据时限。 |
| 工作站 | `complete` | 取放结束且联锁复位后按件计数，每件只执行一次。 |

`pick` 为取件点，`slot` 随工件及托盘槽号变化。中转台按 `layout` 名引用，目标是台面中心上方一个工件高度。`start`、`end`、`above` 用于喷枪。还可以用 `points` 添加命名点，例如 `{"rest":{"frame":"tray","xyz":[0,0,900]}}`。这里的 `frame` 引用世界 `world` 或有位姿的设备。每个点另有同名加 `_clear` 的点，XY 不变，Z 取世界高度 `process.clear`。

`actions.json` 的 `tasks.pick[i]` 与 `steps.pick[i]` 一一对应，后者给出工件序号和步骤路径。重复次数和展开的指令序号从 1 开始。`simulate` 的 `timeline` 使用同一编号。`ms` 按输送、显式延时和直线运动耗时下界推进，`estimate_ms` 另计关节段的名义耗时。见[离线预检](preflight.md)。实际运动耗时和可达性由原生运行确认。

## 工序与判据

可选的顶层 `watch` 见 [STEP 工件样例](../examples/cad/cad.json)。`pairs` 声明 1 至 32 对不同的布局名，忽略顺序去重，暂不包含动态 `piece`。`max_step_deg` 为相邻采样任一轴的最大角差，范围 (0, 180]。`max_gap_ms` 为 1 至 500 的整数。声明后必须取得两轮指定对象对的检测结果、各机器人六轴角度和覆盖仿真区间的采样。缺采、碰撞或超限均不通过。未声明时交付判据不含这项检测。

| 工序 | 事件和点位 |
| --- | --- |
| 单机 | `pick → place`。灰件初始位于 `pick`，依次观察 `PickReady`、`Vacuum`、`PickDone` 和复位。 |
| 双机 | 在搬运前增加 `feed → spray → transfer`。`feed`、`paint`、`pick` 均为工件顶面中心世界坐标，保持 Y、Z 相等，X 递减。`travel_ms` 指前后两段的运动时间。 |
| 喷涂 | 相对 `paint` 中心沿 X 方向扫过 `stroke`，喷涂高度加 `gap`，接近点再加 `lift`。`SprayReady` 后开启 `SprayOn`，结束应答 `SprayDone` 并复位后才进入取件。颜色变化表示喷涂。 |
| 码垛 | `clear` 是搬运时的世界撤离高度。`grid` 为托盘局部 X 列数、Y 行数、层数，`pitch` 为 XY 中心距。槽位居中，先列再行再层。工件保持世界零偏航。 |

`batches` 按顺序指定 `tray`、`count`、`color`。单机只搬运灰件，颜色填 `#D3D3D3`。有喷枪时默认喷涂，喷涂色必须异于底色。跳喷批次设 `spray:false` 并保留灰色，仍走完两段输送。可用 `when` 包住喷涂握手。同一托盘跨批次续用槽号，合计最多 32 件。托盘偏航取 90° 的整数倍。检查槽位容量、工件是否越界或相互重叠。几何可放下不保证机器人可达。

每个 `case` 采用唯一 `id`、`object=piece`、`evidence=trace` 和仿真 `timeout_ms`。搬运断言 `expect=release` 给出 `mm` 和 `deg`。按需求独立声明 `via` 中转台名数组，最多八次中转。每次中转要观察释放、停留、工具撤离、再次吸附。同一件的释放次数是 `len(via)+1`，最终完成数仍为 1。双机再列一条 `spray`，逐件核对喷涂或跳喷。喷涂超时从该件首帧到取件就绪，搬运超时从取件就绪到完成信号复位。喷涂停位沿用释放位置容差，`spray` 不接受 `mm`、`deg` 或 `via`。
