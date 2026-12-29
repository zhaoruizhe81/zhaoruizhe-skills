# 用 IBM 后台引擎执行 SPS

需要 IBM 实际计算、OMS 表或原生 SPV 时用本流程。已有输出可直接从下方「核验」开始。交互截图和桌面未保存的编辑见 [GUI 操作](gui-operations.md)。

## 派发前

1. 在执行机的技能目录运行 `python scripts/selfcheck.py --require engine --json`。需要 Windows、IBM Statistics 及同目录的 `statisticspython3.bat`。特殊安装位置给自检和提交命令分别传 `--exe`。自检不启动 IBM，许可仍需核实。见 [Windows 安装](../README.md#在其他-windows-电脑安装)。
2. 对照题目和落盘 SAV 核实变量名、值标签、用户缺失、过滤、拆分和权重。后台只载入 `--sav` 的副本。若以桌面更改为准，先核实另存文件。语法自行读取或创建数据时可省略 `--sav`。
3. 检查 UTF-8 `.sps` 的输入、分析选项、文件写入和扩展调用。它按当前用户权限执行，相对路径从新运行目录解析。保留外层 OMS 和引擎文件名。逐题指定尚不存在的输出目录，记录题号、本机唯一 `--action-id`、`--out` 和返回的 `job_id`。按作业清单验收来源时，`--question` 与清单题号须完全一致。

## 一次提交

Windows PowerShell 中由 `spssq.cmd` 调用。以下示例在技能目录运行，`$work` 指向作业目录，`$sav`、`$sps` 为已核实的输入路径。每次执行后查看 `$LASTEXITCODE` 和 JSON，出错先查 [中断恢复](recovery.md)。

```powershell
$id = [guid]::NewGuid().ToString('N')
$d = Join-Path $work $id
.\spssq.cmd engine start $sps --sav $sav --out $d --question q1 --action-id $id --json
.\spssq.cmd engine status --run-dir $d --json
```

远程或耗时分析选 `start`，需同步等待时将第一条引擎命令的 `start` 换成 `submit`。同一分析只发一次。`--language` 可选 `zh` 或 `en`，默认中文。`--timeout` 为 1 至 86400 秒，默认 180 秒。超时后原任务可能仍在运行。见 [同步频数示例](../README.md#从-sav-在后台计算) 和 [异步主成分示例](../README.md#长任务和迟到回执)。

## 核验

1. `state=captured` 后执行 `engine check --run-dir $d --json`。确认 `intact=true`、`inventory.procedures` 和表图数量符合题目。该检查复核 `analysis.sps`、可选 `input.sav`、`output.xml`、`output.spv` 等文件的摘要与结构，返回 `validated=false`。保留 `engine.json` 和回执。
2. 对同一次运行的输入和两种输出核对数据。标准频率用 `oxml frequencies`，每变量一张频数条形图才加 `--bar-data`。描述统计、交叉表、一元回归见 [三方核验](../README.md#对照-savoxml-和-spv)。检验、问卷等见 [十项复算](../README.md#十项离线复算)，同时传 `--xml` 与 `--spv`。多过程或特殊模型先 `oxml inspect`，按原题另行复算。
3. 分开报告有效样本、关键统计量、跨文件一致性和 `unverified`。核对最终 SPV 的图例、标签和版面，参见 [SPV 读写与验收](spv-format.md)。
