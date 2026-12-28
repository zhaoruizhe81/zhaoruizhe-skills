# P36 按外部原题验收控制、动力学和拓扑工程

`rubric` 在看到候选规划前冻结题面与引用清单。`examine` 先重编原题，核对出题方独立保存的指纹，再调用对应的 `audit-control`、`audit-dynamics` 或 `audit-topology` 实现。只有专项重放成功且工程本身通过，才读取经摘要核对的原始记录，按题面逐项测量。候选规划里的自检阈值、运行摘要和合格标记均不参与外部打分。

## 从技能根目录运行

以下控制例使用已装项目依赖的 Python 和 `jq`。合同、报告和候选证据分开放，输出路径每轮新建。出题方保管 `issuer/frozen.json`，用其中的 `fingerprint` 核验候选。若从候选提交的合同中取指纹，就失去了防止整份合同被替换的依据。

```sh
export OPENBLAS_NUM_THREADS=1
P="${PYTHON:-python3}"
"$P" -B scripts/rsq.py rubric examples/challenge/control.md \
  --rules examples/challenge/control.json --out issuer/contract.json --report issuer/frozen.json
FINGERPRINT=$(jq -er '.fingerprint' issuer/frozen.json)
"$P" -B scripts/rsq.py control examples/control/inspect.json \
  --inputs examples/control/samples.json --out candidate-control
"$P" -B scripts/rsq.py examine examples/challenge/control.md issuer/contract.json \
  examples/control/inspect.json candidate-control --fingerprint "$FINGERPRINT" --report assessed.json
```

| 开发题面与引用 | 候选生成命令的参数 | 预期结论 |
| --- | --- | --- |
| [控制题](../examples/challenge/control.md) · [引用](../examples/challenge/control.json) | `control examples/control/inspect.json --inputs examples/control/samples.json --out candidate-control` | `covered_passed`，另有称台标定记录待人工复核 |
| [动力学题](../examples/challenge/dynamics.md) · [引用](../examples/challenge/dynamics.json) | `dynamics examples/dynamics/transfer.json --out candidate-dynamics` | `requirements_passed` |
| [拓扑题](../examples/challenge/topology.md) · [引用](../examples/challenge/topology.json) | `topology examples/topology/coupled.json --out candidate-topology` | `requirements_passed` |

三域均传本轮生成时的外部规划和完整证据目录。拓扑例传 `coupled.json`，目录内生成的 `plan.json` 是另一个阶段的 v3 程序。Python 入口见 [challenge.py](../scripts/robotics/challenge.py)，将 `scripts` 加入 `PYTHONPATH`，路径参数使用 `pathlib.Path`。

```python
from robotics.challenge import freeze, judge

retained_fingerprint = freeze(brief, rules, contract)['fingerprint']
# 出题方独立保存指纹，发题并生成候选后再验收。
report = judge(brief, contract, plan, directory, fingerprint=retained_fingerprint)
```

## 写一份可复核的题面

UTF-8 首行固定为 `领域：control`、`领域：dynamics` 或 `领域：topology`。其后每个验收行只放一条受控断言，共 1 至 256 条。编号唯一，和轴名、任务名、信号名一样，以英文字母开头，后接字母、数字或下划线，总长至多 31 个字符，按原拼写匹配。数值使用十进制，整数部分至多 9 位，小数部分至多 12 位，最多 15 位有效数字。坐标、目标值、模拟量和传动比允许负数。时间窗和比较边界均包含端点。

```text
领域：control
验收 flash：输出 Heavy 完整脉冲=1次，最短高电平≥0.05秒。
人工复核称台标定记录。
```

```json
{
  "version": 1,
  "domain": "control",
  "requirements": [
    {"id": "flash", "line": 2, "source": "验收 flash：输出 Heavy 完整脉冲=1次，最短高电平≥0.05秒。"}
  ]
}
```

`line` 从 1 起算，空行也占行号。`source` 逐字引用整行，保留标点和空格，去掉换行符。清单只能按原顺序登记 `id`、`line` 和 `source`。编译器先扫描整份题面，再逐条核对清单，漏引、改写、重复编号、添加参数、同一行合并多项或跨域使用断言都会导致冻结失败。原题与规则文件按原始字节绑定，单独改换行也会改变冻结指纹。

空行跳过，其他普通文字保留在 `uncovered` 和 `coverage.manual` 中，含行号和原文。数字、比较符及常见中文数量表达出现在普通行时会触发错误。这个检查仅识别列明的受控句式和常见量化标记，未解释的文字需要人工阅读。`scope_complete` 只说明题面中是否还有人工行，未采样的工况仍需单独验证。

## 测量口径

下表列出每条 `验收 ID：` 后可用的句式。公共项 `总时长≤2.7秒` 取从零开始的仿真时钟末值。控制和拓扑还支持 `轴 Ram 末位=0±0.0001米`，用末帧轴读数与目标值之差的绝对值验收。移动轴用米，旋转轴用弧度。计算得到的边界值考虑 `1e-14` 的相对浮点舍入误差，零限值无绝对宽限。

### 控制

