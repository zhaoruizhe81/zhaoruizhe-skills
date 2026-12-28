# 从文字题面独立设计与验收

`exam-lock` 冻结题面、引文、判据和各工况。每个 `public/题号/` 里只有原始 `brief.md`。出题人只描述工艺、验收端口、公开条件与允许变化的范围。答题人独立设计机构、程序、物理模型和控制器，提交完整的 [v4 工程](coupled.md)。若设备和大部分程序已定，使用[闭环组合题](trials.md)。

## 最小题单

一个题单可含 1 至 128 题。题号以小写字母开头，可含小写字母、数字、下划线或连字符，至多 40 个字符，互不重复。文件名相对题单目录，禁止绝对路径、上级目录和符号链接。以下三份文件即可冻结一题。

`suite.json`

```json
{"version":1,"cases":[{"id":"stage","brief":"stage.md","rules":"stage.json"}]}
```

`stage.md`

```text
相机直线轴 Z_1 的实测行程至少 0.04 米。重力垂直向下，通常为 9.81 米每二次方秒，在 9.7 至 9.9 之间都须达到该行程。
```

`stage.json` 只供评定方使用。

```json
{
  "version":1, "domain":"相机定位",
  "requirements":[{
    "quote":"相机直线轴 Z_1 的实测行程至少 0.04 米。重力垂直向下，通常为 9.81 米每二次方秒，在 9.7 至 9.9 之间都须达到该行程。",
    "check":{"kind":"stroke","joint":"Z_1","minimum":0.04}
  }],
  "unquantified":[],
  "admission":{"joints":{"Z_1":"prismatic"}},
  "public":[{"physics":{"gravity":[0,0,-9.81]}}],
  "hidden":[{"physics":{"gravity":[0,0,-9.7]}},{"physics":{"gravity":[0,0,-9.9]}}]
}
```

这道最小题只测标量行程。若题意还涉及世界坐标、升降方向、尺寸、限速、抬升顺序或允许接触对象，须在原文中明确并另加对应约束。完整开发样例见[标定台原题](../examples/openexam/calibration.md)、[私有规则](../examples/openexam/calibration.json)、[交卷](../examples/openexam/submissions/calibration/0/plan.json)及[固定延时反例](../examples/openexam/negative/calibration/0/plan.json)。开发样例公开了答案与扰动，不计入独立盲测。

## 独立命题与审核

- `domain` 为领域名。题面使用自由 UTF-8 文字。只把需要测量或扰动的对象作为具名端口约定，名称以 ASCII 英文字母开头，后接英文字母、数字或下划线，总长 1 至 31 个字符，区分大小写。障碍物以 `obstacle/0` 等序号对应题面或 `admission.obstacles`。
- `requirements` 为 1 至 256 项 `{quote,check}`。`quote` 须是题面中连续的逐字引文，可重复。判据按数组顺序编号。`unquantified` 必填，逐条写 `{quote,reason}` 说明题意含糊、数据缺失或暂时无法测量的内容，全部量化时写 `[]`。两种引文合计须覆盖所有非空白字符，包括标点。保留原有换行符，跨行引用在 JSON 中转义。
- 锁卷检查名称、类型、时序、工况差异、可测目标和部分直接冲突。程序只核对引文位置和约束格式。独立审核人还须逐项对照文字、量纲、数值、物理意义、扰动范围及约束完整性，避免整段引用漏掉条件。若有未量化项，报告 `pending_review` 列出题号，机械分照计，全数通过也须待人工复核。
- 每题至少有同一对象的起点与分离目标或经过点、正行程、非零接触力要求之一。单个末位、程序声称的成功、指令轨迹及输出电平不足以证明运动。验收物料时应约束实际自由负载及接触，不能只看夹具末位。对高风险的绕题方式，用原题明确指定的初态、时窗、力限和几何条件约束。

### 准入与环境

`admission` 可选。`control_dt` 固定控制周期。`inputs` 逐路给出与 v3 一致的数字或模拟外部输入，使用外部输入时须给控制周期。`joints` 指定部分轴为 `prismatic` 或 `revolute`。`max_axes` 限活动轴总数，`max_effort`、`max_speed` 限每个电机额定出力和每个活动轴额定速度。`obstacles` 可固定完整 v3 障碍物数组。未指定的实现细节留给答题人。

只有原题明确指定测点归属时才填写 `admission.mounts`。例如 `"mounts":{"Center":"Lift_1"}` 要求工具测点 `Center` 固定在连杆 `Lift_1` 上。两者名称都须出现在原文中，测点还须用于工具实测判据。准入检查从工具所在连杆沿装配树向上查找指定载体，允许直接安装或经过任意层 `fixed` 子件。遇到另一个活动关节即停止。安装在独立轴上，即使同步运动也会判为 `invalid_submission`。省略 `mounts` 时，工具的安装位置由答题人决定。此项不限定总轴数、局部轴向或驱动方式。

