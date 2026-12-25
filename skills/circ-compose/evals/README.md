# 陌生题复验

[题库](evals.json)中 1–4 是基础题，5–10 用于检查没有成品示例时的编排能力。从`circ-compose` 的上一级目录执行。`prepare.py` 在新目录生成三份输入工程和六个独立答题目录，记录技能与输入的 SHA-256。版本题只人为设置了冲突的版本标记，用来检查是否误报兼容性。

```bash
work=$(mktemp -d)
python3 -B circ-compose/evals/prepare.py "$work/iteration-1"
```

让答题 Agent 只看技能入口、引用文档、命令查询、各自题目和指定输入。只在 `eval-N/with_skill/outputs/` 中写项目文件。每题保留 `README.md` 说明命令、退出码、证据与未验项。除版本题外，交付 `result.circ`、`rows.json`、计算预期的 Python 脚本与 `report.json` 原始验收结果。所有向量逐行写出预期，时序题从复位开始。

| 题号 | 额外材料或要求 |
|---|---|
| 5、6 | 设计清单或项目构建脚本。记录器件查询与实际器件数量。 |
| 7 | `inputs/fault.circ` 的失败 `trace.json`，须从 R 回查到实例与数据源。 |
| 8 | `inputs/pair.circ` 的 `plan.json`、`diff.json` 和四组局部仿真的 `local.json`。 |
| 9 | `inputs/other-version.circ` 的 `inspect.json` 和 `verify.stderr`。保留原件，不发布重存副本。 |
| 10 | `inputs/pair.circ` 的 `before.png`、`after.png`、`diff.json`。用 `layout` 的结果作为 `report.json`。 |

```bash
python3 -B circ-compose/evals/grade.py "$work/iteration-1"
```

使用独立技能快照时，准备阶段调用快照的 `evals/prepare.py`，评分时在命令末尾加快照目录。评分脚本复算期望值、核对指定元件、重放向量，写入 `grading.json` 和成功复验的 `replay.json`。第 10 题按每个实例的整组端口比较，避免移动坐标造成误判。人工另看图、脚本、命令记录和版本结论。评分脚本不会执行答题者提供的 Python 脚本。
