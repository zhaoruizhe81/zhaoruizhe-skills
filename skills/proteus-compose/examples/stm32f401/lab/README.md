# STM32F401CCU6 外设实验

五份 HEX 均用 Windows Keil ARMCC5 实编。目标为 `stm32f401ccu6`，Cortex-M4，禁用浮点指令。上电保持 HSI 16 MHz，AHB、APB1 和 APB2 均不分频。每组独立启动，设备接线和输入写在同名场景中。工程清单只包含最小系统与固件。

| 实验 | 运行文件 | 离线实测 |
| --- | --- | --- |
| 通信 | [清单](bus.manifest.json) · [场景](bus.json) · [HEX](bus.hex) | USART1 发送 `55 01`，收到 `A5` 后回发 `5A`。软件 I²C 回读 `BE EF`，软件 SPI 回读 `36 C3`。 |
| 传感器 | [清单](sensors.manifest.json) · [场景](sensors.json) · [HEX](sensors.hex) | PA0 的 ADC1_IN0 读到 `0, 2048, 4094, 1024`。PA1 的 DS18B20 返回 23.5 °C，PA2 的 DHT11 返回 24 °C、61% RH。 |
| 显示 | [清单](displays.manifest.json) · [场景](displays.json) · [HEX](displays.hex) | PB6/PB7 驱动 SSD1306，在第 2 页、第 60 列起写 8 字节箭头。PA0–PA5 驱动 LCD1602，解码得到 `STM32F401` 和 `LCD 4-bit`。 |
| 数字输入输出 | [清单](digital.manifest.json) · [场景](digital.json) · [HEX](digital.hex) | PA0 按下时 PC13 拉低。矩阵锁存 `4`，PA1–PA9 扫描显示 `12`，刷新率约 516 Hz。PA10 输出约 1033 Hz、26% 占空比，PA11 控制蜂鸣器使能。 |
| 电机 | [清单](motors.manifest.json) · [场景](motors.json) · [HEX](motors.hex) | PA1 舵机脉宽 1501 µs。PA2/PA3 步进信号正反各 8 脉冲，PA4/PA5 直流电机控制信号约 995 Hz、25.1% 占空比。 |

## 运行与复判

在仓库根目录执行，每次采集和复判使用新输出目录。将 `bus` 换成 `sensors`、`displays`、`digital` 或 `motors` 可切换实验。

```sh
python -m pip install unicorn==2.1.4
python -B prq.py simulate examples/stm32f401/lab/bus.manifest.json --scenario examples/stm32f401/lab/bus.json -o out/f401-bus
python -B -S prq.py simulate examples/stm32f401/lab/bus.manifest.json --scenario examples/stm32f401/lab/bus.json --replay out/f401-bus -o out/review-f401-bus
```

在 macOS 上执行五份 HEX 并复判同一批轨迹，`simulate.report.json` 中的 `offlineExecution`、`offlineInput`、`offlineFunction` 全部通过。按表格顺序，断言数分别为 7、14、4、17、6，共 48 项。时间来自离线模型，采样分辨率为 1 µs。尚未测量实板或 Proteus 原生波形，电机只核对控制端。

## 在 `trace.jsonl` 中核对寄存器

- [启动代码](startup.c)使用 `0x20010000` 作为 64 KiB SRAM 的栈顶。复位和 SysTick 向量分别为 `0x08000073` 和 `0x08000041`。`RCC_AHB1ENR`（`0x40023830`）写入 `7`，开启 GPIOA/B/C。[GPIO 接口](lab.h)用 `BSRR` 修改 `ODR` 锁存位，从 `IDR` 采样。短延时读 DWT 周期计数，100 µs 起用 SysTick 中断唤醒 `WFI`。
- [总线固件](bus.c)将 `RCC_APB2ENR` 的位 4 置位。PA9、PA10 的 `MODER` 字段均为 `2`，`AFRH[11:4]` 为 `0x77`。`USART1_BRR`（`0x40011008`）写入 `1667`，对应 9598.08 Bd、8N1。接收帧在 6042 µs 结束，6046 µs 启动回发。PB6/PB7 为开漏 SCL/SDA，地址 `0x50`。PA4–PA7 依次为 CS、SCK、MISO、MOSI，模式 0，高位在前。检查 `0x20000100` 起的三个 32 位字，应为 `0xA5`、`0xBEEF`、`0x36C3`。
- [采样固件](sensors.c)将 `RCC_APB2ENR` 的位 8 置位，PA0 设为模拟输入。`ADC_CCR`（`0x40012304`）写入 `0x10000`，ADC 时钟为 4 MHz。`ADC1_SMPR2` 写入 `3`，`ADC1_CR2`（`0x40012008`）四次写入 `0x40000001`。每次触发后 14 µs 锁存输入，17 µs 转换完成。四次 `sampleUs` 为 22、1013、2004、2995。对应输入为 0、1650、3299、825 mV，参考电压 3300 mV。首四个 RAM 字保存读数，`0x20000124` 最终写入 `0xA55A`。
- 矩阵键盘的 PB6/PB7 扫行，PB8/PB9 内部上拉。按下和释放 `4` 后，PB7 选通时，固件分别在 8792 µs 和 18477 µs 读到 PB9 为低和高。`0x20000100` 保留最后键值 `4`。

用同一份 `bus.hex` 切换到[另一组应答](../../../build/stm32f401/windows/scenarios/reply.json)，串口末字节变为 `ED`，三个 RAM 字变为 `0x12`、`0x1234`、`0xABCD`。换用 `sensors.hex` 和[坏 CRC 场景](../../../build/stm32f401/windows/scenarios/ds18b20-badChecksum.json)时，预期退出码为 1，`0x20000110`、`0x20000114` 分别为无效标记 `32768` 和错误码 `3`。[错误参考电压](../../../build/stm32f401/windows/scenarios/wrong-vref.json)也会退出 1。[DHT11 超时](../../../build/stm32f401/windows/scenarios/dht11-timeout.json)用固件写入的状态码 `2` 核对超时处理。

## Windows 重编译

在仓库根目录用 PowerShell 7 运行。默认路径对应 Keil ARM Compiler 5.05 update 1（build 106）、STM32F4xx_DFP 2.16.0 和 ARM CMSIS 4.2.0。可分别用 `-Bin`、`-Dfp`、`-Core` 指定工具目录、设备包根目录和内核头文件目录。

```powershell
pwsh -NoProfile -File .\examples\stm32f401\lab\build.ps1
```

[构建脚本](build.ps1)用 `STM32F401xC`、`--cpu=Cortex-M4 --fpu=none`，复用 [board.h](../firmware/board.h) 和[链接布局](../firmware/stm32f401.sct)。芯片有 256 KiB Flash，共用布局只用前 128 KiB。脚本检查初始栈顶与两个 Thumb 入口，默认将 HEX、AXF、BIN、映射表和反汇编放入 `rebuild/`。两个独立构建目录生成的 HEX 逐字节一致，见[工具版本与 SHA-256](build.txt)。分发固件时保留 [CMSIS 声明](../firmware/NOTICE.txt)。

重编译需保留[共享应用目录](../../stm32/lab/)。脚本从 `bus.c` 的 `scl()`、`sensors.c` 的 `ow_reset()` 起提取共用协议和 `run()`，生成 `bus_common.inc` 和 `sensors_common.inc`。`digital.c`、`motors.c` 原样参与构建，`displays.c` 仅替换 LCD 第一行。所有生成和替换都在输出目录进行。
