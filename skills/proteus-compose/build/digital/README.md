# 第二阶段验收记录

[下载三份 Proteus 工程和同名 HEX](digital-projects.zip) · [清单、源码与复现命令](../../examples/digital/README.md) · [外设字段](../../references/digital-peripherals.md)

## 原生工程

三个示例在 Windows 用 Keil C51 编译、BL51 链接、OH51 导出 HEX，均零警告、零错误。`compose --snapshots` 生成工程并严格回读。`verify` 在 Proteus 8.17 中打开副本，导出原生 SDF 并检查 ERC。三份报告都记录原件未变，工程和固件摘要与交付文件一致。

| 工程 | 原生器件 / 归一化网络 | SDF 差异 | 原生 ERC | 证据 |
| --- | --- | --- | --- | --- |
| [矩阵键盘](out/matrix/matrix.pdsprj) | 28 / 45 | 0 | 0 错误 | [原生报告](native/matrix/079ac3da1ef6415d913383ca5186fe0c/verify.report.json) · [原理图](matrix.svg) · [PNG](matrix.png) |
| [双位显示](out/display/display.pdsprj) | 13 / 46 | 0 | 0 错误 | [原生报告](native/display/7329f03e4c1b490ca41f743a6607de9a/verify.report.json) · [原理图](display.svg) · [PNG](display.png) |
| [按键和脉冲](out/outputs/outputs.pdsprj) | 10 / 39 | 0 | 0 错误 | [原生报告](native/outputs/6eb7ef2e026348778c839b93e9bb7739/verify.report.json) · [原理图](outputs.svg) · [PNG](outputs.png) |

**电气检查的限制。** 单独运行 `prq.py check` 后，[矩阵](matrix.erc.json)通过，退出码 0。[双位显示](display.erc.json)的 8 条段线及 2 条位选输入驱动条件待验。[按键和脉冲](outputs.erc.json)的 LS1 输入驱动与 MCU 总负载待验。后两份离线报告退出码均为 3。BZ1 的 `VNOM=5V` 和 `LOAD=2200` 为本例设置的仿真参数。实际电流、亮度和声音未测。

## 离线功能

Mac 与 Windows 均使用 uCsim 0.9.12 执行相同 HEX，绑定上表工程的电气快照。每端四个正例共 67 条断言全部通过。三个反例各自以退出码 1 命中指定错误。两端各七组原始轨迹与复判的 `trace.jsonl` 摘要、输入绑定和判定一致。详见 [Mac 汇总](mac/results.json)和 [Windows 汇总](windows/results.json)。

| 场景 | 实测 |
| --- | --- |
| [矩阵键与段码](mac/matrix/simulate.report.json) | 按 `5`、`A` 后列线有反馈，段码分别匹配，释放后消隐。共 8 条断言 |
| [全键扫描](mac/all-keys/simulate.report.json) | `0` 至 `F` 各按 7 ms、释放 5 ms。32 个输入动作，48 条断言。另在 Mac 上[复判 Windows 记录](cross-replay/simulate.report.json) |
| [双位显示](mac/display/simulate.report.json) | 2–36 ms 内解码为 `1.2`，两位分别采到 17 和 16 次选通，最慢刷新约 490.20 Hz，无同时选通 |
| [按键联动](mac/outputs/simulate.report.json) | 10 条断言。6–34 ms 内测得 27 个完整周期，周期 1002 µs，有效电平 250 µs，约 998.004 Hz、24.9501%。释放后关灯、撤销使能并停止脉冲 |

反例分别将[小数点](mac/wrong-digit/simulate.report.json)、[预期频率](mac/wrong-hz/simulate.report.json)和[空闲键集](mac/wrong-key/simulate.report.json)写错。首个差异发生在 2436、7015、1110 µs。发布包保留用于复判的 `trace.jsonl`。重新采集可得到 `run/pins.vcd` 与模拟器日志。

`simulate` 的结论限于固件执行、数字输入和信号解码。Proteus 内部未做鼠标按键或动态画面功能验收，`execution` 和 `function` 保持 `untested`。

## 回归

`python -B -m unittest discover -s tests` 在 Windows 通过 250 项，在 Mac 通过 249 项、跳过 1 项需要真实器件库的测试，两端退出码均为 0。旧版 [v1 四键八灯](replay-v1/simulate.report.json)和 [v2 换脚工程](replay-v2/simulate.report.json)的历史记录复判通过。
