# STM32F401 工程与固件

第一次使用可直接解压[工程包](../../build/stm32f401/stm32f401-projects.zip)，在 Proteus 8.17 中打开 `out/button/button.pdsprj`，让 `button.hex` 留在同一目录。开始仿真后按住 K1，D1 应点亮，松开后熄灭。固件每 10 ms 读取一次 PA0。[原生记录](../../build/stm32f401/README.md)可用来对照引脚电平。

## 选择示例

[关节伺服](joint/README.md)提供带串口终端的 CCU6 工程、固件和重建清单。按 K1 回零，再给定正负角度。可在[实测档案](../../build/joint/README.md)中核对 L293D 供电、正交反馈、双槽恢复和 OLED 长行变短。

运行 FreeRTOS 可从[整数端口的双任务与队列](rtos/README.md)开始。按 PB0…PB7 波形检查调度和传值，保留原版启动、宽队列和延时换算反例。

| 目标与固件 | 清单 | 离线测试和观察点 |
| --- | --- | --- |
| STM32F401CCU6，HSI 16 MHz，HEX | [button](button.json) | [按下与释放](scenarios/button.json)，PA0 和 PC13 低有效 |
| STM32F401CCU6，HSI 16 MHz，ELF | [blink](blink.json) | [闪灯](scenarios/blink.json)，PC13 每 250 ms 翻转 |
| STM32F401RET6，HSE 8 MHz，AXF | [pll](pll.json) | [PLL、EXTI0 和 TIM2](scenarios/pll.json)，PA0 下降沿翻转 PB0，PA1 输出 PWM |
| STM32F401VET6，HSE 25 MHz，HEX | [pll25](pll25.json) | 使用同一份 [PLL 场景](scenarios/pll.json)，检查更换外部晶振后的分频与时序 |

两份 PLL 固件的 `PLLM` 分别为 8 和 25，`PLLN=336`、`PLLP=4`、`PLLQ=7`。HCLK 为 84 MHz，APB1 为 42 MHz，TIM2 输入为 84 MHz。`PSC=83`、`ARR=999`、`CCR2=250` 对应 PA1 的 1 kHz、25% 占空比。PC13 此时每 10 ms 翻转一次，观察频率请用数字波形。

另有 [5 组外设实验](lab/README.md)，包含 USART1、软件 I²C 与 SPI、温湿度、ADC、OLED、LCD、矩阵键盘、数码管和电机控制。外设接线和输入在离线场景里声明。这些实验的工程清单只含最小系统，生成工程不会自动放置虚拟台架上的传感器和显示器。

## 选择封装与容量

`mcu.device` 填 Proteus 的库型号，`mcu.profile` 填包含封装后缀的小写型号。两者须与[配置表](../../profiles/stm32f401.json)匹配。以 `STM32F401CC` 配 `stm32f401ccu6` 为例，换成 `STM32F401RE` 时同时改为 `stm32f401ret6`。

| 封装 | B / C / D / E 对应的完整料号后缀 | PA0 / PA1 / PC13 | PH0 / PH1 | 稳压电容 |
| --- | --- | --- | --- | --- |
| UFQFPN48 | CBU6、CCU6、CDU6、CEU6 | 10 / 11 / 2 | 5 / 6 | VCAP_1 接 4.7 µF |
| LQFP64 | RBT6、RCT6、RDT6、RET6 | 14 / 15 / 2 | 5 / 6 | VCAP_1 接 4.7 µF |
| LQFP100 | VBT6、VCT6、VDT6、VET6 | 23 / 24 / 7 | 12 / 13 | VCAP_1 和 VCAP_2 各接 2.2 µF |

容量代码 B、C、D、E 依次对应 128、256、384、512 KiB Flash，SRAM 分别为 64、64、96、96 KiB。生成和离线执行都按目标容量核对镜像、初始栈顶和 Thumb 入口。示例共用 128 KiB 链接布局和 `0x20010000` 初始栈顶，重编译和扩大布局见[固件说明](firmware/README.md)。

- `clockHz` 填输入源的频率。HSI 固定 `16000000`。HSE 可声明 4–26 MHz 的整数 Hz 值，占用 PH0、PH1。PLL 由固件配置，清单里的 `clockHz` 不填 84000000。外部晶振两侧默认各接 18 pF，实板应按晶振和杂散电容选值。
- `minimalSystem: true` 自动接入 3.3 V、VBAT、模拟供电、去耦、BOOT0、PB2、NRST 与稳压电容。PA13、PA14 留给 SWD。C、R 封装共享 VDDA 与 VREF+，V 封装分别连接。三种封装均未引出 PB11。
- UFQFPN48 的第 49 位是裸露焊盘，Proteus 库将它列为无信号槽。PCB 设计需按 ST 封装说明处理接地。此处支持裸片，未内置 Black Pill 开发板上的 LED、按键、USB 或其他板载接线。

## 生成与验收

在包含 `prq.py` 的根目录使用 Python 3.10+，每次写入新目录。完整构建使用 `CM4_STM32.LIB`、模板与 Pillow。原生验证还需交互桌面、pywin32、OCR 及对应的 Proteus 模型。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py compose examples/stm32f401/button.json --snapshots -o out/button/button.pdsprj
python prq.py verify out/button/button.pdsprj --manifest examples/stm32f401/button.json --out out/native
python scripts/accept_f401.py --build -o out/packages
```

最后一条会把按键例按 12 个目标分别生成，严格回读每份工程并检查电气快照、导出 SVG。`verify` 在原件的副本中导出原生 SDF 并核对 ERC。仿真功能需要单独验证。

## 执行与复判

只读已有记录可用 Python 标准库。复判需传入采集时的清单、场景、固件与同版快照。

```sh
python -S prq.py simulate examples/stm32f401/pll25.json --scenario examples/stm32f401/scenarios/pll.json --electrical build/stm32f401/out/pll25/pll25.electrical.json --replay build/stm32f401/windows/1/pll25 -o out/review-pll25
python -S scripts/accept_f401.py --review build/stm32f401/windows -o out/review-all
```

重新执行固件时安装 Unicorn，单例可通过 `--firmware` 替换 ARM HEX、ELF 或 AXF。使用 `--electrical` 可同时核对快照中的实际连接。

```sh
python -m pip install unicorn==2.1.4
python prq.py simulate examples/stm32f401/pll.json --scenario examples/stm32f401/scenarios/pll.json --electrical build/stm32f401/out/pll/pll.electrical.json -o out/pll-run
python prq.py simulate examples/stm32f401/pll.json --scenario examples/stm32f401/scenarios/no-hse.json -o out/pll-missing
python scripts/accept_f401.py -o out/f401-suite
```

第二条仿真命令将 HSE 设为缺失，通过条件是固件停留在 HSI，并在 RAM 写入 `stage=0x80000002`、`error=3`。正常工作与故障处理分别验收。批量执行默认绑定 `build/stm32f401/out` 里的四份快照，可用 `--projects` 选取同目录结构的新快照。

离线引擎执行 Cortex-M4 Thumb 指令，虚拟时间以 1 µs 记录，每条指令按一个 HCLK 推进，使用 MSP 串行处理中断。当前验证范围包括 F401 RCC、GPIO、EXTI、SysTick、TIM2_CH2 向上计数 PWM1、USART1 和 ADC1 单次采样。未覆盖所有定时器、浮点上下文、DMA、USB、完整 HAL、RTOS 调度或实物电气行为。未建模寄存器或缺失证据应按报告的 `untested` 处理。
