# P38 严格批次验收

`batch-lock` 先冻结题面、工程约束和试验输入。`batch` 从每稿原工程重新运行基准和隐藏工况，逐项复算，保留失败记录。默认格式为 `rsq.batch/2`。先按[批次手册](batch.md)跑通三域开发例，再用新题、新输入和新目录发卷。仓库内的开发例附有答案，历史回归使用已看过的旧题，两者都不计入新盲测成绩。

## 出题和分发

顶层字段为 `cases` 和可选的整数 `version`，省略时按 2 处理。每批 1 至 128 题，文件名相对清单目录填写。工程内的 `version` 仍遵循各领域格式。

| 单题字段 | 要求 |
| --- | --- |
| `id` | 唯一题号，匹配 `[a-z][a-z0-9_-]{0,39}`。 |
| `brief` | UTF-8 题面，第一行指定领域，后续按[单项断言语法](challenge.md)写验收行。自由文字会进入人工待核。 |
| `engineering` | 出题方事先指定的工程条件，字段随领域变化。只填下文支持的约束，和候选规划分开编写。 |
| `rules` | 可选。省略时按原文生成逐行引用。显式提供时逐条核对编号、行号和原文。 |
| `inputs` | 仅控制题必填，指向基准采样序列。 |
| `hidden` | 指向包含 1 至 32 个不同工况的 JSON 数组。控制题必填。其他题省略时只验基准。 |

只分发 `locked/public/<id>/` 下的 `brief.md`、`engineering.json` 和控制题的 `inputs.json`。验收方保管 `locked/private/suite.json`、每题的 `rules.json`、`contract.json`、可选 `hidden.json` 和根目录 `lock.json`。最后一个文件的 SHA-256 等于发卷报告顶层的 `fingerprint`，需独立留存。批次开始和结束时都会核对目录成员、原始字节、各题合同及外部指纹。调整空格或换行也需重新冻结。

发卷时复制公开目录到独立工作区。答题人若可读取出题源码、私有目录、报告或实测目录，仍可能看到隐藏输入。文件摘要用于复核一致性，盲测还需记录访问范围、发卷时间和修订次数。冻结只校验输入和声明的约束，具体工程的可达性、接触和通过率由运行证据决定。

## 控制判断的反事实

[控制题面](../examples/strict/vent.md)要求任务 `Vent` 在周期 1 第一次判断 `Temp`。对应的[工程文件](../examples/strict/vent.json)如下。

```json
{
  "dt": 0.05,
  "timeout": 0.4,
  "inputs": {"Temp":{"source":"analog","initial":20,"threshold":60,"max_age":0.5}},
  "checks": [{"kind":"duration","maximum":0.3}],
  "effects": {
    "open": [
      {"tick":2,"output":"Fan","high":true,"low":false},
      {"tick":5,"axis":"Gate","high":0.03,"low":0,"tolerance":0.0001}
    ]
  }
}
```

交卷为 `version=3` [控制工程](../examples/strict/answer/plan.json)。`dt`、`timeout`、输入定义、基准 `checks` 及顺序必须与冻结内容一致。`obstacles` 默认空数组。需要固定几何时增加完整 `assembly`，按归一化装配比对。基准输入采用[离线采样格式](feedback.md)，例如[周期 1 的温度读数 75](../examples/strict/samples.json)。题面中的采样值和判断电平要与基准序列相符。用于反事实的判断必须在该周期收到相应数字量或模拟量的新样本。

`effects` 的键逐一对应题面判断编号，每项列出 1 至 32 个响应。`tick` 是从 0 开始的**观测帧**，应晚于判断周期。周期 1 发出的输出最早在帧 2 读取。`high`、`low` 按输入电平选择，与 `then` 和 `else` 的书写顺序无关。输出取两个不同的布尔值。轴位使用米或弧度，给出非负 `tolerance`，两侧合格区间要分离。采样输入本身不得充当输出。

每条判断至少安排一项隐藏输入。[开发例](../examples/strict/switch.json)分别把同一个样本改为 59.9 和 32。

```json
[{"branch":"open","value":59.9}, {"branch":"open","value":32}]
```

