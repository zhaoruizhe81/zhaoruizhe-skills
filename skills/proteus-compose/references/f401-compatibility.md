# STM32F401 原生兼容性记录

[OLED 专项复测](../examples/stm32f401/oled/README.md)已通过。修正电源端子与绑定后，旧版固件显示棋盘格，新固件显示三行文字。下表保留旧版联调工程的实测结果。

[关节伺服对照](../build/joint/README.md)使用 HSI 16 MHz 和 ARMCC 5.05 O3。基线在 MSP 初始化后直接配置 USART2，并逐字节比较命令和缓存。单独切换 HAL 初始化后未见 TX 字节。只在命令路径使用 `strcmp` 时给定未从 −1000 切至 0，只在缓存路径使用时 OLED 只见初始化。结论限于这组构建和模型。基线有五帧动态首行与原生回调对照。

样例使用 STM32F401CCU6、HSI 16 MHz、ADC1、TIM3_CH1、USART2 TX 和 GPIO 开漏 I²C。数字外设结果按实际运行证据判定，原生动画、周期和串口分别保留观测。工具链和历史离线结果有独立记录。[样例与复验步骤](../examples/stm32f401/native/README.md)

## 编译器与运行时

| 配置 | 构建 | Proteus 8.17 运行证据 |
| --- | --- | --- |
| ARM Compiler 5.05 update 1（build 106），`-O2 --fpu=none`，裸机，轮询 TIM3，HSI 16 MHz | `pass`。Windows 上 `armcc`、`armlink`、`fromelf` 退出码均为 0。HEX SHA-256 为 `3bee15d19f587ef1670c1ae4f4b94f814d762df602d4e80233b92b01bef6b00b`。 [日志](../examples/stm32f401/native/build.txt) | 见下表。 |
| ARMCC5，关闭 FPU，使用 SysTick/EXTI，既有按键、闪灯和 PLL 固件 | 已有固件及构建日志。 [历史日志](../examples/stm32f401/firmware/build.txt) | 历史 CCU6 按键、释放和闪灯已采样。原生 SysTick 计数和精确周期未独立测量，离线 SysTick 与 PLL 有独立复判。 [历史验收](../build/stm32f401/README.md) |
| ARM Compiler 6 或 GCC，裸机 | `untested` | `untested` |
| ARMCC5，RVDS/ARM_CM4F，FPv4-SP | `pass` | 含提前启用 CPACR 的 4 组均未完成采集。浮点上下文 `untested`，见[启动日志](../build/rtos/fp/error.png)。 |
| FreeRTOS V11.1.0，ARMCC5，RVDS/ARM_CM3，SoftVFP | `pass` | [独立运行实验](../examples/stm32f401/rtos/README.md)测到 61 次节拍、6 次抢占与队列核对。原版未进 SVC，仿真副本在首次 SVC 前清 BASEPRI 后通过。28 字节覆盖写和窥读还需逐字节复制。 |

## 最小外设样例

| 项目 | 状态 | 判定依据 |
| --- | --- | --- |
| 清单与 ARM HEX | `pass` | `prq.py validate --syntax-only` 和 `python -B -m unittest discover -s tests -p test_f401_native_example.py` 均退出 0。测试复查供电、信号端点、Flash 和复位向量以及编译产物的摘要。 |
| 8.17 真库生成与严格回读 | `pass` | `prq.py compose --snapshots` 退出 0。基准工程预留 PA2，后续用独立仪表清单接入终端。[原始报告](../examples/stm32f401/native/evidence/compose.report.json) |
| 离线电气检查 | `untested` | `prq.py check` 退出 3。五项待判涉及 PA6/PB6 的输出模式、PB7 的开漏应答条件，以及 PB6/PB7 的 5 V 上拉。 [原始报告](../examples/stm32f401/native/evidence/offline.erc.json) |
| Proteus 原生 SDF、ERC | `pass` | 基准工程 [SDF 无差异](../build/native/base/verify.report.json)，[ERC 零错误](../build/native/base/erc.png)。两个仪表副本分别核对完整 SDF。 |
| ADC1 / RV1 | `pass` | 50% 和 51% 时的读数分别为 2047 和 2088。[串口原图](../build/native/peripherals/uart-02.png) |
| TIM3_CH1 / 舵机 | `pass` | [PA6 波形](../build/native/README.md#pa6-示波器估读)在 50% 和 60% 时均约 50 Hz，脉宽约 1.50 和 1.60 ms。串口场景模型读数从 0.00° 变到 +1.80°，M1 旋转了 180°，读数倒置。 |
| PB4 按键与保护目标 | `pass` | RV1 固定在 51%，按住、释放 K1 时 `KEY` 从 0 到 1 再到 0，目标脉宽为 1510、1500、1510 µs。[按住帧](../build/native/peripherals/frame-04.png)可见 D1 变化。PB0 电平和按住时 PA6 的精确脉宽尚未另测。 |
| USART2 TX | `pass` | [终端原图](../build/native/peripherals/uart-00.png)含 `F401 NATIVE HSI16` 及采样记录，配置为 9600 8N1。 |
| 旧版 OLED 地址应答 | `fail` | [被动调试器原图](../build/execution-tools/probe/instrument.png)与[逐位记录](../build/execution-tools/probe/probe.trace.json)显示首笔 `S 78 N P`。120212 µs 时第九拍 SDA 为高，与固件 `ADDR_NACK` 一致。该次初始化到此停止。 |
| OLED 像素 | `fail` | [运行画面](../build/native/peripherals/frame-06.png)未显示预期棋盘格。 |

## 复现时容易遇到的问题

原生运行时，接插件版报 `No model specified for J1`，PA2 带 100 kΩ 对地负载的测试版也未收到串口行。当前工程将 PA2 直接接到终端 RXD，移除了 J1 和测试电阻。该现象只记录本次 VSM 配置。

早期固件用 `(GPIOB(0x10) & BIT(4)) == 0u` 判断按键，ARMCC5 在该版本生成了 `SBFX` 和加一指令，桌面松开时仍报告 `KEY=1`。现将取反结果存入 `volatile unsigned` 后右移取位，同时保留 PB4 内外上拉。复测松开、按住、再松开均符合预期。其他编译器和目标指令仍需独立复现。

[CubeMX 与 Keil 工具链实验](../examples/toolchain/README.md)用两种标记校验固件交接。两份测试固件最终均停在自循环，不能据此判断 RTOS 调度、节拍或浮点上下文切换是否正常。
