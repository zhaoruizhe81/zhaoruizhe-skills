# 在启动 RobotStudio 前检查规划

适用范围为 RobotStudio 6.08 原生规划。离线使用 Python 3.10+ 与 `jsonschema>=4.18`，无需 Windows、MuJoCo 或已有运行记录。从技能根目录运行 `python3 -B scripts/rsq.py`，下文简写为 `rsq`。`version=2` 项目另按[通用平台指南](platform.md)运行。

## 先定位，再试算

```sh
rsq capabilities preflight
rsq simulate plan.json --report prediction.json
rsq preflight plan.json --out trials --try-clear 2100 1375
```

`simulate` 做一次推演。需要保留多次尝试或选择备用高度时用 `preflight`。输出目录必须全新。先读 `trials/run.json`，再按 `attempts[].report` 查看每轮的 `preflight.json`。

1. `pass-0/plan.json` 逐字节保留原规划。遇到 STEP 时一起复制规划目录内的相对路径文件，复核指纹。
2. `--try-clear` 列出允许尝试的 `process.clear`，单位为世界坐标 Z 高度，mm。最多给 16 个正数，跳过重复值。所有方案都跑完，未给备选值时只做首轮。
3. 通过硬判据且没有 `time_risk` 的候选才有 `eligible=true`。依次比较告警出现总次数、名义耗时、改动字段数和试算序号，均取小者。`selected` 是相对 `trials/` 的路径。只有通过的规划及其配套文件送去建站，后续验证也用该份规划。
4. 各轮规划和报告单独保留 SHA-256。若所有候选都被阻断，`status=blocked`。若有候选仅因时限风险未入选，`status=review`。两种情况均返回 `selected=null` 并退出 1。单次 `simulate` 和直接 `build` 保留估时告警，只有硬失败阻断建站。

例如，将 [single.json](../examples/single.json) 的副本中 `process.clear` 调至 3000。上述试算在 3000 和 2100 mm 时均给出 `pick / Panel_1 / move.1 / j1` 不可达。第三轮选中 `pass-2/plan.json` 的 1375 mm，下一步运行 `rsq build trials/pass-2/plan.json --out first`。

## 组合搜索

只对题目允许调整的参数提供候选。用 `rsq preflight plan.json --out trials --search choices.json` 比较有限组合。下例假定规划显式声明了 `points.approach` 和 `tasks.pick.actions` 中 `id=first` 的直线或关节动作。

```json
{
  "clear": [900, 800],
  "bases": {"picker": [[10, 10, 0, 2]]},
  "points": {"approach": [[-2150, 0, 1200]]},
  "speeds": {"pick/first": [200, 500]}
}
```

`bases` 是机器人在原参考系中的完整 `[x,y,z,偏航角]`，单位 mm 和度。`points` 只接受已有自定义点，原参考系不变。`speeds` 使用 `任务/动作/子动作` 路径，在展开前修改以 mm/s 表示的显式 `speed`。宏内隐式速度、起点、放置台、工件、超时和判据不在搜索空间内。每个维度包含原值，再加最多 16 个候选，去重后组合上限 256。`clear` 与 `--try-clear` 只用一处指定。若原规划本身不满足字段或语义契约，先修复输入。某个候选无效时保留 `invalid` 记录并继续。

候选相对最优只针对给定范围和当前排序规则。基座或自定义路径点移动会改变相对坐标，入选后要核对实际工艺要求、警告和未验证项。尤其要检查题目中是否已限定某个路径点的位置。

## 如何读报告

