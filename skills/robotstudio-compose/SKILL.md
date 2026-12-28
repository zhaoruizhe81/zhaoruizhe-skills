---
name: robotstudio-compose
description: 用 rsq 设计机器人机构、生成控制程序、组装仿真工程并复验。适用于装配树、正逆运动学、机械拓扑生成、闭环传动、机构与工艺联合搜索、传感反馈、PID、力控、阻抗控制、能力发现与复用、连续碰撞、MuJoCo 刚体和夹持动力学、独立验收与隐藏工况盲测，以及 ABB RobotStudio 6.08 的 Mechanism、SmartComponent、.rspag、.rsstn、.rslib、STEP、RAPID、原生建站、生产线联调、盘点、返修与复开。也支持移动导航、激光定位建图、多机交接、信号联锁、表面加工、视频与 Word 报告。
---

# 机器人任务编排与工程复验

先写清收件人打开工程后应该看见什么，再把设备、坐标、动作、信号和验收条件编排到同一份 `plan.json`。按用户要求选择入口。仅查站位时，给出原站与待核站的坐标对照即可。

手册中的“仓库根目录”指本技能的 `SKILL.md` 所在目录。已为本技能配置全局 `rsq` 时，优先直接运行 `rsq`。其他环境先按[快速开始](README.md)激活虚拟环境，在技能根目录用 `python3 -B scripts/rsq.py` 代替 `rsq`。示例路径相对于技能根目录。

使用 Python 3.10+，规划命令需要 `jsonschema` 4.18+。通用项目按[平台指南](references/platform.md)安装依赖。ABB 原生建站与播放需要 Windows 交互桌面、RobotStudio 6.08 和 RobotWare 6.08。测试环境及未覆盖项见 [实测记录](TEST-RECORDS.md)。

每条命令输出 JSON，`--report 新文件.json` 留下完整报告。退出码 0 表示当前步骤成功，1 表示判据未通过，2 表示输入或执行错误。`status=staged` 只表示已生成运行目录，`launched` 只表示进程已启动。

## Agent 统一入口

面对已有规划，先 `rsq discover --unified` 查询后端，再用 `rsq model PLAN --out cell` 取得对象 ID、世界位姿、任务、信号读写方、判据和可改字段。保存 `fingerprint`，用它和 `--changes` 修改副本。`rsq execute cell` 默认只推演，`--action preflight` 做执行前检查。按 `capabilities.routes` 选择 `run`、`stage` 或 `audit`，详见[统一工作站模型和执行接口](references/workcell.md)。交付前同时检查 `backend`、`delivered`、`pending`，遇到失败先看 `first_unmet`。

## 选择入口

