# 自建机构的 RobotStudio 6.08 验收

`version=3` 的原生站以一个 `Mechanism` 和一个 `SmartComponent` 执行装配任务。站内的 `RSQ_Process` 读取同一组件中的 `recipe.json`，按仿真时间驱动关节和数字输出。使用米、弧度、秒，采样时钟 `ms` 单独用毫秒。此流程仅涉及站内运动学和数字信号，不连接虚拟控制器，不生成 RAPID。接触验证另见 [MuJoCo](assembly-mj.md)。

## 建站、复开与原件

从仓库根目录运行 `python3 -B scripts/rsq.py`，下文简写为 `rsq`。示例 [SwingGauge](../examples/mechanisms/gauge.json) 调用同目录的 [ProbeAt](../examples/mechanisms/indexer.json)，分别伸出 0.10 m 和 0.12 m，检查到位后才允许采集信号翻转。保留规划与能力文件的原始字节。

1. 执行 `rsq build examples/mechanisms/gauge.json --out first`。控制程序与 MuJoCo 预检通过后会生成全新的首跑目录。`staged` 表示脚本和输入已就绪。
2. 将整个 `first` 目录放到 Windows 交互桌面，在该目录运行下列命令。首条只编译，第二条启动一个新进程。启动记录在 `launch.json`，建站和采样进度在 `build.log`。如果 RobotStudio 显示启动对话框，处理后加载项才会继续。

```powershell
powershell.exe -NoProfile -STA -File .\run.ps1 -Install 'E:\Tools\RobotStudio6.08' -CompileOnly
powershell.exe -NoProfile -STA -File .\run.ps1 -Install 'E:\Tools\RobotStudio6.08'
```

3. 等待 `first.manifest.json` 和 `first.json`，检查 `ok`。首跑包为 `first/Output/SwingGauge.rspag`。退出本次 RobotStudio，保留包和原始记录。回到仓库根目录执行下列命令。

```sh
rsq verify examples/mechanisms/gauge.json first/Output/SwingGauge.rspag
rsq accept examples/mechanisms/gauge.json first/Output/SwingGauge.rspag first/first.json
rsq reopen examples/mechanisms/gauge.json first/Output/SwingGauge.rspag --out reopened
```

4. 在新的 `reopened` 目录运行相同的 PowerShell 命令。复开只编译观察器，目录内应有 `candidate.rspag`、`stage.json` 和观察器源码及脚本。启动前会排查本地 `recipe.json`、`AssemblyProcess.dll` 和已加载的同名驱动。解包目标位于 `reopened/Reopened/`，采样来自打开的站。等待 `reopened.manifest.json`，用 `rsq accept examples/mechanisms/gauge.json first/Output/SwingGauge.rspag reopened/reopened.json` 复验。

`verify` 检查包内驱动入口和资源指纹。独立复开还要核对两轮的工作目录、进程、`run`、包及资源指纹和实测轨迹。单独的 `.rspag`、启动记录或截图都不足以证明完成了两轮执行。

## 装配映射

| 规划项 | 6.08 站内实现与测量 |
| --- | --- |
| `base`、`origin`、`axis` | 以父先子后的次序累乘零位姿态，旋转为 `Rz Ry Rx`。将子系原点和轴向单位点变换到同一个机构坐标系，作为 `AddJoint` 的两个轴点。机构整体再放到 `base` 世界位姿。 |
| `prismatic`、`revolute` | `MechanismBuilder` 创建 `JointType.Prismatic` 或 `JointType.Rotational` 活动关节，调用 `SetJointLimit` 和 `CompileMechanism`。通过子部件的 `GetParentJoint` 实读并校验源顺序与原生轴下标的一一对应，再设置 `home`。 |
| `fixed` | 把实体放到最近的活动祖先或根部件。各逻辑连杆仍有独立的装配坐标，包括共用部件的固定连接。 |
| `box`、`cylinder`、`obstacles` | 由几何中心分别回退局部半尺寸或半高，调用 `CreateSolidBox` 和 `CreateSolidCylinder`。圆柱沿局部正 Z，尺寸为半径和全高。障碍按世界位姿创建单独的静态 `Part`。 |
| `tools` | 每个工具以其 ID 调用 `AddFlange`，固定连杆上的工具归属相应刚体。采样直接读取 `GetFlanges()` 中各个 `GlobalMatrix`。 |
| 控制、联锁与信号 | 规划器把动作、分支和等待展开成离散帧。`RSQ.AssemblyProcess, AssemblyProcess.dll` 在未暂停时应用第 0 帧，后续每次到期最多推进一帧。每次调用 `SetJointValues(q, false)` 后写组件 `DigitalOutput`。下一帧执行前，驱动检查当前帧的全部输出及指定关节的实际读数。 |

