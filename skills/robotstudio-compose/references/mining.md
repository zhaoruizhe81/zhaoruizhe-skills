# P44　从多份控制程序发现可复用能力

`rsq mining REQUEST --out DIR` 在训练规划的所有任务中查找重复动作，推断区间、参数、引用关系和局部判据。它先固定模块，再对留出规划自动匹配和重写。`rsq ability` 的 `reuse` 可以把通过认证的模块装到只有前后工序的新任务中。

## 运行示例

从仓库根目录执行，`rsq` 指安装了[平台依赖](platform.md)的 Python 执行 `python -B scripts/rsq.py`。建议设置 `OPENBLAS_NUM_THREADS=1`。各次输出用独立新目录，`--report` 放在证据目录外。

```sh
rsq mining examples/mining/discover.json --out discovered
rsq audit-mining examples/mining/discover.json discovered
rsq discover --kind assembly --module discovered/library.json
rsq run discovered/targets-0/plan.json --backend mujoco --out target-run
rsq audit discovered/targets-0/plan.json target-run/project.zip --backend mujoco
rsq ability examples/mining/reuse.json --store discovered --out reuse
rsq run reuse/plan.json --backend mujoco --out reuse-run
rsq audit reuse/plan.json reuse-run/project.zip --backend mujoco
```

[发现请求](../examples/mining/discover.json)只给出以下数据。

```json
{
  "train": ["slide.json", "lift.json"],
  "targets": ["scan.json"],
  "require": ["motion", "perception", "control", "composition"]
}
```

[滑台拍照](../examples/mining/slide.json)的 `Capture[1:7]` 与[升降台印刷](../examples/mining/lift.json)的 `Print[0:6]` 都按移动、轴联锁、等开关、置高、保持、复位运行。工具、位置、信号和脉宽等值发生变化。系统归纳出 8 个形参，两个写信号动作共用同一形参，等待时限和联锁容差保持常量。生成的一个组合导出依次调用五个子导出，延时留在组合内部。

[双点读数](../examples/mining/scan.json)把机构换成沿 Y 轴移动的读头，另有独立送料任务。程序中两段读数被替换为两次组合调用。留出轮共 12 次调用、12 次单点故障，正例与替换前的 74 帧一致。两条训练规划合计另有 12 次调用与 12 次故障。