| 请求 | 从哪里开始 | 交付依据 |
| --- | --- | --- |
| 选结构、轨迹、程序时序和工艺参数 | `rsq design REQUEST --out DIR` | [预算内联合搜索、落选原因与需求复验](references/synthesis.md) |
| 给出连接和约束，求解闭环、齿轮、带或丝杠 | `rsq topology SPEC --out DIR` | [回路闭合、传动和插补误差](references/topology.md) |
| 研究夹爪打滑、限力、重力和释放支撑 | `rsq dynamics SPEC --out DIR` | [物料自由运动和接触力](references/dynamics.md) |
| 传感器反馈、动态分支和在线决策 | `rsq control PLAN --stream --out DIR` | [逐拍输入、停机与重放](references/feedback.md) |
| 跨工程保存、查找和复用行为 | `rsq ability REQUEST --store STORE --out DIR` | [提取、注册、版本锁定与重新认证](references/skillshelf.md) |
| 由运动需求生成关节、分支和传动 | `rsq morphology`、`rsq audit-morphology` | [候选搜索与复算](references/morphology.md) |
| 从传动尺寸核对装配、强度与制造余量 | `rsq fabrication`、`rsq audit-fabrication` | [传动几何与工程筛选](references/fabrication.md) |
| 同时验证执行器、负载、传动、接触和传感反馈 | `rsq coupled`、`rsq audit-coupled` | [v4 闭环](references/coupled.md)、[刚体](references/rigid.md)、[伺服与感知](references/servo.md) |
| 按相机新读数跟随、避障、诊断与恢复 | `rsq coupled examples/online/crossing.json --out DIR` | [逐步重规划与故障对照](references/online.md) |
| 标定夹具接触参数，检查形变与载荷 | `rsq compliance`、`rsq audit-compliance` | [标定与柔性接触](references/compliance.md) |
| 用执行轨迹和接触力复核工艺效果 | `rsq quality`、`rsq audit-quality` | [喷涂、焊接、打磨和装配](references/quality.md) |
| 从多份任务发现能力并用新任务复测 | `rsq mining`、`rsq audit-mining`、`rsq ability` | [抽象、定点故障与复用](references/mining.md) |
| 用失败反馈生成控制程序并迁移到其他机构 | `rsq invent`、`rsq audit-invent` | [策略生成、对照和留出试验](references/invent.md) |
| 独立验收控制、动力学或拓扑 | `rsq rubric` 及 `rsq examine` | [原题条款](references/challenge.md)和[批量盲测](references/batch.md) |
| 固定工程门槛，改变输入并检查输出因果、传动及接触 | `rsq batch-lock`、`rsq batch` | [严格批次验收](references/strict.md) |
| 冻结设备、隐藏扰动、检验跨域交卷及错误工程 | `rsq trial-lock`、`rsq trial`、`rsq audit-trial` | [闭环试卷](references/trials.md) |
| 仅给自然语言题面，独立设计并接受隐藏工况考查 | `rsq exam-lock`、`rsq exam`、`rsq audit-exam` | [开放题面与逐条复验](references/openexam.md) |
| 在 RobotStudio 运行中读取输入并改变工艺 | `native_choice` 或 `process.grip_check` | [自建分拣机构](references/assembly-native.md)或[ABB 虚拟控制器两层握持](references/vc.md) |
| 双臂生产线、检色分支与全站碰撞采样 | `rsq preflight examples/line/inspection.json --out DIR` | [两轮联调、碰撞对象及采样边界](references/line.md) |
| 双臂共用气路、动态抢占、交期与采样间碰撞 | `rsq factory examples/factory/dispatch.json --out DIR` 和 `rsq audit-factory PLAN DIR` | [多机器人调度与区间复核](references/factory.md) |
| 自建连杆、关节和工具，生成原生机构 | `version=3` [装配树](references/assembly.md)及[控制程序](references/control.md) | [MuJoCo 接触](references/assembly-mj.md)及[6.08 机构站两轮实测](references/assembly-native.md) |
| 新控制能力的注册、发现与复用 | `rsq discover --kind assembly --module LIB` | `certify` 留下正反例，`run` 与 `audit` 校验模块字节及各次调用 |
| 看原站、判断方向或型号 | 只读盘点和坐标比对 | 对象、数值、单位和同视角图 |
| 读设备库、关节限位或工具 | `rsq equipment FILE` 或 `rsq equipment DIR` | [设备来源、单位、指纹和待校准项](references/equipment.md) |
| 依据原题独立评分 | 编排前用 `requirements` 固定原文，运行后用 `judge` | [逐条实测与未覆盖原文](references/requirements.md) |
| 同一搬运任务验证两种后端 | `rsq bridge PLAN BINDING --out DIR` | [通用工程、原生任务和两轮对照](references/bridge.md) |
| 跨设备任务、导航、表面作业、视频或说明书 | `rsq discover`，编排 `version=2` 项目 | 原始规划、MJCF、逐帧仿真、复验过的 `project.zip`，可附媒体 |
| 新建 ABB 工作站 | `rsq capabilities`，规划验收条件，先做[离线预检](references/preflight.md) | 原生站、运行记录、最终包重开记录 |
| 修改已有站 | 先 `inspect`。静态零件用 `patch` 预览，绑定规划的工艺站用 `replan` 分析改动 | 原件指纹、未改对象对比、受影响动作及复验结果 |
| 仅验收或排错 | 从实际待交付包解到空目录 | 第一处失败、相关任务和信号、未覆盖项 |

## 机构设计与控制扩展

按要验证的物理量选入口。通用 `version=2` 搬运复验[持件扫掠与释放支撑](references/payload.md)。自建 `version=3` 按受控轨迹检查关节和几何，未证实的帧间接触会阻止交付。双指盒件专项用 `dynamics`，自定义夹具、自由负载与电机闭环用 `version=4`。`control` 可在运行中读入新数据，显式 `--realtime` 才按本机单调时钟调度。