6.08 编译机构时会重建部件，普通零件坐标系可能消失。建站时在编译后的关节零位测得每个实体部件的世界矩阵 `P0`。设逻辑连杆装配零位为 `L0`，将固定偏置 `inverse(P0) * L0` 存入机构属性 `RSQ_Link_<id>`。两轮都将当帧原生部件 `Transform.GlobalMatrix` 乘以此偏置，得到 `links[id]`。该读数不依赖每帧目标关节或离线轨迹。`build.log` 中的 `Calibrated` 和 `Link` 行可核对刚体归属与偏置。

## 手动暂停、继续与信号联锁

在 RobotStudio 6.08 中通过“解包并工作”打开新包，选择 `RSQ_Process`，在组件的 I/O 信号中找到数字输入 `RSQ_Hold`。它默认是 `0`，也可以接到站内其他组件的数字输出。规划中的信号名需避开该名称及其大小写变体。已有旧包仍使用自己内嵌的驱动，缺少此输入时可按原流程复开、采样。

1. 启动站内仿真，在运动中把 `RSQ_Hold` 置为 `1`。保持仿真时钟运行。驱动从读到高电平的仿真步起暂停写入关节和输出。若启动前已经置 `1`，连第 0 帧也会推迟。
2. 把 `RSQ_Hold` 置回 `0`。驱动按仿真步累计暂停毫秒数，以扣除暂停时长后的时钟判定下一帧何时到期。已过半个控制周期时暂停，恢复后只需走完剩下半个周期。多次暂停各自累计，期间的帧不会被跳过。
3. 验证时可在探针伸出阶段暂停，记下暂停前后仿真时钟、`Swing`、`Slide` 和 `Acquire`，等几个周期再继续。另一次在 `Acquire=1` 时暂停，检查它保持高电平，继续后仍能完成下降沿和回位。把这组人工记录与自动验收记录分开保留。

驱动每步都把原生数字输出逐一与当前帧 `signals` 比较，暂停或尚未到下一帧也会检查。任何不一致都会锁停，保留现场值，下一帧的关节和信号均不下发。恢复原值或解除暂停都不会清除故障，需要重新启动仿真。输出偏离不会触发换路。故障写入组件 `StateCache["RSQ.Fault"]`，观察器运行时也写入 `build.log` 和 `<mode>.json` 的 `error`，例如 `Output mismatch at frame 1, signal Acquire: expected=0, actual=1, ms=40`。

**自动验收期间保持 `RSQ_Hold=0`。** `RSQ_Hold` 不进入 `frames[].signals` 或 `frames[].inputs`。验收按原定时钟逐帧复算。人工暂停会改变仿真时刻，自动化通过仅表明未暂停时的执行结果。

## 在运行中读取工艺数字输入

