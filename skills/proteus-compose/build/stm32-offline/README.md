# STM32 离线验收记录

Mac 和 Windows 各采集 **84 组轨迹**。17 个正例每端独立启动三轮，每轮 117 条断言通过。33 个反例每端各运行一次，目标断言均按预期失败并给出首差。每次采集后立即复判，另在 Mac 上用 Python 标准库复判 Windows 的 84 组记录。两端相应 `trace.jsonl` 文件逐字节一致。

[下载离线验证包](stm32-offline.zip) · [快速开始](QUICKSTART.md) · [Mac 结果](mac/results.json) · [Windows 结果](windows/results.json) · [场景及判据](../../scripts/accept_arm.py) · [使用说明与限制](../../references/stm32-offline.md)

验证包内含执行代码、Keil 固件、场景和完整 Windows 轨迹。解压后使用 Python 3.10+ 即可复判。重新执行固件时另装 `unicorn==2.1.4`。已在单独目录完成全部 84 组复判并重新运行 PLL 场景。

## 原工程、离线引擎和时钟

| 对照 | 实际结果 |
| --- | --- |
| [Proteus 104 帧](../stm32/README.md) | 裸片和板卡的 PA0、PC13 均为 `HHLLLHHHH`，无输入组一直为高。三份闪灯各覆盖至少五个周期。画面只支持约 500 ms 周期的判断。 |
| [裸片](mac/1/bare/simulate.report.json)与[板卡](mac/1/board/simulate.report.json) | 24 ms 按下，65 ms 释放。PC13 在 31–65 ms 低、71–100 ms 高。两组无输入对照均保持熄灯。GUI 和脚本的输入时刻不同，仅比较响应关系。 |
| [HSI 裸片](mac/1/bare_blink/simulate.report.json)、[板卡](mac/1/board_blink/simulate.report.json)、[HSE](mac/1/hse/simulate.report.json) | 3.1 秒内各记录 12 次翻转，完整周期 500 ms、占空比 50%。裸片 HSI 首次低电平出现在 250003 µs。另用[五份电气快照](electrical/)重跑，轨迹及判定与不带快照的对应样本一致。 |
| [Renode 平台对比](renode/README.md) | 两套平台的 HSI 例均约 27.78 ms 翻转，定时器未跟随分频。保留原始对照，不作为正式的时钟验收引擎。 |

正式采集使用 Unicorn 2.1.4 执行 Cortex-M3 固件，另由 F103 模型处理时钟和外设。时间戳分辨率为 1 µs。取指按每条指令 1 HCLK 推进，中断串行处理。以下为模型中的波形和寄存器结果，不代表实物测量精度。

| HAL 场景 | HCLK / PCLK1 / TIM2 | SysTick 周期 | PA1 实测 PWM | 占空比 |
| --- | --- | --- | ---: | ---: |
| [HSI](mac/1/hsi/simulate.report.json) | 8 / 4 / 8 MHz | 1 ms | 1000.00 Hz | 25.00% |
| [8 MHz ×9](mac/1/pll/simulate.report.json) | 72 / 36 / 72 MHz | 1 ms | 9000.58 Hz | 25.00% |
| [4 MHz ×9](mac/1/pll4/simulate.report.json) | 36 / 18 / 36 MHz | 2 ms | 4499.93 Hz | 25.00% |

三组 `PSC=7`、`ARR=999`、`CCR2=250`。APB1 二分频，TIM2 输入为 PCLK1 的两倍。PWM 预期频率为 `TIM2 / ((PSC+1) × (ARR+1))`，预期占空比为 `CCR2 / (ARR+1)`。两份 PLL 场景执行同一个 HEX，RAM 中的 HAL 自报值都为 72 MHz。[禁用 HSE](mac/1/no-hse/simulate.report.json)后启动阶段变为 `0x80000002`，错误码为 `3`，时钟断言失败，超时处理断言通过。正常时 PA0 在 4、9 ms 的下降沿各触发一次 EXTI0，PB0 变化在 0–2 µs 内。0 表示落在同一个采样刻度。

## 功能与故障定位

| 实验 | 正例和反例证据 |
| --- | --- |
| [数字外设](windows/1/digital/simulate.report.json) | 检查按键、LED、矩阵 `4`、七段显示 `12`、PWM 和蜂鸣器驱动。删除列读取记录时输入不得通过，见[回归测试](../../tests/test_arm_execution.py)。 |
| [串口与总线](windows/1/bus/simulate.report.json) | UART 发送 `55 01`，收到 `A5` 后回 `5A`。I²C 先写后读，SPI 双向传输。另有[更换对端响应](windows/1/reply/simulate.report.json)和三个 RAM 读数。[错误字节](windows/1/wrong-byte/simulate.report.json)定位到 7087 µs、第 3 个 TX 字节。 |
| [显示](windows/1/displays/simulate.report.json) | SSD1306 用 I²C 重建像素，LCD1602 从四位总线重建两行文本。覆盖错页、错列、错数据脚、错文字，另有[缺使能和半字节错序测试](../../tests/test_arm_display.py)。 |
| [传感器与 ADC](windows/1/sensors/simulate.report.json) | DS18B20 23.5 °C、DHT11 24 °C 和 61% RH，四次 ADC 结果为 0、2048、4094、1024。两个传感器各注入缺席、超时和坏校验，核对目标断言失败、其余读数及错误状态正确。[坏 CRC](windows/1/ds18b20-badChecksum/simulate.report.json)定位到 764042 µs。缺 ADC 采样另见[单测](../../tests/test_arm_sensors.py)。 |
| [电机](windows/1/motors/simulate.report.json) | 舵机脉宽 1504 µs，步进正反各 8 步，直流 PWM 约 990 Hz、25.24%。[少步反例](windows/1/short-step/simulate.report.json)期望 9 个脉冲，实测 8 个。未测实际转角、转速或驱动电流。 |

部分反例改变输入或设备响应，部分只改预期值以验证判据。逐组差异见 [Windows 场景](windows/scenarios/) 和 [Mac 场景](mac/scenarios/)。汇总中 `expectedFailure` 为从 0 开始的目标规则序号。目标断言失败且记录完整才算反例验收通过。

## 重跑

从项目根目录运行，输出目录须为新路径。第一条命令无需安装引擎。第二、三条安装依赖并从固件重新采集。`--rounds 1` 可做单轮冒烟测试。

```sh
python -S scripts/accept_arm.py --review build/stm32-offline/windows -o out/check-windows
python -m pip install unicorn==2.1.4
python scripts/accept_arm.py -o out/fresh-arm
```

每个采集目录下有程序、清单、场景、`trace.jsonl` 及 `simulate.report.json`。复判目录只留报告，复用采集目录中的原始输入。执行与复判均保留原生 `execution` 和 `function` 为 `untested`。

`python -B -m unittest discover -s tests -v` 回归共 352 项。[Windows](windows-tests.log) 全部通过，[Mac](mac-tests.log) 349 项通过，3 项依赖 Proteus 本地器件库而跳过。历史 8051 [v1 按键](replay-v1/simulate.report.json)、[v2 换脚](replay-v2/simulate.report.json)和[矩阵 16 键](replay-matrix/simulate.report.json)均可继续复判。