[压印请求](../examples/mining/reuse.json)只在 `Stamp` 中写了等待与回零。`op="reuse"` 读取 `--store` 指向的发现目录，从 `source/` 重建认证，选择唯一根导出，在 `test.range=[1,1]` 插入一次调用。压头沿负 Z 轴下行 0.09 m，确认开关后产生 0.08 s 脉冲再回零。目标环境的 6 次调用重新做了 6 个故障试验。可通过 `name` 选其他根或单个子导出，指定 `lock_sha256` 核对独立保存的锁指纹。`test` 沿用[能力库的绑定格式](skillshelf.md#给新工程传参)，使用位置开关时以 `test.plan` 提供 `inputs`。多根时须选择一个，`args` 严格服从 `library.json` 中相应的 `params`。

## 发现与匹配规则

- `train` 为 2 至 8 个 v3 规划，`targets` 为 1 至 8 个独立留出规划。每项可为内嵌对象或相对请求的 JSON 文件名，单文件至多 4 MiB。原有模块按原规划目录验证引用和指纹。每个规划为新库预留一个模块位置，原有模块至多 15 个。输入、输出都使用 `m`、`rad`、`s`。
- 可选的 `width` 限制单段动作数，取整数 1 至 16，默认 12。每份示例原程序展开后至多 256 步，每份新程序至多 128 个静态认证调用点。可选的 `require` 检查留出任务实际覆盖的类别，省略时仍须覆盖全部生成导出。
- 枚举每个任务、`repeat.steps` 和 `if` 两臂内部的连续窗口。首尾要求有效果的动作，内部可含 `delay`。保留条件和重复结构，已有 `call` 作为边界保留。动作序列、信号极性、同名引用关系、位置开关类型、位姿维数和 `joint.to` 的轴名构成匹配条件。
- 每种窗口按不重叠出现次数计算得分 `长度 × (次数 − 1)`，高分先选，同分优先出现次数较多者，再按长度和结构确定顺序。按此顺序扣除已用区间，至少两个不同训练程序、至少两种具体动作值才可入选。重命名任务、改数字书写格式或重复提交同一规划不会单独产生新能力。按固定顺序贪心选取，可能错过重叠或只在更短窗口内可复用的其他模式。
- 同一字段在不同示例中变化时，按 v3 动作类型生成 `number`、`positive`、`pose` 或 `id`。同一语义角色的值在每个样本中都相同时共用一个形参。每次回填都逐项比对具体动作。单个导出至多 32 个形参，整个库至多 64 个导出。导出名由动作类别与内容摘要生成。
- 训练得到 `catalog.json` 和 `library.json` 后才读取留出规划。留出匹配须同时满足结构、常量、共享参数和回填检查。每个根导出至少用一组训练时没有的实参通过复测，每份留出规划至少有一次新绑定。未选中任何片段的训练规划记录为 `skipped`。匹配上的训练和留出规划都比较重写前后全部帧和原子动作事件，保留原有任务、装配、障碍和全程判据。
- `rsq.patterns/2` 的 `training_args` 按实际根导出归并。查重扫描所有训练任务的展开动作，包括未选中的窗口、重叠片段和模块内部动作。相同实参仅改数字写法、换任务名或把工具开关换成轴开关，都不算新绑定。`roots` 中每个导出只出现一次。旧版目录的清单和锁指纹会变化，复用前须从原件在新目录重做发现与认证。

## 逐次认证

`certification.json` 按分支、任务、静态 `site`、父调用和起止帧记录每次执行。槽位在执行前编号，重复展开或条件两臂中的同一行都得到不同编号。普通程序只使用实际执行路径。带 `native_choice` 的程序分别运行低、高两支，故障轮重放对应输入。所有静态生成调用点都须在正例中至少执行一次，实际执行的每次调用单独注入故障。

| 能力 | 必须观察到的效果 | 本次调用的故障和检出依据 |
| --- | --- | --- |
| 运动 | `joint`、`move`、`line` 在本任务控制的轴上有超过 `1e-9` 的实际位移，局部 `axis` 或 `at` 达标 | 只把该动作目标置为起点。要求受控轴停留，并在该动作已提交的帧上重测原判据失败。关节和工具误差界分别为 `1e-8` 和 `1e-4`。 |
| 感知 | `guard` 记录当拍轴值，行程内须存在超出容差的位置。`wait` 必须读到对应帧真实计算的 `joint` 或 `tool` 开关 | `guard` 的比较参考改为离当前值最远的行程端点。`wait` 单独接入保持相反电平的测试输入，其他消费者照常读原开关。首错必须对应原任务、动作编号、时刻与联锁或等待超时原因。 |
| 控制 | 每次 `set` 都要看到同一通道的实际上升沿或下降沿 | 只让这次写入保持旧电平，按该次调用的 `signal` 判据测量。单次完整高低脉冲另查次数与最短宽度。 |
| 组合 | 跨类别的父调用中，子调用顺序、父子关系、任务和窗口一致。所有相邻间隔等于显式延时折算的拍数 | 在最后一对子调用间多插入一拍。必须看到原父调用、两个子调用和插入动作，间隔实测恰好多一拍。每个子调用还要通过自己的故障试验。 |

每一轮都用 MuJoCo 复核轨迹与几何接触。故障前的时间、关节和原信号须与同一正例一致。运动和输出用目标动作的已提交帧独立复测，即便紧随其后的控制错误阻止了 `leave` 提交，也能区分哪个动作检出了异常。组合交接的逐拍要求在发现认证中额外计算，检查 `fault.json` 的 `witness`。多等一拍可能仍满足 v3 的最短脉宽，此时普通 `verdict.json` 可以通过。

## 反例与重放

```sh
rsq mining examples/mining/later.json --out later
rsq audit-mining examples/mining/later.json later
rsq mining examples/mining/other-task.json --out other-task
rsq audit-mining examples/mining/other-task.json other-task
```

这四条命令均应退出 1，两个复验结果均含 `reproduced=true`。在[后续故障](../examples/mining/later.json)中，移动 0.05 mm 小于工具判据 0.1 mm 的容差。保持原位后 `site=2` 的局部检查仍通过，后续 `site=4` 等待超时，运动故障漏检。在[并发超时](../examples/mining/other-task.json)中，`GaugeTask` 的 `site=4` 被注入错误读数，`Watch` 在 0.12 s 先停止，目标等待尚未到期。这两轮的 `witness` 都为空。

`source/` 保存请求、规划和原有模块，`matches.json` 记录留出绑定。每个 `train-N/`、`targets-N/` 下的 `plan.json` 与 `modules/` 可以直接运行。`default/` 或 `low/`、`high/` 下保存 `original.json`、`positive/` 和按调用点编号的 `fault-N/`。成功时才写 `lock.json`。保留外部原始请求和 `lock_sha256`，复验从原件重做发现、匹配、正反例并逐文件核对。整套输入与证据同时换成另一套有效数据时，需外部指纹区分。

成功退出 0，未通过认证或复验退出 1，输入和执行错误退出 2。`certified=true` 仅覆盖当前装配、实参、已执行路径和上述故障。`physical=false`，未验证现场传感器、负载、加工结果、连续外部感知数据或原生站。`if` 本身不会被当作感知效果，裸 `delay` 也不计能力。单测用 `python -B -m unittest discover -s tests -p 'test_mining*.py' -v`。
