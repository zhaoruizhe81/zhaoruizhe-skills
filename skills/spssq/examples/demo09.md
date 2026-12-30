# 0.9 查看器恢复与验收练习

在示例包解压目录用 spssq 0.9 运行。数据均为合成练习，原生输出和截图记录保留了测试机的路径、窗口和时间信息。

## 核对 Q9 原件

这次在 SPSS 创建查看器之后、命名之前模拟中断。`resume prepare` 确认原窗口并完成命名，随后只提交了一次频数分析。样例包提供已保存的结果，不包含可恢复的活动桌面。

```sh
spssq assignment verify q9/assignment.json --json
spssq evidence verify q9/shot-pivot --assignment-id windows-Q9 --question Q9 --json
spssq spv inspect q9/Spssq_5c99ab0d0343.spv --json
```

清单预期通过 1/1 项。核对 `file_issues` 为空，再查看 `q9/shot-pivot/screenshot.png` 和 SPV 中的 `group` 透视表。原数据 6 行，有效 5、缺失 1，两个类别的频数为 2 和 3，有效百分比分别为 40% 和 60%。截图针对第 5 号输出项，索引从 0 开始。

清单另登记了原生 SPV 的文件摘要。可在副本里把该文件换成 `output/Q2/output.spv`，预期整份清单退出 5 并指出文件差异。即使截图本身完好，也要检查整个报告的 `passed`。文件摘要与截图检查不代替统计解释或图面复核。

## 回归检查

根目录保留上一版采集的三份清单与 IBM 输出。进入解压目录，按下列顺序预期通过 4/4、6/6、3/3 项。

```sh
spssq assignment verify assignment.json --json
spssq assignment verify provenance.json --json
spssq assignment verify screenshots.json --json
```

来源要求还要核对单过程 SPS 和 OXML 备注语法。独立样本 t 检验的效应量仅做跨文件比对。单侧缺失和返修练习见包内 `demo08.md`。
