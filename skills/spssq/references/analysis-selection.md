# 按研究问题选择统计方法

每题先记下观察单位、目标量、变量及单位、组别或配对键、纳入条件、缺失规则、检验方向与显著性水平。对照[数据准备](data-preparation.md)确认实际样本。按[项目目标](../GOAL.md)，Agent 依据题意逐题判断，每次调用只做一个动作。表中各行是独立选项，勿据列名、编码或算出的 p 值自动选法。

## 选择条件与核验入口

`stats` 可只读 SAV 复算。`oxml` 下列四项都需要原过程的 OMS XML 和对应 SAV。除标准频数可处理可区分的字符串类别外，按未加权的普通数值变量准备，日期格式、权重开启或权重未知需另核。点击方法名查看实际 SPS 选项。

| 题目与设计 | 可用入口与示例参数 | 需要先确认或另行补证 |
| --- | --- | --- |
| 单个类别占多少 | [oxml frequencies](../examples/frequencies.sps) `--variables group` | 分清总人数和有效人数，核实值标签及用户缺失 |
| 连续变量的中心和离散程度 | [oxml descriptives](../examples/descriptives-pair.sps) `--variables id group` | 每列至少 2 个有效值。示例只演示核表，编号、组码的均值无业务含义。中位数、四分位数另核 |
| 两个分类变量的构成 | [oxml crosstabs](../examples/crosstabs.sps) `--row group --column id` | 二维完整个案，需 `COUNT ROW COLUMN TOTAL`。组内比例按组所在轴取分母 |
| 两个分类变量是否关联 | [stats chi-square](../examples/inference/chi-square.sps) `{"row":"group","column":"binary"}` | 独立计数，每轴至少两类，需 `CHISQ` 和 `COUNT`。检查期望数，2×2 的额外检验见下文 |
| 一组均值与预设常数比较 | [stats one-sample-t](../examples/inference/one-sample-t.sps) `{"variable":"score","test_value":50}` | 常数来源、单位和独立性。差值为样本均值减常数 |
| 同一对象两次测量或一一匹配 | [stats paired-t](../examples/inference/paired-t.sps) `{"x":"x","y":"y"}` | 同行确为一对，检查差值 `x−y` 的分布。若要后减前，传后测为 `x` |
| 两个独立组的均值比较 | [stats independent-t](../examples/inference/independent-t.sps) `{"variable":"score","group":"binary","groups":[1,2]}` | 第 1 组减第 2 组，其他组排除。明确等方差或 Welch 的依据 |
| 一个分组因素，比较多个独立组均值 | [stats anova](../examples/inference/anova.sps) `{"variable":"score","group":"group"}` | 经典单因素总体 F，检查组内残差与方差齐性。事后比较、校正和 Welch 方差分析另核 |
| 两个定量变量的线性关联 | [stats pearson](../examples/inference/pearson.sps) `{"x":"x","y":"y"}` | 双侧，成对删除，至少 3 对完整观测。对角线 N 按各列非缺失数核对，相关系数用两列均有效的个案数。显式整行删除不按该模式核验。先查散点、离群、独立性和常量列。 |
| 连续结局随预测变量如何变化 | [oxml regression](../examples/regression.sps) `--dependent id --predictor group` 为一元核表例，[stats regression](../examples/inference/regression.sps) `{"dependent":"score","predictors":["x","z"]}` 可含多个预测量 | 均为带截距 ENTER。完整样本数大于预测量数加 1，设计矩阵满秩。核对参照组、线性、残差和影响点 |
| 量表内部一致性、整组题项相关、降维 | [问卷处理](questionnaire.md) 中的 `stats reliability`、`stats correlations`、`stats factor` | 按计分手册定题组、方向和成分方案，先排查缺失、常量和重复题 |

三种 t 检验均按双侧及差值的 95% 置信区间核验。每个样本至少 2 例或 2 对，差值标准误须大于零。小样本尤其要检查组内观测或配对差值的正态性和极端值。若配对相关或 Levene 统计量无定义，即使能复算 t，也可能无法核对整张输出。数值门槛不代表样本量充分。

## 同一数据，不同问题

[合成样本](../examples/data/survey.sav)中，问 `x` 与 `y` 是否线性相关，用 Pearson。若题设说明它们是同一尺度的配对测量，问平均差，则用配对 t。只有两列等长，尚不足以确认配对。两种结果见[解读示例](statistics-interpretation.md)。

在部署根目录，若题目指定后者，将表中该行 JSON 对象单独置于工作目录的 UTF-8 参数文件，PowerShell 变量 `$p` 指向该文件。只做离线复算时可调用下列动作。

```powershell
.\spssq.cmd stats paired-t --sav .\examples\data\survey.sav --params-file $p --json
```

若核验已有 IBM 输出，改用该次分析实际使用的 SAV，并附 `--xml` 和可选的 `--spv`。先核对变量顺序、题设选项、有效样本与排除原因，再按[核验字段](statistics-interpretation.md)确定能报告的范围。

## 何时另行核验

- 多元回归先消除量纲影响，再用奇异值判断设计矩阵。极度近共线时，换列顺序就可能改变显著性判断，此时停止自动核验，核对自变量单位、重复列及派生关系。
- 两组内部的绝对离差都恒定时，Levene 检验无定义，离线结果为 `null`。不得据此判断方差相等。配对差值恒定或变化仅在输入舍入误差内时，先检查原始测量精度，不报告 t 值。常量列的相关无定义。两个有变异的变量相关恰为零时，双侧 p 为 1。相关过近 ±1 或显著性数值下溢时，另核数据及精度，勿报告 `p=0`。

- 2×2 表离线可复算未作连续性校正的 Pearson χ²。输出核验只识别标准四行卡方表。额外的连续性校正、Fisher 精确检验需对照相应原表和独立计算。配对二分类数据需按配对设计另核。
- 方差分析组内自由度或组内平方和为零，回归出现常量、完全共线或近乎完全拟合时，检查有效样本、重复列与派生公式。保留异常原因，勿通过随意删列或改值使模型可算。
- 单个有序等级、严重偏态、重复测量、聚类或复杂抽样都要重新审视模型。秩检验、Spearman、重复测量或多因素方差分析、二元逻辑回归等没有对应的专用核验入口。保留原题指定方法，记录所需原表、诊断与另行复算依据。
- 多过程、非标准布局或有警告时，用 `oxml inspect` 定位过程和备注。只完成读表时标为待核验，勿删去题设选项来匹配示例。