1. 基准工况运行整份原规划，要求工程自检、外部题面和工程条件全部通过。验收器逐周期核对实收序列，包括题面没有单列的样本、顺序、时间戳、序号和值。
2. 每个隐藏工况只改对应样本的 `value`，保留原规划和全部模块字节。判断前的命令须一致。指定任务的第几次 `if`、判断周期和信号均须保持，电平和所走分支均须翻转。
3. 再分别固定基准和隐藏输入，在内存中展开重复与模块调用，只反转指定那次判断的条件，重跑两个方向。报告中的 `base`、`hidden`、`forced`、`reverse` 应依次命中原响应、反向响应、反向响应、原响应。两次干预都要正常结束。实际评分和单稿复验均重做干预，记录两条轨迹的摘要。
4. 对每个指定通道，去掉判断后的重复值和单调插值中间点，再比较转折点及端点。只改变等待时间、仅改分支标签、两支动作相同，或另一任务独立重读输入代发动作，均不足以通过。

隐藏输入可能改变基准要求的脉冲、位置和末态。`nominal_checks_ok` 保留原自检结论。隐藏工况仍要完整执行，满足模块局部判据、顶层 `duration` 和 `interlock`、题面总时限、冻结工程约束、几何检查及指定响应。只有 `effects` 中列出的响应接受双向干预检查。开发例中的两次输入都落在阈值下方，结果只覆盖这两个具体读数。

## 夹持动力学

[搬运题](../examples/strict/lift.md)采用[独立台架条件](../examples/strict/lift.json)。交卷为[动力学试验](dynamics.md)的 `version=1` 输入。冻结和验收均使用米、千克、秒、弧度和牛顿。

- 必填 `gravity`、`part`、`gripper` 和 `supports`。源台和目标台均应存在。可选 `assembly` 用默认值补全后整体冻结。默认固定单指行程。若题目允许调整，在顶层增加 `stroke_min`，与 `gripper.stroke` 构成闭区间。
- `control.dt` 和 `control.limit` 始终冻结。省略时分别为 0.001 和 `[45,40,35,1,5]`。其余控制字段只固定出题方指定的项。指定 `seconds` 会冻结补全后的整组阶段时长。
- `checks` 允许部分提供。未列明时，最小抬升量为 0.06 m，最小单指法向力为 0.25 N，最大滑移为 0.004 m，落稳位置和角度容差分别为 0.003 m 和 0.04 rad，最大线速度与角速度分别为 0.005 m/s 和 0.03 rad/s。交卷自检可收紧，放宽任何一项都单独失分。
- 每个[隐藏工况](../examples/strict/load.json)可替换物料 `mass`、指垫 `friction` 或两者。实际质量和摩擦系数组合须与基准及其他工况不同。其余字段来自原交卷。所有工况都按完整题面验收。

`rig.*` 比对工程参数，`measured.*` 从认证的 `trace.jsonl` 逐步重算，按冻结的 `checks` 报告各项最差值、所处阶段和步号。自检失败但完整重现的搬运记录仍保留外部测量结果，工程状态保持 `project_failed`。这样可以区分调宽判据和实际改善运动表现。

## 传动与实测接触

[进给题](../examples/strict/feed.md)采用[外部连接与传动表](../examples/strict/feed.json)。交卷为 `version=1` [拓扑工程](topology.md)，须保留原始刚体和端口定义。每个工况均核对原图、重放生成的程序并按完整题面验收。

| 工程字段 | 比对方式 |
| --- | --- |
| `connections` | 连接编号映射到 `[类型, a端刚体, b端刚体]`，含闭环切边。完整比对名称、方向、类型与端点。 |
| `drives` | 独立驱动轴名数组。比对完整集合，传动输出不得兼作独立驱动。 |
| `transmissions` | 按输出轴逐条核对类型、输入、输出、参数、方向及偏移。无传动时明确写空数组。 |
| `tolerance` | 求解容差上限。另从重放轨迹的每个区间取位置、角度和驱动插值误差上界，逐项比较。 |
| `fixed` | 可选。指定 `dt`、`base`、`bodies`、`connections`、`tools`、`seed`、`branches`、`refinements` 或基准 `drives` 时，按拓扑原文件中对应完整字段核对。需要固定外形尺寸和安装端口时同时给出 `bodies` 和 `connections`。 |

