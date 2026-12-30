# 0.7 作业验收练习

本页记录 0.7 的验收口径。0.8 可复核旧包的统计数据，但旧回执和截图缺少新版作业绑定，不计入自动来源或截图验收。完整练习见 [0.8 示例](demo08.md)。

示例包只使用合成问卷和六行练习数据。IBM 原始输出、回执和截图包含本机路径、窗口信息和时间。三份清单检查的范围不同，放在同一个解压目录，可任选其一复核。每次 `--out` 使用新文件名。

```sh
spssq assignment verify assignment.json --out before.json --json
spssq assignment verify provenance.json --out source.json --json
spssq assignment verify screenshots.json --out shots.json --json
```

- `assignment.json` 检查独立样本 t 检验与 Pearson 相关。两题四项，Q1 的效应量仅跨输出比对。Q1 的 Welch 双侧 p 约 0.071，Q2 的相关系数约 0.626。
- `provenance.json` 对同一作业再要求两份引擎回执和对应原件。移动整个目录可以复验，单独替换输入或回执会影响核验。
- `screenshots.json` 单独检查 Q7 的变量视图、频率对话框和 `group` 表三项截图。目检表中有效 5、缺失 1，频数 2、3，有效百分比 40%、60%。此清单只核对采集记录与 PNG。

返修演练时把整份示例另存到旁边的 `revised` 目录，只将副本 `data/survey.sav` 中第一行 `score` 加 10，保留字段顺序、变量格式及其他值。在原目录执行以下两个动作。

```sh
spssq assignment verify ../revised/assignment.json --out after.json --json
spssq assignment diff before.json after.json --json
```

旧统计结果与新数据不符时，第一条命令预期退出 5 并保留报告。第二条应将 Q1 列入 `recompute`，Q2 列入 `reusable`。对 `provenance.json` 做同样试验，Q2 仍需复核整份输入文件的来源。修改后重新生成受影响的证据，另存一份最终验收快照。