`recipe.json` 可带一个顶层 `choice`。例如选择信号为 `PartOK`、采样帧为 `6` 时，`choice.input` 为 `"PartOK"`，`choice.tick` 为 `6`，`choice.high` 存放从第 0 帧开始的完整高电平程序。原有顶层 `frames` 是低电平程序。两套程序使用同一个 `dt`、轴序和完整输出信号集合。`tick` 从 0 计数，至少为 3，且两套程序都要有这一帧。两支在第 0 帧至 `tick` 的关节目标和数字输出必须相同，`tick` 之前的 `guards` 也必须相同。从 `tick` 的联锁开始允许分歧，后续帧数可不同，任选一支可以在 `tick` 结束。

建站时在 `RSQ_Process` 增加可写、可见、初值为 0 且不自动复位的 `DigitalInput`。工艺输入与 `RSQ_Hold` 和输出信号的名字须区分，大小写变体也会判为冲突。独立使用站包时，可在组件的 I/O 面板切换这个输入，或接到其他站内组件的数字输出。驱动只读取工艺输入，既不写它，也不读取首跑或复开模式。未配置 `choice` 时，沿用单一 `frames` 和原有轨迹字段。

驱动在上一帧的输出和关节检查通过、实际进入 `Apply(tick)` 后、写入该帧目标和输出之前读取一次输入。低电平继续执行 `frames`，高电平切换到 `choice.high`。该帧成功应用后，组件在 `StateCache` 发布 `RSQ.ChoiceInput`、`RSQ.ChoiceTick` 和布尔值 `RSQ.ChoiceHigh`。离开 `tick` 前即按选中程序的 `guards` 核对实际关节，随后按该程序的时钟、目标、输出和末帧推进。暂停会推迟尚未到达的采样帧。采样后再变更输入、暂停或恢复都不会重新选择。重新启动仿真会清除上次选择。

自动验收时由独立观察器操作工艺输入。仿真开始前置低，记录第 0 帧后为第 1 帧置高。复开时在记录完 `tick-2` 后拉低。每次写入都在下次单步前完成，按实际应用的控制帧序号安排，与期间的仿真子步数无关。

| 实际记录的控制帧 | 首跑 | 复开 |
| --- | --- | --- |
| `0` | 低 | 低 |
| `1` 至 `tick-2` | 高 | 高 |
| `tick-1` 至所选程序末帧 | 高 | 低 |

观察器逐帧从信号读回 `frames[].inputs`，例如 `{"PartOK":true}`。`frames[].signals` 只含输出。顶层 `choice` 来自组件缓存，例如 `{"input":"PartOK","tick":6,"high":true}`。观察器核对输入波形、采样时刻和锁存结果，用实读分支确定联锁记录及末帧。提前选择、到帧未选择、选择结果改变或与输入不符时验收失败。复开依然只编译观察器，驱动和两套程序均来自同一个包。无 `choice` 时，轨迹省略 `inputs` 和顶层 `choice`。

## 离线检查与证据位置

使用[分拣规划](../examples/mechanisms/diverter.json)时，`run` 在 `low/`、`high/` 分别保留轨迹和判据，两支均通过才可交付。建站和原生归档前也复核两支。首跑及复开分别核对 `build.log` 中唯一的 `Component selection` 行、锁存帧、实读输入与运动。`control` 仅执行当次收到的输入序列。

在仓库根目录使用 .NET 11 SDK 运行 `dotnet run --file scripts/assembly608/OfflineChecks.cs`。检查程序直接编译 `AssemblyProcess.cs` 和 `Contract.cs`，用内存中的关节和 I/O 代替 SDK 对象。测试程序不参与 Windows 建站或复开编译，也不会写入站包。

