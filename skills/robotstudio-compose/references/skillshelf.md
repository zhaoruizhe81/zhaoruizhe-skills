# P35　创建、认证和复用 v3 控制能力

`rsq ability REQUEST --store DIR [--out NEW] [--report FILE]` 接收一个 JSON 请求。Agent 写一次带类型的动作和局部判据，或指定原程序中要抽取的区间。发布后，另一个工程只需选定版本，给出目标规划或装配和实参。入口生成模块引用、调用、逐路阻断用例，并在目标工程重新认证。

手头有多份完整程序时，可用[自动发现和跨例抽象](mining.md)推断重复片段、实参和判据。`rsq mining examples/mining/discover.json --out discovered` 生成独立的发现记录。`rsq ability examples/mining/reuse.json --store discovered --out reuse` 从记录重放，给新任务插入组合并逐次验证运动、位置感知、输出及子调用间隔。

从仓库根目录运行。下文 `rsq` 代表 `python3 -B scripts/rsq.py`。使用装有 NumPy 和 MuJoCo 的项目 Python，建议设置 `OPENBLAS_NUM_THREADS=1`。库目录可跨进程持久保存。每个 `--out` 都要用新目录，与库互不嵌套。`--report` 写在两者以外的新文件。

## 跑通两条示例

```sh
rsq ability examples/skillshelf/publish.json --store shelf --out horizontal
rsq ability examples/skillshelf/discover.json --store shelf
rsq ability examples/skillshelf/verify.json --store shelf --out replay
rsq ability examples/skillshelf/bind.json --store shelf --out vertical
rsq run vertical/plan.json --backend mujoco --out run-vertical
rsq audit vertical/plan.json run-vertical/project.zip --backend mujoco
```

[SpotAt](../examples/skillshelf/publish.json) 在水平滑轨上移到指定点并触发一次 `Sample`，局部检查覆盖脉宽和工具在高电平期间的位置。[搜索](../examples/skillshelf/discover.json) 按“定点 pulse”找到它。[绑定请求](../examples/skillshelf/bind.json) 在[竖直升降台](../examples/skillshelf/vertical.json) 上换用 `Eye` 和 `Exposed`。保留原规划的前置延时、回零动作和全程条件。正常轮通过后，`Exposed` 被单独阻断，工具定位和输出都在新规划中复测。

```sh
rsq ability examples/skillshelf/extract.json --store shelf --out single
rsq ability examples/skillshelf/dependent.json --store shelf --out paired
rsq ability examples/skillshelf/undetected.json --store shelf --out rejected
```

[抽取请求](../examples/skillshelf/extract.json) 将升降台的三步曝光信号提取为 `Expose@1.0.0`。[双通道请求](../examples/skillshelf/dependent.json) 依次调用它两次，应得到 3 次调用、2 个独立反例，父子都要检出各自的故障。[故意漏检的 1.0.1](../examples/skillshelf/undetected.json) 只检查结束时信号为低。阻断后它仍为低，命令应退出 1，返回 `positive=true`、`ok=false`。`rejected/` 留下诊断，库内只保留已通过的版本。

## 请求字段

| `op` | 必填字段 | 可选字段 | 成功状态 |
| --- | --- | --- | --- |
| `test` | `name version params checks` 以及 `steps test` 或 `extract` | `description tags dependencies backend` | `tested` 或 `logic_only`，只试验 |
| `publish` | 与 `test` 相同 | 与 `test` 相同，后端须为 `mujoco` | `published`，返回 `record` 和锁 |
| `discover` | 无额外字段 | `query name version` | `discovered`，返回 `abilities` 与 `count` |
| `verify` | `name version` 或 `lock` | 前者可加 `sha256`，后者可加 `lock_sha256` | `verified`、`reproduced=true` |
| `bind` | `verify` 的选择字段以及 `test`，命令需给 `--out` | 与 `verify` 相同 | `bound`、`retested=true` |
| `reuse` | `test`，`--store` 指向已认证的 `mining` 输出，需给 `--out` | `name lock_sha256`，多根时须指定导出 | `bound`、`retested=true`、`certified=true` |