标定台同时检查 `Lift_1` 的关节读数和 `Center` 的实测世界坐标。`start` 要求从 `(0, 0, 0.076)` 米出发，误差至多 0.00001 米。`hold` 要求最后 0.03 秒内每个实测位置与 `(0, 0, 0.096)` 米的空间距离至多 0.0002 米。只把直线轴改向 X 会违反 `hold`。若改用另一个竖轴承载测点，则违反 `mounts`。这两项分别验证实际位移和测点归属。

`public` 至少一个，`hidden` 至少两个，每组至多 32 个。`public[0]` 是基线，交卷须显式给出相符的参数。其余工况分别在基线上覆盖指定字段，禁止引入新对象、新属性或修改判据。展开后各工况须互不相同。单位采用米、秒、弧度、千克、牛和牛米。

| 字段 | 可变化的量 |
| --- | --- |
| `physics.gravity` | 三维重力向量 |
| `physics.links.连杆`、`physics.loads.自由负载` | `mass`、`friction` |
| `physics.motors.电机` | `damping`、`frictionloss` |
| `physics.obstacle_friction` | 已声明的障碍物摩擦系数 |
| `samples` | 整组替换 `[{tick,samples:[{signal,seq,t,value}]}]`，每拍按声明的 `inputs` 复核 |

基线还可固定 `physics.dt`、`max_penetration`、`allow`、负载的 `pose` 和 `shapes`、电机的 `limit` 和 `armature`。这些项在各工况保持不变。控制器与工程使用原提交，禁止另加外部采样或篡改输入类型。机内开关与实际传感器反馈仍可自行设计。判据所需的可测轴、工具、输出、物体以及电机须在实际编译的工程中存在。隐藏环境的具体值仅由评定方保管。

锁卷先验证每路采样的信号、类型、序号、时间戳和有效期。`seq` 必须是非负整数，同一路严格递增，同一拍每路至多一个包。第 0 拍若有采样，该路立即采用更新后的值。外部输入联锁要求的电平在每个工况都须出现。有效期还须覆盖窗口、保持、完整脉冲等要求决定的必要拍数。

去重按展开后的全部公开与隐藏工况比较。保留环境参数、到达拍 `tick`、端口 `signal`、原采样时刻 `t` 和原始 `value`，从而保留新鲜度及未跨模拟阈值的数值变化。仅在比较工况时忽略合法 `seq` 和同拍不同信号的排列。只把序号从 1 换成 2、3，或将同拍两个包互换，均按重复卷报错。原始包及次序仍写入冻结档案，交卷匹配和复验照原始记录核对。不同扰动可以产生相同轨迹，去重不依据轨迹摘要。

### 观测量

可直接使用 [v4 判据](coupled.md) `axis`、`at`、`load`、`visits`、`signal`、`pulse`、`interlock`、`duration`、`speed`、`effort`、`tracking`、`force` 和 `window`。`signal` 和 `pulse` 指程序输出。`visits` 及 `axis_visits` 按顺序匹配完整实测控制帧，每帧至多一个点。`window` 按 `(start,end]` 内每个物理步末计，要求至少一步且实际运行到达 `end`，记录区间极值、失败数和首次越界。`metric` 为 `position`、`force`、`effort`、`speed`、`tracking` 时给 `axis`，其中速度、跟踪误差取绝对值。`normal` 与 `gap` 给 `a,b`，分别取一对物体的总法向力和分离标志，分离为 1、接触为 0。各步都须落在闭区间 `[minimum,maximum]`。

| 额外 `kind` | 除 `kind` 外的字段 | 读数 |
| --- | --- | --- |
| `axis_start`、`start`、`load_start` | `joint value tolerance` 或 `tool/load target tolerance` | 原始步迹首行的轴、工具、负载 |
| `axis_hold`、`hold`、`load_hold` | 对应起点字段再加 `seconds` | 末段全时窗最坏读数，时长不足失败 |
| `stroke` | `joint minimum` | 所有实测物理步和初态的轴最大值减最小值 |
| `axis_visits` | `joint values tolerance` | 各个按序命中的整拍时刻 |
| `axis_interlock` | `joint value tolerance signal high` | 指定布尔电平期间的轴位，含电平离开的步末，电平从未出现即失败 |
| `contact` | `a b minimum seconds` | 取整对物体法向力连续达标的最长一段。首末物理步号之差乘以实测步长，按十进制精确比较后再转成报告数值。`interval` 保留原始起止时刻，中断后重新计时 |

### 时限与窗口冲突

多条 `duration` 取最小上限。单次试验最多 60000 个物理步，正常结束只能落在完整控制拍上。指定双时钟时，控制周期必须是物理步长的整数倍。时限必须容纳整个窗口、保持时长及所需完整控制帧。时限 0.249 秒、控制周期 0.01 秒时，最晚只能完成到 0.24 秒。

