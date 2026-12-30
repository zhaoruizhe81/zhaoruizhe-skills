# spssq 0.10 实机样例

解压后在样例根目录执行命令。所有数据均为合成练习。IBM 原件和截图记录保留了测试环境的路径、窗口或时间。离线核验无需打开 SPSS。

## 非等组独立样本 t 检验

```sh
spssq stats independent-t --sav unequal/input.sav --params-file unequal/params.json --xml unequal/output.xml --spv unequal/output.spv --json
```

两组各有 18 人和 30 人。检查 `oxml_checked` 和 `spv_checked` 均为 3 表 36 格。`statistics.effect_sizes.cohens_d` 的点估计约为 −0.357，95% 区间约为 [−0.944, 0.234]。Glass’s Δ 用第二组标准差作分母。不要把该组序与另一份作业的组序混用。

`zh/` 和 `en/` 各有十个单过程目录，共用 `survey.sav`。`acceptance.json` 每项依次给出方法参数、检查字段和参考值。下面用中文主成分样例核对两个成分的 Varimax 旋转结果。

```sh
spssq stats factor --sav survey.sav --params-file verify-factor.json --xml zh/factor/output.xml --spv zh/factor/output.spv --json
```

## 带值标签的频数图与保存恢复

```sh
spssq oxml frequencies labelled/output.xml --sav labelled/input.sav --variables group --spv labelled/output.spv --bar-data --json
spssq spv inspect q10/Spssq_577d341e312b.spv --json
```

`labelled/` 用编码 11、12 表示一组、二组，柱高为 2、3。`q10/` 是另一份 GUI 练习，原码为 1、2。IBM 保存完成后模拟丢回执，恢复时只核验原件。`q10/output.pdf` 从查看器内容重排并嵌入中文字体，`preview.png` 为渲染预览。对照原生 SPV 检查有效 5、缺失 1 和有效百分比 40%、60%。样例未包含活动桌面或可重放的断点。

## 多题验收与反向测试

```sh
spssq assignment verify assignment.json --json
spssq assignment verify provenance.json --json
spssq assignment verify screenshots.json --json
spssq assignment verify q9/assignment.json --json
```

四份清单沿用先前真实采集的原件，预期分别通过 4/4、6/6、3/3、1/1。查看整份报告的 `passed`、`file_issues` 和各题 `unverified`。截图仍需人工核对图面。

在解压目录的副本中，将 `output/Q1/output.xml` 的 `text="-.477"` 换为 `text="9.999"`，保持 `number` 和 SPV 不变。再次验收 `assignment.json` 应退出 5，Q1 两项失败，Q2 仍通过。恢复原件后再做其他练习。