| 离线用例 | 终端证据 |
| --- | --- |
| 20 ms 周期，暂停两次共 88 ms | 应用时刻为 0、20、88、148 ms，关节检查在 88 ms，脉冲有效时长 20 ms。 |
| 启动前置高 | 暂停期间零次写入，解除后第 0、1 帧在 100、120 ms 应用。 |
| 运行时篡改 `Acquire`，暂停时篡改 `Permit` | 两次都停在第 1 帧，分别报告期望 0 实读 1、期望 1 实读 0。恢复原值后仍停住。 |
| 关节扰动、无暂停和旧包信号集 | 读到 0.011 m 时阻止目标 0.010 m 的采集动作。无暂停时采满 4 帧，末帧检查完成，有无暂停输入的输出集一致。 |
| 第 3 帧选择，采样前后都暂停 | 高支执行 8 帧，低支执行 6 帧。驱动每次启动恰好读取一次工艺输入。采样后反转输入仍走原分支，重新启动后读取新电平。 |
| 第 6 帧选择且所选程序在该帧结束 | 高、低两种选择分别验证，均写入 7 帧并完成对应末帧联锁。 |
| 分支联锁、输出故障和配方反例 | 高支第 3 帧的 `Slide` 偏差阻断后续运动。高支暂停时篡改 `Acquire` 触发锁停。非二值输入和 11 组配方错误均未放行。 |

自动采集保留 `first/` 与 `reopened/` 各自的 `stage.json`、`launch.json`、`build.log`、轨迹和清单。已有 `SwingGauge` 的 6.08 原始记录位于 `../robotstudio-compose-workspace/synthesis/records/gauge/`，包 SHA-256 为 `252163f8a99f065c2665151e31728c9589a5154c212ae7831a3109560be57ea8`。两轮各 164 帧、2 次关节联锁。这组历史包早于暂停输入。后续 `SealAndInspect` 实包另起进程复开，第 7 帧暂停 154 ms 后连续推进至第 8、9 帧。第 9 帧将 `Dispense` 从 1 改为 0，驱动于 624 ms 锁停，恢复信号后连续 7 次观测、共 168 ms 未再推进。该试验由独立观察器操作数字信号，包内驱动与正式验收相同。

## 发布原生交付包

把 `.rspag` 置于两轮目录的共同父目录，执行 `rsq run PLAN --evidence ROOT --out NEW`。即便已有实测记录，也要由 MuJoCo 独立检查规划几何与帧间接触。首次在 Windows 自动执行两轮时用 `rsq run PLAN --install INSTALL --out NEW`，桌面询问仍由操作者确认。`delivery.zip` 仅在接触复核与两轮实测都通过、进程与目录独立且归档前原件未变时发布。最多 12000 个控制帧，原生周期至少 10 ms，配方上限 12 MiB。验收对原生采样时钟与控制时钟逐帧检查，有暂停、缺帧或节拍不符时拒收。

## 记录与失败判定

`stage.json` 绑定阶段 `mode`、本轮 UUID `run`、规划和配方 SHA-256。首跑的 `package`、`component` 为空串，复开必须给出候选包、包内驱动的指纹。`launch.json` 另存实际 `pid`、UTC 启动时间 `started`、阶段文件指纹和程序路径。加载项检查进程身份、空站及本轮目录，复开时还要确认已切换至目标目录中的站文件。

- `<mode>.json` 顶层含 `ok`、`error`、`mode`、`run`、`plan`、`recipe`、`package`、`component`、`name`、`names`、`types`、`limits` 和 `frames`。`types` 与 `limits` 来自原生 `GetJointTypes` 和 `GetJointLimits`，按 `names` 排列。
- `frames[]` 记录已应用的 `index`、仿真时钟 `ms`、原生 `GetJointValues()` 取得的 `q`、布尔 `signals`、`tools`、`links` 和 `guards`。两种世界位姿均为 16 数行优先数组，平移在下标 3、7、11。`links` 包含 `base`。观察器暂停启动并单步推进，读完当前帧才走下一步，以保留单帧脉冲和首尾状态。
- 每个 `guards[]` 含 `joint`、`value`、`tolerance`、`actual`、`ms`、`ok`。`joint` 是 `names` 的零基下标。当前帧生效后、下一帧写入前，驱动再次读取实际关节。检查时刻属于这个交界点，可能晚于当前帧的采样时刻。末帧另走一步完成检查。任一绝对偏差超过容差，驱动锁住当前帧，保留当前关节和输出，记录失败实值和错误。之后的帧不再下发。
- `<mode>.manifest.json` 包含 `mode`、`run`、`plan`、`recipe`、`package`、`component`、`trace`、`log`、`pid`、`started`、`workspace`、`destination`。`trace` 与 `log` 为同目录轨迹和日志的 SHA-256。首跑的 `destination` 为空串。采样失败也会保留已取得的帧和清单，以 `ok=false` 标明失败。

