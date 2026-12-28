# 冻结题单和批量验收

新批次使用[严格验收](strict.md)。清单写 `"version": 2` 或省略版本。出题方在收卷前写好[题面断言](challenge.md)、工程约束和各工况，按清单所在目录填写相对路径。[三域示例](../examples/strict/suite.json)的完整清单如下。

```json
{
  "version": 2,
  "cases": [
    {"id":"vent", "brief":"vent.md", "engineering":"vent.json", "inputs":"samples.json", "hidden":"switch.json"},
    {"id":"lift", "brief":"lift.md", "engineering":"lift.json", "hidden":"load.json"},
    {"id":"feed", "brief":"feed.md", "engineering":"feed.json", "hidden":"drive.json"}
  ]
}
```

从仓库根目录运行。下例用已装项目依赖、NumPy、MuJoCo 的 Python 和 `jq`。每轮使用新目录，把 `--report` 放在封卷、交卷和结果目录外。

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B scripts/rsq.py batch-lock examples/strict/suite.json --out locked --report issued.json
FINGERPRINT=$(jq -er '.fingerprint' issued.json)
```

将 `issued.json` 中的 `fingerprint` 独立保管。**只发 `locked/public/题号/` 的副本。** `locked/private/`、`lock.json`、原清单、出题源码、验收记录和报告留在验收方。改题或改输入要重新冻结。核验指纹取自出题方留存记录。

## 收卷与判分

收件目录为 `交卷根目录/题号/版本号/plan.json`。规划依赖的模块放在同一稿的相对路径。每题首稿编号 `0`，至多另交 `1` 和 `2` 两次修订，旧稿原样保留。题号只能使用小写字母、数字、下划线与连字符，以字母开头。未交卷的题不用创建目录。以下命令从开发例建立一批交卷数据。

```sh
mkdir -p answers/vent/0 answers/lift/0 answers/feed/0
cp examples/strict/answer/plan.json answers/vent/0/plan.json
cp examples/dynamics/transfer.json answers/lift/0/plan.json
cp examples/topology/transmission.json answers/feed/0/plan.json
python3 -B scripts/rsq.py batch locked answers --fingerprint "$FINGERPRINT" --out first
```

预期三题、七个工况全部通过，退出 0。整批有题未通过时退出 1。指纹不符、清单非法、目录或轮次错误等会中止批次，退出 2。单份工程解析或执行异常记作 `execution_error`，继续处理其余稿件。

`first/batch.json` 中 `first`、`final` 为首稿及末稿完整通过的题数，`first_rate`、`final_rate` 始终以冻结的 `total` 为分母。`pending` 为有人工待核条款的题数，`outcomes` 保留末稿的状态分布。缺交、执行失败、原题不合格、只通过部分条款均不计作完整成功。每稿的 `attempt.json` 保留结论和交卷指纹，`run/` 存放运行证据，完成复验后写出逐项 `score.json`。只读复核单稿见[严格版复验](strict.md#单稿复验)。

```sh
python3 -B scripts/rsq.py batch locked answers --fingerprint "$FINGERPRINT" --prior first/batch.json --out second
```

`--prior` 指向由验收方保管的上一轮汇总。程序重跑原稿、比较旧稿内容与结论，拒绝替换或少交已验版本。首轮缺交数 `missing_first` 保留到后续各轮。补交后 `late_submissions` 增加，该题只计入最终成绩。每轮使用新目录，并传入紧邻的上轮汇总。锁定和回放只能证明原题与交卷文件的一致性。人选、隔离措施、提示次数及被排除的任务类型仍需单独记录。

## 旧版复验

显式 `"version": 1` 保留[旧清单](../examples/suite.json)和 `rsq.batch/1` 的原有语义。每题必填 `id`、`brief`、`rules`，控制题可选 `inputs`，封卷直接按题号分目录。旧卷继续使用原来的批次指纹，`batch` 核对指纹后自动识别版本。新增的工程约束和隐藏试验只在新卷计分。

```sh
python3 -B scripts/rsq.py batch-lock examples/suite.json --out legacy-lock --report legacy-issued.json
mkdir -p legacy-answers/sort/0 legacy-answers/lift/0 legacy-answers/closure/0
cp examples/control/inspect.json legacy-answers/sort/0/plan.json
cp examples/dynamics/transfer.json legacy-answers/lift/0/plan.json
cp examples/topology/coupled.json legacy-answers/closure/0/plan.json
python3 -B scripts/rsq.py batch legacy-lock legacy-answers --fingerprint "$(jq -er '.fingerprint' legacy-issued.json)" --out legacy-first
```

旧开发题 `sort` 保留称台标定的人工核对行，预期 `covered_passed`，整批通过 2/3，退出 1。