请求、原规划、装配和锁均为 UTF-8 JSON 对象，单文件至多 4 MiB。外部 `plan`、`assembly`、`lock` 可以直接内嵌，也可写为相对于请求所在目录的 `.json` 路径。用 `/` 分隔，禁止绝对路径、`.`、`..`、符号链接、重复字段、未知字段和非有限数。原规划的模块路径相对于该规划，内嵌规划的路径相对于请求。单位为米、弧度、秒。

### 从声明生成

以下请求自带测试参数。纯信号能力可省略装配，入口会补一台静止的单轴测试机构。

```json
{
  "op": "publish", "name": "LampOnce", "version": "1.0.0",
  "tags": ["指示灯", "脉冲"],
  "params": {"port": "id", "hold": "positive"},
  "steps": [
    {"op": "set", "signal": "$port", "value": true},
    {"op": "delay", "seconds": "$hold"},
    {"op": "set", "signal": "$port", "value": false}
  ],
  "checks": [{"kind": "pulse", "signal": "$port", "count": 1, "minimum": "$hold"}],
  "test": {"args": {"port": "Green", "hold": 0.08}}
}
```

- `name` 是唯一导出名，遵守 `[A-Za-z][A-Za-z0-9_]{0,30}`，不得与内置动作重名。`version` 必须为 `X.Y.Z` 字符串，每段 1 至 9 位十进制数字，除单独的 0 外无前导零。模块文件内部的 `version=1` 和规划的 `version=3` 由各自的格式规定。
- `params` 可为空，至多 32 项，类型为 `id`、`number`、`positive`、`pose`、`count` 或 `bool`。`$port` 这类引用占据整个值。`joint.to` 的轴名是固定字典键，跨轴名复用可选 `move` 或 `line` 并参数化工具、目标和速度。
- `steps` 和局部 `checks` 各 1 至 256 项，按 [v3 动作、类型及判据](control.md) 校验，包括条件两侧。局部检查只看本次调用的时间窗口。用 `pulse` 或 `interlock` 等会在阻断时失败的条件覆盖每个输出。不同试验应保留独立的任务要求。
- `description` 至多 512 字。`tags` 至多 32 个不重复的标签，每项长 1 至 64 字。`dependencies` 见下文。`backend` 默认为 `mujoco`，仅 `test` 可选 `kinematic`，后者只做逻辑预览。发布会重新生成并运行所有用例。

### 从 v3 片段抽取

用 `extract` 替换声明中的 `steps` 和 `test`，保留 `params` 与局部 `checks`。原规划必须能按 v3 解析。以下片段对应[完整请求](../examples/skillshelf/extract.json)。

```json
{
  "plan": "vertical.json", "task": "Inspect", "range": [2,5],
  "slots": {"channel": ["0.signal", "2.signal"], "width": ["1.seconds"]}
}
```

`range` 是任务顶层动作的左闭右开区间，从 0 计数。抽取默认选整段，至少一项。单任务时可省略 `task`。`slots` 的键须与 `params` 完全一致。路径从取出的片段重新编号，允许 `0.to.Lift`、`1.target.2`、`0.steps.1.seconds` 等嵌套位置。每个参数至少一个位置，多处原值须相同且类型匹配。入口把这些位置替换成参数，回填后核对动作，再用一次 `call` 替换原区间，在原任务环境认证。重叠路径、越界或不一致的替换都会报错。

### 给新工程传参

`test.args` 必填，可为单个对象或 1 至 256 个对象的数组。数组按顺序生成多次调用。所有实参严格匹配导出签名，参数为零时写 `{}`。`test` 有三种形式。

