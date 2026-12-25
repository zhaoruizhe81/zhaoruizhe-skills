# STM32F103 离线执行与复判

STM32F401 使用独立的 Cortex-M4 时钟和 GPIO 寄存器模型，参阅 [F401 使用说明](../examples/stm32f401/README.md)。本页的 8 MHz 时钟和存储容量适用于 F103C8。

`prq.py simulate` 根据工程清单选择架构。STM32F103C8T6 和 Blue Pill 走 [Cortex-M3 执行器](../proteus_compose/arm_backend.py)。Unicorn 2.1.4 执行实际的 Thumb 指令，仓库内的 F103 模型提供寄存器、时钟、中断和外部输入。复判只读留存记录，使用 Python 3.10+ 标准库即可。

## 从一个可核对的结果开始

在项目根目录执行，`-o` 每次指向新目录。以下命令复判 Windows 上真实执行过的 Keil 固件，包含串口、软件 I²C、软件 SPI 和三个固件 RAM 读数。

```sh
python -S prq.py simulate examples/stm32/lab/bus.manifest.json --scenario examples/stm32/lab/bus.json --replay build/stm32-offline/windows/1/bus -o out/review-bus
```

打开 `out/review-bus/simulate.report.json`。预期 `offlineExecution`、`offlineInput`、`offlineFunction` 都为 `pass`，六项断言全部通过。USART1 接收 `A5` 后，固件发回 `5A`。I²C 和 SPI 分别回读 `BE EF` 与 `36 C3`，在 RAM 中应看到 `0xA5`、`0xBEEF`、`0x36C3`。

## 运行自己的固件

在当前 Python 环境安装依赖。执行时不要加 `-S`，以便 Python 加载已安装的包。没有 Windows、Keil 或 Proteus 也可运行已编译固件。

```sh
python -m pip install unicorn==2.1.4
python prq.py simulate examples/stm32/lab/bus.manifest.json --scenario examples/stm32/lab/bus.json -o out/bus
python prq.py simulate examples/stm32/pll.manifest.json --scenario examples/stm32/scenarios/pll.json -o out/pll
python prq.py simulate examples/stm32/bare.json --scenario examples/stm32/scenarios/button.json --electrical build/stm32/out/bare/bare.electrical.json -o out/key
```

- `mcu.firmware` 相对清单目录。临时换程序用 `--firmware path/to/app.elf`，兼容 `--hex`。支持 ARM Intel HEX、ELF 和 AXF。`--sim` 只为 8051 指定外部程序。
- 使用 `--electrical` 时，核对同版快照的清单、引脚与网络。虚拟器件不会写入 `.pdsprj`。要实际生成器件和连线，仍需在[清单](manifest-v2.md)中写 `components`、`nets` 等。
- 运行记录包含 `manifest.json`、`scenario.json`、固件副本、`trace.jsonl` 和 `simulate.report.json`。重新判读使用原命令，加 `--replay` 指向采集目录，另选 `-o`。如原采集带快照或固件覆盖，复判需提供相同内容。修改输入后应重新采集。

## 怎样写场景

根据需要复制下表的一组文件。STM32 的虚拟器件定义放在场景中，工程版号仍用 v2。用[场景编译器](../proteus_compose/arm_scenario.py)检查引脚占用与输入规则。8051 场景的 JSON Schema 不覆盖 ARM 专用字段。

| 目标 | 工程清单 | 场景与检查点 |
| --- | --- | --- |
| 实际工程的按键与灯 | [裸片](../examples/stm32/bare.json) 或 [开发板](../examples/stm32/board.json) | [按下与释放](../examples/stm32/scenarios/button.json)、[不按](../examples/stm32/scenarios/idle.json) |
| 同刻多脚与高位 | [裸片](../examples/stm32/bare.json) | [PA0、PA12、PB15 和 16 位掩码](../examples/stm32/scenarios/multiple.json) |
| 时钟、外部中断与 PWM | [HSI](../examples/stm32/hsi.manifest.json)、[PLL](../examples/stm32/pll.manifest.json) | [HSI 8 MHz](../examples/stm32/scenarios/hsi.json)、[HSE ×9](../examples/stm32/scenarios/pll.json)、[晶振减半](../build/stm32-offline/mac/scenarios/pll4.json) |
| 六类数字外设、通信、显示、传感器、电机 | [五组独立实验](../examples/stm32/lab/README.md) | 各目录下的 `*.manifest.json` 对应同名前缀的 `*.json` |