| 断言 | 从 `samples.json`、`trace.json` 和 `resolved.json` 重算 |
| --- | --- |
| `输入 Mass 在周期3采样值=2.8` | 周期从 0 开始。核对当期新样本和输入映像的序号、时间和值。数字输入用 `真` 或 `假`，旧样本保持不算新采样。 |
| `任务 Weigh 第1次判断在周期3读取 Mass 为真走 then` | 按任务实际执行的 `if` 事件从 1 计数，核对周期、信号、当时的布尔电平和 `then` 或 `else`。模拟量的原值另用采样条款约束。 |
| `输出 Heavy 上升沿=1次` | 从低到高的转换次数，允许保持高电平到结束。 |
| `输出 Heavy 完整脉冲=1次，最短高电平≥0.05秒` | 次数须为正。每个上升沿须有对应下降沿，逐段比较宽度，末态锁存即失败。 |
| `输出 Heavy 首次置位≤0.60秒` | 首次上升沿的帧时刻，缺少上升沿即失败。 |
| `输出 Complete 末态为真` | 只检查实际输出通道的最终电平。 |
| `轴 Ram 在[0.40,0.55]秒内到达 0.06±0.0001米` | 闭区间中至少一帧命中目标，返回最接近目标的帧。窗内无帧即失败。 |

周期 `i` 读取帧 `i` 的输入映像，发出的命令对应下一帧。终止扫描不再推进时钟。只验证这次输入序列实际触发的分支，另一条路径需要单独的输入记录。仿真时限与实时硬件响应延迟分开看。

上面的 `flash` 是控制开发例的反例。`Heavy` 在 0.55 秒首次置位，直到 0.95 秒结束都未复位。原题要求的上升沿计数为 1，完整脉冲计数为 0。如果在下一周期复位，实测高电平宽度为 0.05 秒，恰好命中脉宽下限。

### 动力学

| 断言 | 从 `trace.jsonl` 重算 |
| --- | --- |
| `物料初始中心距(0,0,0.075)≤0.0001米` | 首帧 `part` 的世界系中心距指定点的三维距离。 |
| `横移水平净位移≥0.25米` | 从 `carry` 首帧到 `lower` 首帧，物料中心在 XY 平面的直线距离。 |
| `落稳阶段物料中心距(0.25,0.06,0.095)≤0.003米` | `rest` 每一帧都须由目标台独自向上支撑，取离指定点最远的三维距离。 |
| `夹持阶段最大偏移≤0.0003米` | 在 `grip`、`lift`、`carry`、`lower` 的全部帧取物料中心到实测腕部中心 `q[:3]` 的最大距离。 |
| `夹持阶段单指最小法向力≥0.25牛` | 同一夹持窗口内逐帧取左右指中较小的法向力，再取全段最小值。 |
| `横移最小抬升≥0.09米` | `carry` 每帧的物料中心高度减去首帧、落稳末帧中较高的实测高度，取最小值。 |
| `横移双指最小向上摩擦力≥1.05牛` | 逐帧相加两指作用于物料的世界系摩擦力 Z 分量，取 `carry` 全段最小值。 |

### 拓扑

| 断言 | 从原连接图和 `trace.json` 重算 |
| --- | --- |
| `连接数=7`、`独立回路数=2` | 分两行写。连接包括树边和切边。连通图的独立回路数等于连接数减去不含地架的刚体数。 |
| `轴 Slide 行程≥0.05米` | 取实际读数的最大值减最小值，往返不抵消。 |
| `轴 Wheel 相对 Motor 输出比=0.5±0.000001` | 逐帧以相对首帧的输出增量除以输入增量，保留符号，比较最大绝对误差。输入回到初值时输出也须回到初值。输入始终静止即失败。 |
| `闭环帧点和中点位置误差≤0.00002米` | 按轴读数和相邻帧关节线性插值中点重建端口。定长边比较端口距离与指定长度，其余切边比较端口间隙。开链无闭合证据。 |
| `闭环帧点和中点角误差≤0.0001弧度` | 只对有方向约束的切边重算相对转角。只有点或距离闭合时此项失败。 |

闭环外部阈值只约束题面指定的帧点和中点。专项重放另按规划自身容差检查连续区间，详情见[拓扑验证范围](topology.md)。

## 读验收报告

`coverage.covered` 按原题顺序列出已编译的编号。`results` 给出编号、原行号、引文、指标类型、要求 `expected` 以及实测 `actual` 或缺证原因 `detail`。重放后即使某项失败也会继续核对其余各项，`first_unmet` 定位首个失败项。`plan_sha256` 和 `evidence_sha256` 可用于追溯候选规划及取数的文件。

| `status` | 退出码 | 含义 |
| --- | --- | --- |
| `frozen` | 0 | 原题与清单冻结完成，尚未验收候选。 |
| `requirements_passed` | 0 | 全部受控断言通过，题面没有待人工核对的行。 |
| `covered_passed` | 0 | 仅已编译的条款通过，`scope_complete=false`，仍有人工项。 |
| `requirements_failed` | 1 | 候选通过自身专项复验，外部要求至少一项未满足。 |
| `project_failed` | 1 | 专项重放复现了原来的失败，`reproduced=true`、`plan_ok=false`，不计分。 |
| `unreproduced` | 1 | 缺少记录、规划不匹配、摘要改变或专项重放出错，不计分。 |
| `invalid_contract` | 1 | 题面、合同、重编结果或外部指纹不匹配，不启动专项重放。 |

命令用法错误、缺少必传参数、冻结输入无效或输出文件已存在时退出 2。批量统计完整通过数时只计 `requirements_passed`。外部指纹需独立保管，单个摘要本身不证明出题时刻或出题方身份。

[开发测试](../tests/test_challenge.py)用同一份候选证据核对匹配与不匹配的两份独立题面，另测缺项、改写、替换合同和篡改记录。运行 `"$P" -B -m unittest discover -s tests -p test_challenge.py -v`，默认使用临时目录。设置 `RSQ_TEST_CHALLENGE_OUT` 可在指定位置按测试名新建子目录，留存合同、证据、命令参数、退出码和报告。
