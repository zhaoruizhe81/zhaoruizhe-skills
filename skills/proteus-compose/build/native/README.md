# STM32F401 原生验收记录

在 Windows 上用 Proteus 8.17.02 交互桌面采集，Mac 用原图复判。工程保留相对固件名。使用副本打开，保留原文件供摘要核对。见[运行命令](../../references/native.md)、[源代码及清单](../../examples/stm32f401/native/README.md)和[兼容性记录](../../references/f401-compatibility.md)。

发布副本隐去了日志和报告中的主机名与本机目录，并遮盖了 ERC 截图及其 OCR 文本中的编译目录。两份工具链验证报告的 `identitySha256` 对应随附的 SysTick 构建报告。原生工程、网表、固件、仿真采样和录像均保留原始字节。

| 目录 | 证据与结论 |
| --- | --- |
| [base](base/) | [生成报告](../../examples/stm32f401/native/evidence/compose.report.json)记录 21 个器件及 6 个发布文件。[原生回读](base/verify.report.json)和 [SDF](base/f401-native.SDF)匹配，[ERC 截图](base/erc.png)为零错误。OCR 文本存在误识，优先看截图。[真库测试](n1-windows-power-models-tests.log)通过 8 项。 |
| [terminal](terminal/) | 从基准工程自动放置、接线、保存并重开。[终端报告](terminal/instrument.report.json)核对 22 个器件、93 组网络和 9600 8N1 配置。 |
| [scope](scope/) | 从同一基准工程独立添加示波器。[示波器报告](scope/instrument.report.json)核对 22 个器件、94 组网络。A 接 PA6。 |
| [button](button/) | 使用[原有按键工程](../stm32f401/out/button/button.pdsprj)。[五步记录](button/native.report.json)中 PA0 和 PC13 同步呈高、低、高。[主窗口录像](button/run.mp4)长 7.3 秒。 |
| [peripherals](peripherals/) | 运行终端工程。[七步记录](peripherals/native.report.json)含四次串口观测和三次操作。[主窗口录像](peripherals/run.mp4)长 21.7 秒，串口另存原图。 |

## 输入、回中和恢复

| 采样起点（仿真秒） | 动作后状态 | ADC | KEY | 目标脉宽（µs） | OLED |
| --- | --- | ---: | ---: | ---: | --- |
| 1.305398 | [RV1 50%](peripherals/uart-00.png) | 2047 | 0 | 1500 | ADDR_NACK |
| 2.838380 | [RV1 51%](peripherals/uart-02.png) | 2088 | 0 | 1510 | ADDR_NACK |
| 4.317130 | [按住 K1](peripherals/uart-04.png) | 2088 | 1 | 1500 | ADDR_NACK |
| 5.849201 | [松开 K1](peripherals/uart-06.png) | 2088 | 0 | 1510 | ADDR_NACK |

固定 RV1 后，按键触发回中，释放后恢复原目标值。OLED 初始化在地址阶段失败，四行报告同一次初始化的结果。[画面](peripherals/frame-06.png)未见棋盘格。

## PA6 示波器估读

独立运行示波器工程，按[时基校验和复判命令](../../references/instruments.md#scope)从截图量取周期与高电平宽度。两组各含 4 个周期。下表第二组在 [RV1 60%](scope/adjusted.png) 采集，与串口场景的 51% 分开记录。

| RV1 | 5 ms/格 | 1 ms/格 | 周期 | 脉宽 | 占空比 |
| --- | --- | --- | ---: | ---: | ---: |
| 50% | [宽图](scope/scopeWide.png) | [细图](scope/scopeCenter.png) | 20 ms | 1.50 ms | 7.5% |
| 60% | [宽图](scope/scopeHigh.png) | [细图](scope/scopeZoom.png) | 20 ms | 1.60 ms | 8.0% |

`python -m unittest discover -s tests -p test_native.py` 重算生成文件、仪表清单、网表、场景及截图的摘要，复判两组运行记录和示波器图。反例覆盖时钟缺失、串口文本被改、OLED ACK 不符、输入变化缺失及错用时基。

## 构建与回归记录

[工具链报告](toolchain/)共七份，含六份成功记录和一份预期的 HEX 错配失败。复现命令和目标标记见[构建样例](../../examples/toolchain/README.md)。

Mac 运行 `python3 -m unittest discover -s tests`，[主回归](regression.log)记录 435 项，跳过 9 项。跳过范围包含三个依赖 Unicorn 的测试类和六个依赖真库的用例。安装 Unicorn 2.1.4 后[三个类的 12 项测试](arm-supplement.log)全部通过，Windows 上[六项真库补测](windows-supplement.log)全部通过。
