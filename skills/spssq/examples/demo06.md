# SPSS 27 双语核验样本

`survey.sav` 含 60 行合成数据。`zh` 和 `en` 分别存放同一版本 IBM 引擎的中文和英文输出。各目录的 `analysis.sps`、`output.xml`、`output.spv` 配套使用。IBM 自动生成的注释保留原测试路径和时间。`acceptance.json` 按方法列出参数、结果字段路径与参考值。

在解压后的样例目录中，用已安装的 spssq 核对中文主成分分析。

```powershell
spssq stats factor --params-file verify-factor.json --sav survey.sav --xml zh\factor\output.xml --spv zh\factor\output.spv --json
```

`native/report.spv` 用于测试文件整理。第一张考核表是单独构造的排版示例，与问卷无关。五张可编辑图以问卷样本为依据，通过 `native/specs` 下的 JSON 独立生成。末组来自英文单因素方差分析。`native/preview.png` 是 IBM 实际导出的五张 PNG 拼图。

完整验收在源码包根目录执行。将环境变量 `SPSSQ_DEMO` 指向本压缩包，使用已安装项目依赖的 Python 运行 `python -m unittest discover -s tests -p test_acceptance.py`。应执行两项测试，没有跳过。20 份输出中有 750 格做跨文件对照，其中 694 格另做独立复算。三类 t 检验的效应量未独立复算。