每个场景给出 `name`、`durationMs` 和非空的 `expect`。时长为 1–60000 毫秒的整数。只添加用得上的字段。

| 字段 | 用法 |
| --- | --- |
| `peripherals` | 沿用[六类数字外设](digital-peripherals.md)的极性、键位和段序。可以用工程端点 `U1.PA0` 或 `net:key`。蓝板和裸片均按各自实际引脚校验。 |
| `actions` | 按 `atMs` 非递减排列，在结束前施加。单脚用 `pin` 和 `low`、`high`、`released`。按键用 `peripheral` 与 `pressed`、`released`，矩阵另给 `key`。禁止同刻重复驱动同一脚。释放后由引脚模式或已识别的上拉决定电平。 |
| `hseHz` | HSE 电路或 Blue Pill 可用 `8000000`、`4000000`、`0`，零表示晶振缺失。仅改场景即可测试同一份程序的时钟假设。 |
| `bus`、`sensors` | 定义对端提供的字节、时刻、模拟量和故障。引脚使用 `PA1` 等物理 GPIO 名称，避开保留脚和重复分配。 |
| `expect` | 每项用 `peripheral` 或 `type`。时间窗左闭右开。`port` 指定 16 位 `mask`、`value`。`ram` 以十进制字节地址观察对齐的 32 位值，要求所有字节确实写入。其余类型见示例。 |

把**注入值**和**期望值**分开。只改期望字节，可测试判据是否报错。要测程序处理不同输入的能力，改 `bus` 或 `sensors`，同时按协议更新期望的输出、RAM 值和错误状态。例如[更换三路从机应答](../build/stm32-offline/mac/scenarios/reply.json)会让同一份程序收到 `12`、`12 34` 和 `AB CD`，串口回包末字节也应变为 `ED`。

## 怎样判断结论

`checks.offlineExecution` 核对启动、采集起止和完整性。`offlineInput` 检查外部动作是否生效，矩阵还要有扫描行被选中时的列读取。`offlineFunction` 汇总断言，首差在 `evaluation.firstDifference`，逐项实测值在 `evaluation.results`。原生 `execution`、`function` 在离线报告里保留 `untested`。`verify` 和桌面功能测试的证据单独保存。

| 退出码 | 含义和处理 |
| --- | --- |
| 0 | 断言通过。仍应检查本次使用的模型与观测范围。 |
| 1 | 输入错误或断言失败。先查 `stage`、`reason`，再查首差和原始事件。 |
| 2 | 运行环境或文件错误。检查当前 Python 的 Unicorn 版本与路径。 |
| 3 | 证据不足、超出支持范围、采集提前结束或复判绑定失效。检查缺失段，必要时重新采集。 |

复判核对清单、场景、固件、模型、可选快照和轨迹摘要，再由[判定逻辑](../proteus_compose/arm_review.py)重算。报告中的原结论不会代替轨迹。摘要用于发现误配和损坏，不提供来源认证。

## 模型范围

- 支持上述 F103C8 目标的 64 KiB Flash、20 KiB SRAM、Thumb 向量启动。指令按 1 个 HCLK 推进，`WFI` 可快进到下一事件。单次采集以 500 万条指令和 40 秒主机时间为保护上限。中断使用 MSP 串行处理。不能据此推算实物最坏响应时间、抢占开销或 RTOS 调度。
- 轨迹时间戳为整数微秒。`periodNs` 用于表达预期值和容差，精度受采样分辨率制约。同一微秒内的响应记为 0 µs。以 RCC、SysTick、EXTI0、向上计数的 TIM2_CH2 PWM1 为实测范围，详见[时钟对照](../build/stm32-offline/README.md)。
- 已验证 USART1 和软件 I²C、SPI。传感器与 ADC 为可重复的数字输入和理想量化。PWM、蜂鸣器、舵机与电机检查控制信号。模拟电路、电压容差、真实声音、力矩和负载不在这些模型的测量范围内。
- [Renode 对照](../build/stm32-offline/renode/README.md)记录两套平台的时钟差异。日常离线执行不依赖 Renode。使用其他 F1 芯片、寄存器、总线外设或引脚复用前，应单独核实模型支持范围。