齿轮核对 `teeth` 与 `internal`，带轮核对 `radii` 与 `crossed`，丝杠核对 `lead` 与 `left_hand`。三个方向标志默认假，`offset` 默认 0。用外部参数逐帧重算输出，最大绝对误差不得超过 `1e-10`，输入轴须有运动。相同传动比的另一对齿数仍会触发 `topology.transmissions`。

[隐藏驱动](../examples/strict/drive.json)只替换独立轴的时间律。需冻结 `fixed.dt`，每项给出全部独立轴的 `drives`，各轴时长相同。原驱动集合或步长不符、提交的时间律与隐藏时间律相同时，保留 `incompatible.json` 并记 `executed=false`，该工况失分。出题方可显式冻结 `fixed.drives`，在发卷前排除与基准重复的时间律。

验收器从原拓扑生成装配树，按树轴序提取认证帧，重建 `model.xml` 并由 MuJoCo 独立复测几何，保存 `contact.json`。控制题也检查专项重放生成的 `mujoco.json`。两类题都拒收检测出的穿入，包括原装配后端单列的初始相邻件重叠。几何检查按装配后端的形体分组和穿入容差执行，同一刚体内的形体不做相互碰撞检查。验证范围限于声明的实体、运动和理想传动关系，未验证轮齿实际啮合、带张力或机构承载能力。

## 单稿复验

`first/<id>/<稿号>/run/` 下的 `binding.json` 绑定批次、题号、合同和该稿全部文件摘要。`base/` 与 `test-001/` 等目录分别保管各工况的 `records/` 和使用的采样序列或派生规划。控制工况始终使用原规划。动力学和拓扑的隐藏规划由验收端按冻结输入从原件派生。以上内容均留在验收方。

以下命令接续[批次示例](batch.md)，由验收方保存 `issued.json` 和首轮 `batch.json`，在仓库根目录运行。真实复核应从独立保管的记录取得两个指纹。`submission_sha256` 为整份交卷快照的摘要，和单个 `plan.json` 的摘要不同。

```sh
PYTHONPATH=scripts python3 -B - <<'PY'
from pathlib import Path
from planning import load
from robotics.strict import judge

fp = load(Path('issued.json'))['fingerprint']
cases = load(Path('first/batch.json'))['cases']
case = next(row for row in cases if row['id'] == 'vent')
result = judge(Path('locked'), 'vent', Path('answers/vent/0'), Path('first/vent/0/run'),
               fingerprint=fp, submission_sha256=case['attempts'][0]['submission_sha256'])
print(result['status'], result['first_unmet'])
assert result == load(Path('first/vent/0/score.json'))
PY
```

`judge` 只读重放，不读取 `score.json` 作为判据。上例最后一行单独比较历史评分。省略 `submission_sha256` 仍核对原工程与运行绑定，但若原件和证据同时被整套替换，需靠外部交卷摘要识别。`reproduced=true` 表示能复现，失败也可复现。缺件、指纹错误、输入或证据与重放不符时返回 `unreproduced`。仅当全部工况和题面通过且无人工行时，`ok=true`、`status=requirements_passed`。控制运行会记录本机时钟，跨轮比较使用 `--prior` 的交卷摘要和结论，同一份原始记录的单稿复验则可逐项比对评分。

## 回归验证

从仓库根目录执行 `OPENBLAS_NUM_THREADS=1 python3 -B -m unittest discover -s tests -p 'test_strict*.py' -v`。普通测试只依赖仓库样例和仿真环境。设置 `RSQ_TEST_STRICT_OUT` 可将各项证据留在一个新的外部目录。

另设 `RSQ_TEST_STRICT_BLIND` 指向旧卷的 `questions/`、`lock/`、`answers/` 共同父目录，`RSQ_TEST_STRICT_REVIEW` 指向四个反例的 `answers/` 和 `overlap/` 共同父目录，可启用[历史回归](../tests/test_strict_review.py)。测试重冻旧题核对原指纹，再把原题与补充约束另封为新版，分别保留原稿和反例的命令、退出码、批次评分及单稿复验结果。补充约束仅用于回归，不追溯改变旧卷成绩。