| 环境 | 其余字段与行为 |
| --- | --- |
| 已有规划 `test.plan` | 可给 `task` 和 `range`。默认追加到任务末尾。`[i,i]` 插入，`[i,j]` 替换。多任务时指定现有任务。沿用全程判据、机构、障碍、时钟及区间外动作。已有模块须通过原指纹校验，且字节属于本次锁定的模块集合。 |
| 新装配 `test.assembly` | 传[装配对象](assembly.md)，可给 `name task checks dt timeout obstacles`。默认工程 `AbilityTest`，任务 `Process`。省略全程 `checks` 时按规划时限检查总时长。局部检查始终保留。 |
| 纯信号 | 省略 `plan`、`assembly`，可给 `name task checks dt timeout`。模块及其依赖只用信号和时间逻辑，全程检查限 `signal pulse duration`。涉及运动、轴、工具或障碍时应提供真实规划或装配。 |

给 `LampOnce` 的一个绑定请求只需选定版本和新任务要求。

```json
{
  "op": "bind", "name": "LampOnce", "version": "1.0.0",
  "test": {
    "args": [{"port":"Ready","hold":0.04}, {"port":"Ready","hold":0.08}],
    "checks": [{"kind":"pulse","signal":"Ready","count":2,"minimum":0.04}]
  }
}
```

输出 `plan.json` 连同 `modules/` 可直接交给 `rsq lint`、`certify`、`run` 或 `audit`。不同装配的工具名、位置、速率和信号放在新 `args` 中。每次 `bind` 都会复验源版本和依赖，再运行目标环境正反例。复用失败时查看 `first_unmet` 以及目标环境的逐帧结果。

### 复核 `native_choice` 的两条控制路径

把含 `inputs` 与 `native_choice` 的 v3 规划交给 `test.plan`。插入或替换动作后，选择输入仍须只供一次 `if` 读取，且判定时刻须与 `native_choice.tick` 一致。两支应产生可观测的控制差异。`test`、`publish`、`verify` 和 `bind` 都通过机器认证分别运行低电平 `low` 与高电平 `high`。

正例的两支都要通过。每次阻断都保留两支的轨迹、判决和对应后端的几何记录。某个信号只在高支由模块输出时，阻断它必须由高支对应调用的局部判据检出，低支可以正常完成。两支都输出该信号时，两支各自都要检出。任一支的 MuJoCo 碰撞都会阻止发布，包括信号故障轮。

在 `positive/low/`、`positive/high/`、`negative-N/low/` 和 `negative-N/high/` 查看证据。`certification.json` 用 `(branch, site)` 标识调用，`parent` 只在同一支内查找。`invocations` 和 `root_calls` 分别统计两支的调用总数和根调用总数。`moving_calls` 在双分支规划中列出含 `branch` 和 `site` 的对象。仅一支实际运动时保留该支记录，整体 `scope` 为 `signals`。普通规划仍使用原目录和数字 `site` 列表。

## 搜索、锁定和重放

`{"op":"discover"}` 枚举所有发布版本。`query` 按空白分词，忽略大小写，所有词均需出现在名称、描述、标签、形参名、直接动作或局部判据种类中。可给 `name`、`version` 精确筛选，再按名称和数字版本升序读取。搜索会复验筛选范围内的记录，损坏时终止，避免误选。返回的 `params` 可直接用于准备实参。

`dependencies` 是直接 `call` 到的能力引用数组，默认 `[]`。每个引用含 `name version`，建议再给 `sha256`，可直接取上次结果的 `lock.root`。缺少、多列、重复、循环、同名多版本或指纹冲突都会报错。根及传递依赖合计最多 16 个，嵌套和展开仍遵守 [v3 限制](control.md)。同名同版本只允许发布一次，名称只差大小写也占用同一目录。没有自动升级和失败回退。