`pulse` 计数从初始低电平开始，每个高脉冲都须有上升沿和下降沿，末帧可以恰好回低。同一输出的计数必须一致，末态须为低。高电平按最短脉宽向上取整至完整拍，至少一拍，沿用实测的 1 纳秒时间容差。每个脉冲另需一拍低电平，包含首个上升沿前的一拍，脉冲间也须回低。控制周期 0.01 秒、脉宽至少 0.011 秒时，十个完整脉冲最少需要 30 拍，十一个需要 33 拍。不同输出可并行。未指定控制周期时只用合法周期和物理步长给出的时长下界排除确定无解的要求。

`window` 按同一轴和指标或同一无序物体对和指标比较。读数区间端点相等可以共用，时间窗首端开放、末端闭合。要求分离的 `gap` 与正法向力 `normal` 也会冲突。正式考试在基线写明 `public[0].physics.dt`，并在题面给出对应步长。

- **固定物理步长**时，按实际步末时钟检查空窗和共同采样。子区间或部分交叠只要共用一个步末且读数要求互斥，锁卷就报错。仅在步间交叠的两个窗口可以同时成立。
- **未指定物理步长**时，若互斥窗口互相包含，或重叠长度至少为最大物理步长 0.01 秒，任何通过的轨迹都必须有共同采样，锁卷报错。较短的部分重叠有可能落在步间，允许冻结。私有 `contract.json`、签发及评分报告的对应题目用 `window_overlaps` 记录这些待实测区间。每项 `requirements` 为两条判据的从零起算序号，`start`、`end` 给出交集 `(start,end]`。无此类交集时省略字段。它不计为未量化项，也不自动扣分。执行时按交卷实际步长逐步验收，零样本、未覆盖末时刻或越界仍失败。

例如 `(0.0245,0.0256]` 与 `(0.0255,0.0265]` 在步长 0.001 秒时各自只采到 0.025 和 0.026 秒，可要求不同位置。步长 0.0001 秒时两窗共用 0.0256 秒，互斥要求会在锁卷时被拦截。自由步长时记录交集 `(0.0255,0.0256]`。

## 锁卷、分发、评分与复核

用已安装 NumPy 和 MuJoCo 的项目 Python。运行示例时各输出目录及报告须为新路径。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py exam-lock examples/openexam/suite.json --out lock --report issued.json
F=$(python3 -B -c 'import json; print(json.load(open("issued.json"))["fingerprint"])')
python3 -B scripts/rsq.py exam lock examples/openexam/submissions --fingerprint "$F" --out positive --report score.json
python3 -B scripts/rsq.py audit-exam lock examples/openexam/submissions positive --fingerprint "$F" --report replay.json
python3 -B scripts/rsq.py exam lock examples/openexam/negative --fingerprint "$F" --out negative --report negative-score.json
python3 -B scripts/rsq.py audit-exam lock examples/openexam/negative negative --fingerprint "$F" --report negative-replay.json
```

**分发前独立保存 `issued.json` 和 `fingerprint`，只发 `lock/public/` 的副本。** 原题单、规则、`lock/private/`、`lock.json`、归档和评分报告都留在评定方。保留各次收卷原件、收卷顺序、命题人与答题人的隔离记录。指纹只绑定冻结时的文件。代码不会证明人员隔离或题目从未泄露。

交卷树为 `题号/0/plan.json`，可按 `1`、`2` 连续修订。每稿仅接收一个自包含 v4 工程，内嵌 `mechanism`、`topology` 或 `morphology` 之一，禁止外部模块和路径。每个工况在独立初态运行。项目自检与评定方从 `steps.jsonl`、`actual.json`、`scans.json` 重读的判据都通过才计分。每稿保留 `submission.json`、`attempt.json` 和 `public-000/`、`hidden-000/` 等工况的完整工程与证据。`exam.json` 的 `total` 包含所有题目。`first`、`final` 各取首稿和末稿，缺交或空稿按 `missing` 计，`missing_first` 和 `missing` 分列，不移除分母。

试卷格式、指纹或工况错误使锁卷或评分退出 2，整批停止，不计答题失败。锁卷无法证明任意问题有解。若独立复核发现原题无解或漏项，保留原卷、指纹、证据与原因，整批作废、修订后重新冻结，禁止事后悄悄放宽阈值或只剔除失分题。答卷结构错误或违反准入为 `invalid_submission`，实际停机或自验失败为 `project_failed`，独立实测不符为 `requirements_failed`。评分未通过退出 1。

答题后由另一人提交相同目录结构的主动错误工程或变体，另跑 `exam` 与 `audit-exam`，不混入原卷解题统计。核对预期失效工况、命中判据及原始读数。缺交、格式错误或无关停机不足以证明反例命中。开发反例应在延后放行时触发 `axis_interlock`。正例评分及复验退出 0，反例两次退出 1 且复验 `reproduced=true`。重放会重新核对题面、规则、交卷、工程和轨迹字节，证据不一致时 `reproduced=false`。
