# 通用执行工具验收记录

使用 Windows 上的 Proteus 8.17.02 和 Mac 上的 Python 交叉核验。[操作指南](../../references/execution-tools.md)包含完整命令、依赖与结果协议。以下数字按文件计数，包含同一设计的不同副本。

## 器件库与已有工程

- 真实库检索 `STM32F401` 命中 12 项。[第一页](catalog/search_STM32F401_--limit_5_--offset_0.json)和[第二页](catalog/search_STM32F401_--limit_5_--offset_5.json)各五项，未重复。[CC 的封装信息](catalog/device_STM32F401CC_--package_QFN50P700X700X60-49.json)区分通用符号的 92 个槽位与指定封装的物理焊盘。[OLED 模型](catalog/device_OLED12864I2C.json)可追溯到 DISPLAY.LIB 和 LCDPIXEL.DLL。
- [查询 RES](catalog/device_RES.json)在两个库中命中，返回 `DEVICE.AMBIGUOUS`。[指定 DEVICE.LIB](catalog/device_RES_DEVICE.json)后解析出两脚电阻。[不存在的型号](catalog/device_NO_SUCH_PART_PRQ.json)返回 `DEVICE.NOT_FOUND`。缺库与零结果由[诊断测试](../../tests/test_diagnostics.py)分开覆盖。
- [工程审计表](inspection-audit.json)记录 `build/` 下 72 份已有工程的输入摘要和覆盖范围。导出前后工程摘要相同，每条导线的 DSN 偏移均可在网络中核对。29 份有同名原生 SDF 的工程逐一比对设计名、位号、器件型号、引脚集合、单脚网和电源标志，合计 566 个器件、1858 个网络，全部一致。其余 43 份仅做结构回读。

读取范围为 `RELEASE=817`、`FILEVER=847` 的单张根图，未验证多图、PCB 和无损重建。[基础图](reports/base.inspect.json)与[双仪表工程](reports/combined.extract.json)展示了摘要和完整导出的差异。损坏容器、未知图元、错误网络指针与错误的 CDB 引脚表见[回读测试](../../tests/test_inspection.py)。

## 三种原生仪表及组合验证

从[同一基准](../native/base/f401-native.pdsprj)在 Mac 和 Windows 分别直接生成三个工程，每对工程逐字节相同。用 Windows 独立重开各副本，导出逻辑 SDF，实测结果如下。器件数包含仪表。

| 路径 | 接线 | 器件 / 网络 | 原生核验 |
| --- | --- | ---: | --- |
| [虚拟终端](direct/terminal/f401-native.pdsprj) | PA2 → RXD，RTS 与 CTS 相连 | 22 / 93 | [结构比较](reports/terminal.study.json) · [重开回执](native/terminal/instrument.report.json) |
| [示波器](direct/scope/f401-native.pdsprj) | A 接 PA6 与 M1.CTRL | 22 / 94 | [结构比较](reports/scope.study.json) · [重开回执](native/scope/instrument.report.json) |
| [被动 I²C](direct/i2c-only/f401-native.pdsprj) | PB6 为 SCL，PB7 为 SDA，TRIG 悬空 | 22 / 92 | [结构比较](reports/i2c-only.study.json) · [重开回执](native/i2c-only/instrument.report.json) |
| [终端与 I²C](combined/f401-native.pdsprj) | 从已有终端图通过桌面添加 I²C | 23 / 94 | [逻辑网表](combined/f401-native.SDF) · [保存重开回执](combined/instrument.report.json) |

三个单仪表报告的 `sdfSource` 均为 `reopen`，`sdfBound` 均为 `true`。基准 DSN 内嵌 13 个仪表定义，实例写入涉及 DSN 属性、位置、接线指针与 CDB 匿名行。新仪表实例的 UID 为 22。Proteus 另存双仪表工程时会为已有终端补齐引脚表，新增调试器仍为空表。非空表的脚名、顺序和编号均须与 DSN 相符。

**适用范围**　直接写入只覆盖本基准的三种单仪表布局。另测了已有终端与示波器模板复制，文件与原模板一致。双仪表案例依赖[已校准的桌面配置](../../examples/stm32f401/native/i2c.desktop.json)。装载工程时保留同目录 `native.hex`。

## 信号与诊断

`trace` 从既有记录重读了 21 个离散事件。[按键](traces/button.json)含 10 个 GPIO 观测和 2 次操作，[外设](traces/peripherals.json)含 4 个串口观测和 3 次操作，[示波器](traces/scope.json)含 2 个 PWM 测量。PA6 周期约 20 ms，两次高电平宽度约 1500 和 1600 µs。示波器只有相对时基，未补绝对时间。

`probe` 在 F401 工程中读取被动调试器的 [15 行树记录](probe/probe.trace.json)，逐位还原 `S 78 N P`。120034 µs 出现 START，120054 µs 开始地址字节 `0x78`，120212 µs 第九拍 SDA 为 1，120242 µs 出现 STOP。该笔传输没有进入命令或数据阶段。原图与报告分别保存，便于核对。

| 判据 | 结果 | 证据 |
| --- | --- | --- |
| 实采并校验网表与整笔事务 | `pass`，退出 0 | [Windows 原图](probe/instrument.png) · [报告](probe/probe.report.json) |
| 在 Mac 重读同一笔事务 | `pass`，退出 0 | [取证复判](replay/capture/probe.report.json) |
| 要求每个写字节都有应答 | `fail`，退出 1，首差 `SDA`、`byteIndex=0` | [应答断言](replay/assert/probe.report.json) |
| 独立 ACK 对照 | 6 字节、54 个采样点，第九拍均为 0 | [对照原图](ack/instrument.png) · [65 行仪表读数](ack/measured.json) |

ACK 对照来自 Proteus 自带 Arduino OLED 示例，只保留观测供解码测试。它验证了采集工具能区分应答与未应答，F401 的显示功能仍未通过。当前一次解码一笔事务，无法据此恢复任意引脚的连续波形。

```sh
python -S prq.py probe build/execution-tools/probe/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --replay build/execution-tools/probe -o out/observe
python -S prq.py probe build/execution-tools/probe/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --replay build/execution-tools/probe --expect-ack -o out/assert
```

## 回归

在仓库根目录执行 `python -B -m unittest discover -s tests`。[Windows](windows-tests.log) 519 项全部通过。[Mac](mac-tests.log) 513 项通过，6 项因缺少本机 Proteus 器件库跳过，Windows 已执行对应测试。Windows 的 40 张历史时钟截图与 Mac 按文件摘要核对一致。测试覆盖首差诊断、重复输出保护、删拍、时序异常、摘要错配、错误接线和旧版报告复判。