只有目标和约束时，先保存需求原件和 SHA-256。`design` 从三移动轴 XYZ、回转加双移动轴 RPP 中搜索。若需要不同的拓扑，按[装配树](references/assembly.md)定义固定、转动、移动关节和工具，直接编排 `version=3`。生成新模块时把控制逻辑、参数和局部检查一起放进独立 JSON 文件，在任务中按相对路径和指纹引用。

```sh
rsq design examples/synthesis/strip.json --out design
rsq audit-design examples/synthesis/strip.json design
rsq certify examples/mechanisms/gauge.json --block Acquire --out probe-check
rsq run design/plan.json --backend mujoco --out machine
rsq audit design/plan.json machine/project.zip --backend mujoco
rsq build design/plan.json --out first
```

新程序要复用选定的机械结构时，在搜索目录外另存一份规划，仅更改 `program` 和 `modules`。运行 `rsq audit-design REQUEST design --control alternate.json --fingerprint HASH`。它会重做搜索，核对机构和验收条件不变，再按原始需求复验新轨迹。用模块时还应验证正常调用及信号故障。

自建机构 `run` 默认做 MuJoCo 接触复核，显式 `--backend kinematic` 只供预览。原生 `build` 和两轮归档前也检查接触。按[原生验收](references/assembly-native.md)执行并独立重开。将包与两轮目录置于 `records/`，用 `rsq run design/plan.json --backend mujoco --evidence records --out verified` 归档，再用 `rsq audit-design examples/synthesis/strip.json design --evidence records --fingerprint HASH` 从原始需求核对实测动作。改编控制后用新规划建站、归档，复验时加 `--control`。自建机构使用站内数字信号与包内驱动，运行已编译的控制轨迹，可暂停、恢复及故障锁停。需要虚拟控制器或 RAPID 时走下方 ABB 工艺站流程。视频及 Word 自动交付目前用于 `version=2`。

## 通用项目篇

先把题目拆成设备、约束、任务、可验证的结果和交付格式。查 `rsq discover --kind mobile`、`rsq discover scan` 或 `rsq discover --schema`。按[对象与动作契约](references/platform.md)组装规划，保持米、秒、弧度。以规划表达换题差异，缺少底层能力时声明缺口，保留原验收条件。

有指定题面时，先 `rsq requirements BRIEF --out frozen.json`，普通自然语言另带 `--rules RULES` 并逐条引用原文。独立留存 `fingerprint`，工程生成后执行 `rsq judge BRIEF frozen.json PLAN PROJECT --fingerprint HASH`。一句可能有多项约束。检查 `coverage.issues`、`coverage.manual` 和 `scope_complete`，`covered_passed` 只确认已列规则通过。多件同时持有、互斥排队或信号环路见[双臂并发与反例](references/coordination.md)。

```sh
rsq lint examples/platform/interior.json
rsq simulate examples/platform/interior.json
rsq run examples/platform/interior.json --backend mujoco --media --out interior-run
rsq audit examples/platform/interior.json interior-run/project.zip --backend mujoco
```

- [导航与建图](references/navigation.md)说明已知起点、先验、激光与里程计、误差和避障边界。[表面加工](references/surface.md)说明任意平面的行扫、孔洞、遮挡和剂量复算。
- [MuJoCo](references/mujoco.md)用于运动学积分与接触复算。[媒体](references/video.md)从本次轨迹生成。报告中的设计依据、选型、假设写入规划，实测值由程序填入。只交付已通过的运行。不要把 MJCF 改后缀交作 `.rspag`。
- `--retry` 只尝试规划内的备选参数。失败时读取 `run.json` 和相应 `pass-N/verdict.json`，核对首错、故障时刻和设备。新方案另建目录，不覆盖失败证据。

以下章节专用于 ABB 原生工程，按原生规划约定使用毫米、度与毫秒。

## 只读盘点与坐标比对

```sh
rsq inspect ref.rspag --report ref.json
rsq compare ref.rspag new.rspag --anchor feed=infeed --anchor end=outfeed --object arm=picker --object feed=infeed --object end=outfeed --svg layout.svg --report layout.json
```