`sha256` 对应 `release.json`，`module_sha256` 对应单个数据模块。`lock.json` 含 `format=rsq.ability-lock/1`、`root` 和全部传递依赖 `dependencies`，每项都固定名称、版本和发布指纹。`lock_sha256` 对规范化锁对象计算，按键排序、UTF-8 编码、无额外空白。建议在库外保存这个指纹或完整锁。只提供名称与版本时，复验基于当前库内的原件和独立重放，整套原件及证据同时被另一套有效发布替换时需要外部指纹辨别。

```json
{"op":"verify", "lock":"horizontal/lock.json"}
```

把 `lock` 放进 `bind` 时同样省略 `name version`。可附外部保存的 `lock_sha256`。`verify` 和依赖解析只读库中保存的原请求、装配或规划快照，重做模块生成、依赖解析、正反例和清单。逐项核对目录成员和文件摘要，包括原始字节、锁、所有轨迹与判决。仅改写清单中的指纹也会失败。重放要求版本和数值结果可重复，升级仿真环境后若证据有差异，旧版本不会自动获得新认证。

## 证据与判定范围

发布时先在独立目录认证，再在库内同一文件系统暂存并复核，整目录重命名为 `小写名称@版本/`。`--out` 对发布、复验输出完整副本，对试验和绑定输出当次运行，对搜索输出 `discovery.json`。只有成功发布的记录才进入库。输入文件始终只读。

| 文件 | 核对内容 |
| --- | --- |
| `source/` | 请求原件以及外部规划、装配或锁的字节快照。 |
| `plan.json`、`modules/` | 生成的 v3 规划和精确引用的 v1 数据模块。 |
| `cases.json` | `positive.argv` 和每个 `negatives[].argv` 是以产物目录为当前目录的 `rsq` 参数数组，各有 `expect_ok`。`certify` 参数数组另加 `--out 新目录` 可整批重跑。 |
| `certification.json`、`positive/`、`negative-N/` | 机器认证原始报告、实测帧、判决及 MuJoCo 子步复核。`negative-N` 与 `blocks` 下标对应。正例失败时机器会跳过负例。 |
| `release.json`、`lock.json` | 发布清单和完整依赖锁。`binding.json` 与锁只在目标复测成功后才写入绑定目录。 |

`test`、`publish`、`verify` 和 `bind` 从展开后的模块代码收集可置高的通道，对 1 至 16 个不同信号逐路阻断。每次实际调用须有本任务的输出上升沿，且故障轮仍到达原写入点，由同一次调用对该信号的局部判据检出。还要覆盖各导出的输出集合和父子调用关系。仅有全程检查失败、另一任务代发、未执行的导出或同一通道重复置高都不足以通过。正反例的 MuJoCo 几何复核都须成功。覆盖范围限本次实参和具体试验，未穷举全部参数、条件路径或时序故障。纯运动和纯观察能力可用 `mining` 与 `reuse` 做[逐次轨迹和故障试验](mining.md#逐次认证)。

库级 `scope=signals` 表示只认信号与局部条件。仅当所有根调用都在自身任务和调用窗口内产生实际关节位移时，才标 `motion_mujoco`，运动学试验相应为 `motion_kinematic`。零位移、其他任务的运动和调用前后的进退场动作都不计。机器原始报告中的几何复核仅说明测试装配经历了[给定速度轨迹的几何检查](assembly-mj.md)。`physical` 始终为 `false`，未证明真实加工效果、负载动力学或原生工作站实测。

Python 入口 `robotics.skillshelf.execute(request: Path, store: Path, out: Path | None = None) -> dict` 返回 `ok status` 等字段。正常成功退出 0。已运行但判据、覆盖或接触试验失败返回 `ok=false`、`status=failed` 和 `first_unmet`，退出 1。字段、路径、版本、依赖、指纹、存档不一致及运行错误按项目惯例抛出异常，CLI 退出 2。专项回归用 `python3 -B -m unittest discover -s tests -p test_skillshelf.py -v`。
