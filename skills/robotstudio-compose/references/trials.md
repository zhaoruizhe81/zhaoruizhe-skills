# 闭环组合题验收

出题方冻结完整的 v4 工程、实测判据和私有工况。每份答卷只给出控制器参数和题目开放的程序。评定方在每个工况下从初态重新运行 MuJoCo，再从原始子步、控制记录和实际扫描帧复核结果。

若只发自然语言题面、由答题人从零设计机构和程序，使用[开放式考试](openexam.md)。

## 运行开发样例

在仓库根目录使用已装项目依赖、NumPy 和 MuJoCo 的 Python。每次冻结和评分都使用新目录，报告放在题单、交卷和证据目录外。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py trial-lock examples/trials/suite.json --out locked --report issued.json
F=$(python3 -B -c 'import json; print(json.load(open("issued.json"))["fingerprint"])')
python3 -B scripts/rsq.py trial locked examples/trials/submissions --fingerprint "$F" --out result --report score.json
python3 -B scripts/rsq.py audit-trial locked examples/trials/submissions result --fingerprint "$F" --report replay.json
```

示例包含送料轴和分度台两题。送料首稿在延迟丢包工况停机，修订稿恢复后完成动作。预期首稿通过 1/2、终稿通过 2/2，两个独立负样本均被拒收。示例源码包含隐藏工况和答案，仅用于开发复现。

**正式收卷前独立留存 `issued.json` 及其中的 `fingerprint`，只分发 `locked/public/` 的副本。** `lock.json`、`private/`、原始题单、输入文件、评分报告和运行证据均由评定方保管。分别留存各轮收到的原始交卷及结果快照。题单指纹只绑定出题时已有的文件，收卷顺序和人员隔离需由评定方记录。

## 出题与交卷

[题单](../examples/trials/suite.json)使用 `version=1`，包含 1 至 128 个 `cases`。题号唯一，以小写英文字母起始，可含小写字母、数字、下划线和连字符，最多 40 字符。文件名相对题单目录，禁止外部引用、上级目录和符号链接。

```json
{
  "version": 1,
  "cases": [
    {"id":"press", "plan":"press.json", "brief":"press.md", "hidden":"press-hidden.json",
     "editable":["servo","program"], "negative":["early-release.json"]},
    {"id":"index", "plan":"index.json", "hidden":"index-hidden.json", "negative":["idle.json"]}
  ]
}
```

- `plan` 须给出完整 v4 工程，包含 `physics`、`servo`、`checks` 及内嵌的 `mechanism`、`topology`、`morphology` 三者之一。可含 `sensors`、`samples` 和 `bindings`。机构与模块均须自包含。`brief` 可选，文字说明由出题方核对，自动评分以冻结的机器判据为准。
- `editable` 默认为 `["servo"]`。内嵌 v3 机构可启用 `["servo","program"]`。`public/题号/assignment.json` 列出必交字段和每轴上限。公开的 `plan.json` 隐去 `servo` 和 `mechanism.program`。程序固定时由评定方从私有原卷恢复。`morphology` 在冻结时搜索一次，公开选定的拓扑，私存原需求、`search.json` 和 `topology.json`。复验每题重搜一次并逐字节核对，两次搜索之间的各稿和工况共用选定机构。
- `hidden` 是含 1 至 32 个不同扰动对象的 JSON 文件。每个扰动单独应用到原工况。同一稿在原工况和全部隐藏工况下都须通过。`negative` 是可选的错误答卷文件名数组，最多 16 份。负样本须能通过输入校验并实际参与验收。

交卷路径为 `交卷根目录/题号/0/plan.json`。每稿目录只有一个普通文件。修订稿按 `1`、`2` 连续编号，保留此前所有原稿。缺交题可以省略整个题号目录。答卷须恰好包含 `editable` 规定的字段，例如 [分度台答卷](../examples/trials/submissions/index/0/plan.json)或[送料修订稿](../examples/trials/submissions/press/1/plan.json)。`program` 完整替换 `mechanism.program`。电机上限和原卷 `servo.axes` 指定的较低上限始终生效，省略时继承，调高即判无效。提交人无权改动机构、物理参数、输入、传感器、绑定和验收判据。

## 工况和实测

[送料扰动](../examples/trials/press-hidden.json)分别模拟传感器延迟丢包、提高质量和电机摩擦并推迟解锁。允许的扰动字段如下。

| 字段 | 可变化的内容 |
| --- | --- |
| `physics.links.连杆` | `mass`、`friction` |
| `physics.loads.负载` | `mass`、`friction`、初始 `pose` |
| `physics.motors.电机` | `damping`、`frictionloss` |
| `sensors.通道` | `delay`、`max_age`、`noise`、`bias`、`seed`、`faults` |
| `samples` | 仅内嵌 v3 的外部采样数组，整组替换 |

`delay` 与 `faults` 的 `start`、`steps` 按物理步计，`samples` 的 `tick` 按控制周期计。`bindings` 把模拟输入绑定到传感器，外部 `samples` 禁止再写入该输入。验收按控制拍末到达的有效包核对下一次扫描的序号、原始采样时刻、数值和电平。无效包不刷新时间。提前结束导致预定故障或采样尚未出现时，即使单项工程判定通过，该工况仍失败。

`trial-lock` 逐一编译原工况和所有隐藏工况，检查初态接触和扫掠、各输入名称与来源、样本结构、布尔或模拟数值、序号、时间戳、有效期及空档。外部采样须按周期递增，每行非空，同一路每拍限一次。控制超时与 60000 个物理步共同限定可用时钟，延迟、故障到达以及必需通道从丢包或卡死恢复的时刻均须在预算内。无效卷在输出锁卷前报错，评分也重新校验旧卷，不计入答题失败。此处不预测解题程序会在哪一拍结束。

全部工况验证后再去重。`seq` 必须是非负整数，同一路严格递增。仅比较工况差异时，忽略合法序号和同拍不同端口的包顺序。到达拍 `tick`、信号名、采样时刻 `t`、原始值、物理参数和传感器配置均参与比较，因此改变新鲜度或环境仍可形成不同工况。原件、实际送包和重放保持原序号与顺序。

v3 机构自带的 `checks` 与顶层 `checks` 一同验收。题目至少要有 `axis`、`at`、`visits`、`interlock`、`load`、`force` 或 `window` 之一。只有固定轨迹题可单独依靠 `tracking` 或跟踪误差窗口验收。`steps.jsonl` 首行是初态，后续每行由步首指令和积分后的实测状态组成。关节末位、工具和负载位置以末行实测为准。跟踪误差比较实测位置与插值后的原始参考。`visits` 只认完整实测控制帧。`window` 逐步复算 `(start,end]`，窗口为空或未到达末时刻均失败。联锁要求实际出现高电平，逐物理步检查工具位姿，覆盖下降沿所结束的区间。中途停机时同时保留完整扫描之外的末步及可用的停机记录。

## 结果与复验

`result/trial.json` 保留逐题逐稿结论。`first`、`final` 统计首稿和最后一稿通过的题数，`first_rate`、`final_rate` 的分母始终是冻结的 `total`。`negative_total` 和 `negative_rejected` 单列，负样本不参与解题统计。有负样本意外通过时整批为 `negative_failed`。每稿保留 `submission.json` 原始字节和 `attempt.json`，每个 `base/` 或 `test-001/` 等工况保留组装后的 `plan.json` 和 `records/`。负样本另存为 `题号/negative-编号/`。

| 状态 | 含义 |
| --- | --- |
| `missing` | 该题缺交或该稿目录为空 |
| `invalid_submission` | 答卷解析、白名单、轴限值或工程预检失败 |
| `project_failed` | 闭环运行停机或实测判据失败 |
| `requirements_failed` | 工程自验通过，独立读数或扰动覆盖未通过 |
| `passed` | 该稿全部工况通过，或整批终稿通过且所有负样本均被拒收 |
| `unreproduced` | 题单、交卷、证据或复算结果与原记录不符 |

`audit-trial` 只读复算，保留原裁决。原拒收重放一致时 `ok=false`、`reproduced=true`。换卷、改写测量值或删改验收结论时 `reproduced=false`。命令成功退出 0，验收未通过或复验不一致退出 1，冻结或评分输入错误（如指纹不符、目录编号非法）退出 2。
