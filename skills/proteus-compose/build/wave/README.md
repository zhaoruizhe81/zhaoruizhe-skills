# 指定网络接仪表与连续数字波形验收

在 Proteus 8.17.02 的 Windows 交互桌面运行原生测试，在 Mac 用 Python 标准库重算。发布报告将采集机的绝对路径换成了技能目录下的相对路径。离线复判按本目录的相对结构查找证据。所有命令从技能根目录执行，输出使用新路径。适用范围和参数见[执行工具](../../references/execution-tools.md)。

## 仪表接线

[批量审计](injection-audit.json)以[工程清单](../execution-tools/inspection-audit.json)为基准，使用四通道示波器分批接入。对每个副本重新解析 DSN、CDB，逐网核对原有端点与新增引脚，检查原件摘要。29 份原件另有配套的原生 SDF，均匹配。批量测试中的新增仪表走离线回读，Windows 重开样本另列如下。

| 统计口径 | 工程 | 网络 | 接入并严格回读 | 其中仅隐藏供电 | 未引出并拦截 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 文件路径 | 72 | 4661 | 3399 | 27 | 1262 |
| 按原件 SHA-256 去重 | 41 | 2889 | 2048 | 14 | 841 |

去重后实际生成 524 个副本，无失败或重试。72 份原件摘要均未变化。用 `python -S scripts/audit_injection.py -o out/injection-audit.json` 复查。报告的 `unique` 和 `totals` 给出两种口径，`projects` 记录分组、目标网和副本摘要。

| Windows `instrument inject --verify` | 新增接线 | 重开后器件 / 网络 | 证据 |
| --- | --- | ---: | --- |
| [计数器](../general/out/counter/counter.pdsprj) | [示波器](../../examples/wave/counter.inject.json)接网号、Q0、多单元器件和复位 | 5 / 10 | [网表](counter-injection/counter.SDF) · [报告](counter-injection/instrument.report.json) |
| [8051](../220/e1_key.pdsprj) | [示波器和终端](../../examples/wave/e1_key.inject.json)，隐藏 VCC/VDD 新增电源端子 | 30 / 50 | [网表](e1_key-injection/e1_key.SDF) · [报告](e1_key-injection/instrument.report.json) |
| [已有双仪表的 F401](../execution-tools/combined/f401-native.pdsprj) | [新增示波器](../../examples/wave/combined.inject.json)，一路接已有终端 RXD | 24 / 94 | [网表](combined-injection/f401-native.SDF) · [报告](combined-injection/instrument.report.json) |
| [F401 基础工程](../native/base/f401-native.pdsprj) | [虚拟终端与被动 I²C 调试器](../../examples/stm32f401/native/i2c.json) | 23 / 94 | [网表](i2c-injection/f401-native.SDF) · [报告](i2c-injection/instrument.report.json) |

上述四份副本的 `checks.readback`、`sdfComparison` 和 `nativeSdf` 均通过。`--sdf` 可在其他平台比对留存网表，复核结果独立于本次 Windows 重开。

## 连续数字波形

四次 `wave` 实采均独立添加[输入记录器](../../scripts/vsm/README.md)、重开比对完整网表、运行到仿真终点。共 20 路、6 组，所有组均含启动帧和 `endPs + 1` 的结束标记。保留原始帧、波形、报告、工程副本、网表及相关固件。模型 DLL 在 `scripts/vsm` 仅存一份。

| 工程与清单 | 仿真窗口 | 原始记录（回调帧） | 独立复核 | 输出 |
| --- | --- | --- | --- | --- |
| [计数器 5 路](../../examples/wave/counter.json) | 0–3.6 s | [27](counter/group-00.raw) + [5](counter/group-01.raw) | 时钟 2 Hz、50%，首个 Q0 上升沿晚 13 ns，复位低脉冲 29 ns | [VCD](counter/wave.vcd) · [报告](counter/wave.report.json) |
| [8051 八灯](../../examples/wave/e1_key.json) | 0–2.25 s | [10](e1_key/group-00.raw) + [10](e1_key/group-01.raw) | 8 路按顺序各出现一次高、低、高变化 | [VCD](e1_key/wave.vcd) · [报告](e1_key/wave.report.json) |
| [F103 Blue Pill 3 路](../../examples/wave/board_blink.json) | 100–1600 ms | [8](board_blink/group-00.raw) | PC13 周期 500 ms，隐藏地和供电端子全程分别为 0、1 | [VCD](board_blink/wave.vcd) · [报告](board_blink/wave.report.json) |
| [F401 4 路](../../examples/wave/f401.json) | 0–320 ms | [183](f401/group-00.raw) | PA6 有 16 个完整周期，周期 19.999 ms，高电平 1.5 ms，占空比约 7.5004% | [VCD](f401/wave.vcd) · [报告](f401/wave.report.json) |

[独立测试](../../tests/test_wave.py)用 PA2 的 121 个边沿按 9600、8N1 解出 `F401 NATIVE HSI16\r\n`，与[固件](../../examples/stm32f401/native/native.c)一致。在 PB6 的前九个上升沿读取 PB7 得 `011110001`，即 `0x78` 后第九拍为高。该拍时间 120211888210 ps，按微秒取整与[被动调试器记录](../execution-tools/probe/probe.trace.json)的 120212 µs 一致。确认地址未获应答，OLED 显示仍未通过。串口解码和 I²C 判读是该样例的独立断言，通用 `wave` 只报告数字波形与时序统计。

## 复现与反例

```sh
python -S prq.py wave build/general/out/counter/counter.pdsprj --plan examples/wave/counter.json --replay build/wave/counter -o out/wave-counter
python -S prq.py wave build/220/e1_key.pdsprj --plan examples/wave/e1_key.json --replay build/wave/e1_key -o out/wave-key
python -S prq.py wave build/stm32/out/board_blink/board_blink.pdsprj --plan examples/wave/board_blink.json --replay build/wave/board_blink -o out/wave-board
python -S prq.py wave build/native/base/f401-native.pdsprj --plan examples/wave/f401.json --replay build/wave/f401 -o out/wave-f401
python -BS -m unittest discover -s tests -p 'test_wave.py'
```

四份 VCD 均能从原始回调逐字节重建。重新采集时在 Windows 配置 `PROTEUS_HOME`，使用原工程和同一清单，去掉 `-S`、`--replay` 及其目录，换新输出目录。每组缺帧、溢出、倒序或非法状态见[原始帧测试](../../tests/test_wave_raw.py)。缺结束标记即使更新摘要仍判证据不足。固件、接线、模型、组数、VCD 或统计错配均会中止复判。

双端执行 `python -B -m unittest discover -s tests -v`，Windows 583 项全部通过，Mac 577 项通过、6 项因缺少本机 Proteus 器件库跳过。真库测试已在 Windows 覆盖。两端均使用 Unicorn 2.1.4 和 JSON Schema 校验库。
