# 0.8 作业验收练习

在示例包解压目录运行，使用已安装的 spssq 0.8。以下检查可离线完成。输入均为合成数据，原生输出、截图和回执保留采集机路径、窗口信息和时间。每次 `--out` 使用新的文件名。

## 确认结果与来源

```sh
spssq assignment check assignment.json --json
spssq assignment verify assignment.json --out before.json --json
spssq assignment verify provenance.json --out source.json --json
spssq assignment verify screenshots.json --out shots.json --json
```

| 清单 | 预期 | 检查内容 |
| --- | --- | --- |
| `assignment.json` | 4/4 | `survey-01` 的 Q1 独立样本 t 检验和 Q2 Pearson，各核对统计量及原表。Q1 效应量只对照 XML 和 SPV。 |
| `provenance.json` | 6/6 | 在上述四项基础上，分别检查 Q1、Q2 的作业和题号、任务 ID、派发、回执、SAV、语法、XML 和 SPV。移交时保留整个目录结构。 |
| `screenshots.json` | 3/3 | `windows-Q7` 的 Q7 变量视图、频率对话框和 `group` 透视表。核对保存版数据和截图记录。另请目检表中有效 5、缺失 1，频数 2、3，有效百分比 40%、60%。 |

通过率只涵盖清单明确列出的要求。核对报告的 `unverified`，再判断是否需要人工检查。可对副本单独移除 `output/Q1/receipt.json`，此时验收 `provenance.json` 应退出 5，基础统计清单仍可复核。

## 检查单侧缺失

Q3 属于独立的 `survey-missing` 作业，不计入上面三份清单。x 有 61 个有效值，y 有 60 个，Pearson 双侧检验使用 60 对完整数据。预期 `statistics.n_by_variable` 分别为 61 和 60，`n` 为 60，相关系数约为 0.62630009。

```sh
spssq engine check --run-dir output/Q3 --assignment-id survey-missing --question Q3 --json
spssq stats pearson --params-file xy.json --sav output/Q3/input.sav --xml output/Q3/output.xml --spv output/Q3/output.spv --json
```

## 比较返修影响

将示例目录复制到相邻的 `revised` 目录。只把副本 `data/survey.sav` 第一行的 `score` 加 10，保持变量属性、顺序及其他数据不变。在原目录执行以下命令。

```sh
spssq assignment verify ../revised/assignment.json --out after.json --json
spssq assignment diff before.json after.json --json
```

第一条命令预期退出 5 并保留报告。基础清单中 Q1 需要重算，Q2 可复用。若使用 `provenance.json`，整份 SAV 已变化，Q2 的来源也需重新核验。只修改证据的来源声明时也要检查 `reverify` 和逐题原因。