建站、解包或初始化失败时，脚本可能尚未取得有效包和机构。此时检查 `build.log` 的 `FAILED` 行和 `<mode>.json` 的 `ok=false`、`error`，可据此终止等待。缺少清单的运行不用于验收。若日志停在启动步骤，应先核对实际进程和桌面对话框。每次重跑使用新目录，避免旧日志或轨迹覆盖本轮失败。

## 适用范围

原生预检要求规划可执行，控制帧不超过 12000，步长至少 10 ms，配方不超过 12 MiB。机构需能在 6.08 编译并读到零位，活动轴下标可一一映射，法兰集合与工具一致。多分支和多工具沿同一装配树生成，仍需用具体模型核对各支路位姿。超过六轴、非零初始位置、短周期运行及不同 6.08 补丁版本应分别留存两轮实测记录。`SetJointValues` 的结果用于运动学复验，电机动态、负载、碰撞和真实设备节拍需另行验证。

## 真实包几何检查

`rsq verify PLAN PACKAGE` 从规划重新生成配方，核对包内唯一的 `Stations/<站名>.rsstn`。返回的 `geometry` 包含 `PIM.xml` 指纹、基座、障碍物、刚体及其实体、关节和法兰。`world` 是保存站时的 4×4 世界矩阵，平移在最后一列，单位为米。关节 `point` 和 `axis` 在机构零位坐标系内，轴线上任选一点均可表示同一转轴。

检查器沿 `AssemblyRoot`、实例、`PartDef` 和几何流的引用逐一核对。每个 `RSQ_Obstacle_<序号>` 应有一个实体。实体中心可能已写入几何流，即使 `ComponentInstance.Transform` 为单位矩阵，障碍物也可以远离原点。检查器将实例变换与实体局部变换相乘，比较完整旋转和平移。固定连杆的实体按建站规则并入最近的活动祖先或 `base`。机构还要核对基座、连杆初始变换、零位标定、DH 关节树、轴线、类型、限位、保存关节值、法兰归属和两处法兰变换。

尺寸取自 RobotStudio 6.08 写出的 ACIS 28 `GeoDataStream.sab`。箱体取 `abb_primitive_size` 的三个全长，圆柱取两个相等的半径分量和全高。检查器核对平面、圆柱侧面和包围盒，沿每个平面的边界检查直线或圆周、顶点及其引用，再按 `PersistentGfxID` 关联 `GfxDataStream.gfx` 中以毫米存储的网格顶点。圆柱按局部半径与端面检验，避免分段网格的包围盒低估直径。实体尺寸和世界矩阵逐项绝对容差为 `1e-8`。网格容差取 `1e-7` 米和该实体最大顶点坐标绝对值（米）的 `2e-7` 倍中较大的值，以容纳单精度舍入误差。

此检查限于本建站器生成的箱体和圆柱。缺少尺寸属性、几何流或引用不明确时验收失败。外部库件、自由曲面、布尔加工件和未知二进制布局没有可用的尺寸证明。检查未覆盖全部 ACIS 拓扑、材质和渲染属性。运动过程中的接触和轨迹仍需由 MuJoCo 复判和两轮原生采集分别验证。

在仓库根目录运行以下命令复核真实包。障碍位移、旋转、尺寸、几何流和机构参数的变异均在内存中构造。

```sh
RSQ_TEST_ASSEMBLY=../robotstudio-compose-workspace/synthesis/records python3 -B -m unittest discover -s tests -p test_assembly_station.py -v
```