| 字段 | 含义与下一步 |
| --- | --- |
| `status`、`delivered` | `prechecked` 允许继续建站，`blocked` 需修正规划。两者均为 `delivered=false`。原规划格式或包回读错误退出 2，已执行的判据失败退出 1 |
| `first_unmet` | 先看 `piece`、`task`、`step`、`reason` 和 `suggestion`。几何错误另有世界坐标 `at_mm`、目标或障碍名。时钟错误列出窗口、下界和限值 |
| `timeline`、`events` | 按动作展开，`ms` 采用下界时钟，`estimate_ms` 为名义时刻。`events` 记录上升沿和逐件完成。失败时只报告推演到的前缀 |
| `windows` | 每次可求值的受限等待和工艺窗口分别对比 `minimum_ms`、`estimate_ms`、`limit_ms`。只在能证明下界超限时拦截 |
| `scene`、`robots` | `scene` 按自身 `units` 使用米和弧度。`robots` 给出基座、TCP、六轴限位、目标、来源和正解偏差，采用毫米和度。`modeled=false` 的机械臂缺少运动学验证 |
| `coverage`、`stack` | 查看实际采样、扫掠、输送和释放数量以及整盘支撑检查。部分失败的轮次可能尚未执行整盘检查 |
| `warnings`、`pending` | 前者按风险合并，保留首处和次数。后者列出需补核的模型、控制器和现场证据。即便两者都没有碰撞告警，仍需做原生验收 |

## 运动和时间的依据

- 使用与建站相同的 `compile_actions`。检查工件交接、真空、抬升、持件范围、释放、撤离、中转再抓、开枪区间和完成计数。已放件保留为后续工件的障碍物。另用零运动耗时的联锁推演检查提前输出，防止规划依赖偶然的运动延迟。
- [固定体与支撑检查](volumes.md) 先检查取件底面、同高支承拼接、固定箱体和自动支座。台面接触允许，实体穿插或缺少支撑阻断。STEP 和滚筒只按能从现有几何证明的范围处理。未建模的机器人或工具产生 `unknown_model`，设备提取成功也须另验运动学。
- 对 [IRB6700 和 IRB2600 已标定组合](abb.md) 求目标逆解并回代。世界 TCP 固定朝下的 `MoveL` 以不超过 20 mm 的间距检查路径内可达性。`MoveAbsJ` 的目标做硬检查，沿每轴不超过 3° 的线性关节插值只找风险。构型切换、翻腕和起始工具朝向变化仍需控制器核实。
- [扫掠](volumes.md) 对姿态已知的直线段检查连续区间，允许仅接触。纯箱体的确定穿插会阻断。同步关系能证明输送期间工具停驻时，也检查工件相对工具的运动。未知并行时序、滚筒包络、STEP 外框、连杆中心线和关节插值只作风险提示。喷枪仅检查喷嘴点。
- 下界计入输送、显式延时和 `MoveL` 的平移耗时。直线长度扣除 0.2 mm 舍入余量，除以指令速度，向下取整至毫秒。关节运动无可靠轴速下界时记 0。等待按信号依赖传递时间，分别追踪请求、应答和复位。相互独立的并行运动不直接相减作等待下界。
- 名义估时用 TCP 路长除以指令速度，关节段路长来自正解采样。`time_risk` 表示名义估时超限。规划调整应先核对速度、路径和等待起点，保留题目规定的超时。实际节拍受加减速、控制器调度和插补影响。

## 从实际候选包复查

```sh
rsq simulate plan.json --candidate candidate.rspag --report readback.json
rsq simulate examples/dual.json --block SprayDone
```

`--candidate` 先核对原规划指纹、站内基座变换、设备、RAPID、EIO、连线和站级指令，再使用实际 `jointtarget`、工具引用和 TCP 推演。`robots` 中目标来源由 `IK` 变为 `RAPID`。规划仍提供期望点位、几何和验收条件。缺少可回读站级指令的旧包会停止本命令，已有运行记录仍可按其版本复判。

静态 `verify` 和 `simulate --candidate` 都检查运动指令实际引用的 `tooldata`、TCP、载荷声明的结构与数值格式。已建模的工具还要与期望的 TCP 平移和姿态一致。`verify` 在回读时报告不符，`simulate --candidate` 将已解析的 TCP 偏差定位到首个使用该工具的动作。检查未模拟负载动力学。阻断 `SprayDone` 时首件应失败。也可单独用 `--fault late-reset`、`--fault handoff` 或 `--fault vacuum-loss` 做对照。

`build`、`doctor`、`run` 的首次建站和 `replan` 的变更预览自动检查。阻断时不启动原生进程。`reopen` 和 `run --evidence` 按原始候选包及证据核验，避免用近似模型代替实测结果。见[分阶段运行](pipeline.md)和[验收记录](../TEST-RECORDS.md)。
