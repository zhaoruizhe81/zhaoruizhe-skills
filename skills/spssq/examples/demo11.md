# spssq 0.11 实机样例

解压后在样例根目录运行。数据为合成练习，原生文件和回执保留了测试路径和时间。以下命令可离线执行。

## 按题验收

```sh
spssq assignment verify assignment.json --json
spssq assignment verify provenance.json --json
spssq assignment verify screenshots.json --json
spssq assignment verify q9/assignment.json --json
spssq engine check --run-dir output/Q1 --json
```

四份清单分别有 4、6、3、1 项。Q1 和 Q2 的第 3 版回执来自独立的 IBM 后台运行。检查 `passed`、`file_issues` 和各项的 `unverified`。第二份清单还核对来源和运行参数。前两份清单共用同一对作业输出，不应重复累计工作量。

## 比对实际图面

```sh
spssq spv render render/group.spv --index 6 --png render/group.png --json
spssq spv render render/library.spv --index 6 --png render/library.png --json
spssq spv render render/labelled.spv --index 6 --png render/labelled.png --json
```

同名 JSON 记录 IBM 导出时的比对结果。两组频数图的值为 2 和 3，四馆图依次为 1260、945、680、1085。`bar_geometry_verified=true` 表示实色竖柱的排列、宽度和相对高度符合预期。请另看 PNG 中的标题、刻度和文字。`labelled/` 另有带标签的 SAV、语法和输出，核对原始编码时可用下方命令。

```sh
spssq oxml frequencies labelled/output.xml --sav labelled/input.sav --spv labelled/output.spv --variables group --bar-data --json
```

## Q11 保存与恢复

`q11/` 中的 SAV 和 SPV 来自另一次 GUI 练习。`output.pdf` 依据原生表格重排并嵌入中文字体，`preview.png` 为最终 PDF 的渲染。`verification.json` 摘录原生导出、重排和交付文件的 SHA-256。核对交付文件时使用 `output.pdf` 与 SPV 各自的摘要。原生 PDF 及恢复所需的运行目录保留在测试机，普通样例目录不用于 `resume`。

其余中英文十种方法、非等组 t 检验和 Q10 见 [历史样例说明](demo10.md)。清单应使用本包中的新回执。
