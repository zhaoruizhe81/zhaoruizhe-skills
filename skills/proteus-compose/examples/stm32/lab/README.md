# 五组 STM32F103 外设实验

每组包含 Keil C 源码、实编 HEX、工程清单和虚拟外设场景。五组均以 HSI 8 MHz 启动。清单选择最小系统和固件，场景描述额外的信号、设备应答与期望。各组引脚互相独立。把清单拿去 `compose` 时，只有清单中声明的电路会进入图纸。

| 实验 | 文件 | 实测信号 |
| --- | --- | --- |
| 按键与显示 | [清单](digital.manifest.json) · [场景](digital.json) · [源码](digital.c) · [HEX](digital.hex) | PA0 低有效输入、PC13 指示灯。PB6/PB7 扫行，PB8/PB9 读列，按下 `4`。PA1–PA7 送段码，PA8/PA9 选位显示 `12`。PA10 同时观察 PWM 与无源蜂鸣器驱动，PA11 观察有源使能。 |
| 三条总线 | [清单](bus.manifest.json) · [场景](bus.json) · [源码](bus.c) · [HEX](bus.hex) | USART1 PA9/PA10，9600 8N1。I²C PB6/PB7，7 位地址 `0x50`。SPI PA4–PA7 依次为 CS、SCK、MISO、MOSI，模式 0、高位在前。 |
| 两块显示器 | [清单](displays.manifest.json) · [场景](displays.json) · [源码](displays.c) · [HEX](displays.hex) | SSD1306 用 PB6/PB7、地址 `0x3C`，从第 2 页、第 60 列写 8×8 图案。LCD1602 用 PA0、PA1 接 RS、E，PA2–PA5 接 D4–D7，显示 `STM32F103` 和 `LCD 4-bit`。 |
| 传感器和 ADC | [清单](sensors.manifest.json) · [场景](sensors.json) · [源码](sensors.c) · [HEX](sensors.hex) | PA0 为 ADC 通道 0，参考电压 3300 mV。PA1 接 DS18B20，PA2 接 DHT11。核对转换、脉冲、CRC 或校验和及固件写入的读数。 |
| 电机控制 | [清单](motors.manifest.json) · [场景](motors.json) · [源码](motors.c) · [HEX](motors.hex) | PA1 舵机控制，PA2/PA3 步进 STEP/DIR，PA4/PA5 直流 PWM/DIR。正反向各 8 个步进脉冲。只核对控制端信号。 |

## 运行与复判

在仓库根目录执行。先复判原始轨迹，或安装依赖后自行采集。将下方 `sensors` 替换成 `digital`、`bus`、`displays` 或 `motors` 即可切换实验。输出目录必须是新路径。

```sh
python -S prq.py simulate examples/stm32/lab/sensors.manifest.json --scenario examples/stm32/lab/sensors.json --replay build/stm32-offline/windows/1/sensors -o out/review-sensors
python -m pip install unicorn==2.1.4
python prq.py simulate examples/stm32/lab/sensors.manifest.json --scenario examples/stm32/lab/sensors.json -o out/run-sensors
```

正常时 DS18B20 返回 23.5 °C，固件保存十六分之一度单位的 `376`。DHT11 返回 24 °C、61% RH。ADC 输入依次为 0、1650、3299、825 mV，数字量为 `0`、`2048`、`4094`、`1024`。采样窗口允许 1 个量化单位的误差。

检查异常处理可复判[坏 CRC 场景](../../../build/stm32-offline/windows/scenarios/ds18b20-badChecksum.json)。下列命令**预期退出码为 1**。协议断言报告 CRC 错误，固件仍应在 RAM 中写入读数无效标记 `32768` 和错误码 `3`。另可设置 `fault` 为 `absent` 或 `timeout`，对应错误码 `1` 或 `2`。

```sh
python -S prq.py simulate examples/stm32/lab/sensors.manifest.json --scenario build/stm32-offline/windows/scenarios/ds18b20-badChecksum.json --replay build/stm32-offline/windows/1/ds18b20-badChecksum -o out/check-crc
```

## 重新编译

在 Windows 的仓库根目录使用 PowerShell 和 Keil ARMCC5。`-Bin` 指向包含 `armcc.exe`、`armlink.exe` 和 `fromelf.exe` 的目录。

```powershell
pwsh -NoProfile -File .\examples\stm32\lab\build.ps1 -Bin 'E:\Tools\Keil_v5\ARM\ARMCC\bin'
```

[构建脚本](build.ps1)把产物放在 `rebuild/`。可用 `--firmware examples/stm32/lab/rebuild/bus.hex` 试跑新固件。共用[启动代码](startup.c)、[寄存器定义](lab.h)和[链接布局](../firmware/stm32f103c8.sct)。更多说明见[离线模型与边界](../../../references/stm32-offline.md)和[验收证据](../../../build/stm32-offline/README.md)。
