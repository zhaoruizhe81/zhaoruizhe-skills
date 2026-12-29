# spssq 0.5 样例复核

将样例包解压到独立目录。在该目录打开 PowerShell。以下命令使用本次部署的 Windows CLI，其他安装位置按实际路径调整 `$q`。

`reg-zh`、`reg-en`、`crosstabs`、`cross-en`、`desc`、`stats01`、`graphs`、`gpl` 各含原始练习数据 `input.sav`、语法 `analysis.sps`、IBM SPSS 27 输出 `output.spv` 及 `output.xml`。前六份用于统计复核，后两份用于读取原生图表数据。

```powershell
$q = "$env:LOCALAPPDATA\spssq\spssq.cmd"
$d = 'reg-zh'
& $q oxml regression "$d\output.xml" --sav "$d\input.sav" --spv "$d\output.spv" --dependent id --predictor group --json
$d = 'crosstabs'
& $q oxml crosstabs "$d\output.xml" --sav "$d\input.sav" --spv "$d\output.spv" --row group --column id --json
$d = 'desc'
& $q oxml descriptives "$d\output.xml" --sav "$d\input.sav" --spv "$d\output.spv" --variables id group --json
& $q spv series .\graphs\output.spv --index 4 --json
& $q spv series .\graphs\output.spv --index 8 --json
& $q spv series .\gpl\output.spv --index 4 --json
```

英文回归和交叉表改用 `reg-en` 和 `cross-en`。英文描述统计使用 `stats01`，只传 `--variables id`。统计核验成功时检查 `validated`、`spv_tables_verified`、`spv_checked` 和 `unverified`。回归样本只有 5 个完整个案，供测试使用。

`direct` 中另有三份用 JSON 独立生成的 SPV，分别展示混排表、折线图与散点图。PNG 来自 SPSS 查看器导出。这些示例各自使用同名 JSON 里的数据，与上面的练习数据无关。

```powershell
& $q spv inspect .\direct\mixed.spv --json
& $q spv series .\direct\line.spv --index 2 --json
& $q spv series .\direct\scatter.spv --index 2 --json
```