对象名按两边 `inspect` 的结果填写，重名改用 `@ID`。零锚点用世界系，一个用该对象的原点和偏航，两个用首点到次点的水平投影。锚点只负责对齐，需检查型号和距离的对象另列 `--object`。`toward_end_mm` 为基座前向轴上到第二锚点的有符号投影。正值说明该锚点在前半平面。锚点取模型原点，核对它与实际出料口的偏置。库路径相同只证明引用一致。

1. 记录目标 RobotStudio 和 RobotWare 版本、原件指纹、设备库型号、控制器与任务映射、工具、组件和随附模型。区分必须保留的结构与只供参考的外观。先只读检查包内容，单独核实外部引用和嵌入组件来源。
2. 递推父子变换得到世界位姿。用输送线起点到终点定义正向，以工位约定定义左右。取机器人基座到出料端的向量，与基座前向轴做点积并计算夹角。结合沿线位置和横向偏移判断是否站错边或朝反方向。机械臂最后停在哪一侧只说明当前姿态。
3. 对照库件来源和实际几何。托盘以有效放置面定位，输送机测滚筒或皮带工作面，工具按法兰安装偏移和 TCP 核对。模型包围盒可能包含护栏和支脚。只有截图时标出待测尺寸，避免把透视估计写成原站坐标。

## 编排 `plan.json`

先用 `rsq capabilities` 查询条件、参数、失败原因和验证范围。把题目拆成对象、动作、信号和可观察的结果，按 [字段说明](references/plan.md) 在新目录写规划。将自选值写入 `assumptions`，独立声明 `cases`，避免把生成器算出的点直接当成验收答案。

- [中转再抓](examples/relay.json) 展示了如何串联两次 `transfer`、插入延时并用 `release.via` 指定必须经过的中转台。
- [分控混喷](examples/mixed.json) 和 [单控双任务](examples/shared.json) 展示了批次分支、握手和两种控制器拓扑。按 `spray` 断言分别检查跳喷和喷涂件。
- [STEP 工件](examples/cad/cad.json) 展示了如何引用带指纹的模型，并用 `watch` 指定关节采样阈值和碰撞对象对。
- [单机搬运](examples/single.json)、[双机八件](examples/dual.json) 和 [双机两件](examples/variant.json) 使用兼容写法，验收已有包时保留原规划字节。

```sh
rsq lint plan.json
rsq simulate plan.json
rsq preflight plan.json --out trials
rsq simulate plan.json --candidate candidate.rspag
rsq simulate examples/dual.json --block SprayDone
rsq selfcheck
```

`simulate` 单次检查支撑、固定体相交、可达性、干涉、持件和节拍。按 `first_unmet` 修改规划副本，保留验收要求。`preflight --try-clear 1500 1375` 比较全部允许高度。`--search choices.json` 可同时比较基座、路径点、速度与净空。只使用 `trials/run.json` 中 `selected` 指向的候选。若为 `null`，核对硬失败和时限风险。启动 Windows 前查看 `warnings` 和 `pending`。详见[离线预检](references/preflight.md)。

生成包后加 `--candidate`，回读包内程序、关节目标、工具、信号、连接和站级指令。缺失动作不得由规划补齐。阻断 `SprayDone` 的示例预期退出 1。也可单独加 `--fault late-reset`、`--fault vacuum-loss` 或 `--fault handoff` 做故障对照。实际耗时及可达性以原生运行记录为准。

| 字段 | 必须说清的内容 |
| --- | --- |
| `target`、`assets` | 软件版本、运行依赖、原站和库件来源、模型单位 |
| `frames`、`layout` | 父坐标系、位置与旋转顺序、基座朝向、工装、TCP、工作面和槽位 |
| `controllers`、`tasks`、`points`、`io` | 机器人、控制器、任务、入口、动作与点位，信号方向、初值与复位条件 |
| `process`、`cases` | 工件身份、工艺先后、批次和目标、异常分支、验收条件与取证点 |

统一规划单位为毫米、度、毫秒，在适配现场工程时显式换算。离线核对引用、信号生产者和消费者、托盘容量、工件顺序及等待条件。缺少安装环境时交代能确认的范围，保留运行待验项。

## 建站与返修

有 Windows 交互桌面时优先用 `rsq run plan.json --out trial --install 'E:/Tools/RobotStudio6.08'` 跟踪全程。安装根目录按现场调整，遇到组件提示先核实来源。跨机采集或仅复验时用 `rsq run plan.json --out review --evidence records`。见 [分阶段运行](references/pipeline.md) 的目录约定与失败恢复。

需要单步诊断时按以下顺序执行，取得实际候选包后再执行 `verify` 和 `reopen`。

```sh
rsq doctor plan.json --out preflight
rsq build plan.json --out first
rsq verify plan.json candidate.rspag
rsq reopen plan.json candidate.rspag --out replay
```

每次 `--out` 指向尚不存在的路径。按 [Windows 运行与排错](references/run.md) 在目标机依次执行各目录的 `run.ps1`，或在 Windows 上给命令追加 `--install`。先完成建站并从 `first/Output/` 取得本次候选包，再执行后两条。`verify` 和 `reopen` 只支持本工具按该规划生成的包。对未知来源文件先用 `inspect`，静态检查通过也不代表组件代码可信。

当前支持一台搬运机和可选的一台喷涂机，双机可分控或同控双任务。输送使用两段沿负 X 的 `Conveyor Guide 400`，一次调度一个工件。其他设备和并发方式先查能力清单，列出未覆盖项。

按 [局部修改与重算](references/repair.md) 选择返修路径。`rsq patch old.rspag changes.json` 预览静态展示零件的依赖和位姿差异，加 `--out new.rspag` 写入副本。仅含顶层本地零件的单站可用 `rsq probe old.rspag changes.json new.rspag --out readback` 准备独立解包，运行后以 `--evidence readback` 核对全部零件。涉及控制器、嵌入代码或未知依赖时保留阻断报告。

`rsq replan old.json old.rspag revised.json` 比对绑定的原规划和新规划，加 `--out revision` 生成新站运行目录 `revision/first`。重建不会继承原包中规划以外的自定义内容。需要保留这些内容时先盘点，列明还需单独处理的对象。

1. 在目标 Windows 环境核对版本、库件、导入能力和虚拟控制器。新建时使用独立工作目录。返修时只改副本，保留未涉及的对象和连接。原站单控多任务与多控单任务分别建模。
2. 先装配设备和工具，保存并回读布局。核对输送段交接、取放面、工具相对法兰的平移与旋转。基座、工作面或工具变化后重新求解所有相关点，包括接近、抬升和撤离。
3. 在虚拟控制器中装载并编译 RAPID，核对 EIO、组件连接、程序指针及仿真入口。先跑一件，观察到位、加工、抓取、随动、释放、应答复位，再跑全批。若采用颜色变化模拟喷涂，注明验收范围为工艺时序和颜色表现。
4. 卡住时按工件 ID 找最后一个已完成事件，核对下一等待信号的两端、任务状态及超时。记录首个异常。点位逆解、轨迹执行、碰撞检测分别留证。

## 独立复验与交付

```sh
rsq accept plan.json candidate.rspag first/first.json
rsq diff plan.json candidate.rspag first/first.json replay/reopened.json --report result.json
rsq package plan.json candidate.rspag first/first.json replay/reopened.json --out delivery.zip
```

`package` 会重新验收两轮记录，只收录原生包和中文打开说明。每轮保留 `stage.json`、`launch.json`、同名 `.manifest.json`、`build.log` 和轨迹。旧件缺证时用 `accept --historical` 或 `diff --historical` 查看已有记录，交付需重新生成并采集。图证需要时单独交付复开目录下的 `reopened.png`。若 `first_unmet` 有值，沿 `piece` 和 `case` 查采样，未采到的动作保留待验。

1. 对实际候选 `.rspag` 计算指纹，另开会话解包到空目录。只加载来源已核实的组件，等待各虚拟控制器连接、任务就绪再播放。复验期间保持包内程序和接线原样。
2. 按工件复查信号顺序、工具随动、释放后位置与朝向、颜色、数量、层高和槽位唯一性。用实测位姿与规划要求比对。只看完成计数会漏掉错放、叠放和工具悬空。
3. 分开记录离线检查、首次运行和交付包重开。每项附预期、实测、通过或失败或待验、证据路径。缺少事件记录时保留待验。若解包后需要补程序或改接线，回到副本修复，重新打包再验。
4. 交付复验过的原生包、打开方式、运行依赖和约定证据。外层 ZIP 解开后再比对原生包指纹。源码按需另交。虚拟站验证只覆盖本次仿真条件。
