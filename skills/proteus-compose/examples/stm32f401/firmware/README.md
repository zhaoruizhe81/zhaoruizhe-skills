# STM32F401 共用演示固件

从 `0x08000000` 冷启动，BOOT0 接低，电源为 3.3 V。PC13 接 LED 阴极，阳极通过 1 kΩ 电阻接 3.3 V。复位后先把 PC13 锁存为高再开启推挽输出，灯初始熄灭。主循环执行 `WFI`。

| 源码 | 同源镜像 | 时钟与观察点 |
| --- | --- | --- |
| [button.c](button.c) | [HEX](button.hex) · [ELF](button.elf) · [AXF](button.axf) | HSI 16 MHz。PA0 浮空输入，外接 `PULLUP` 上拉和接地按键。每 10 ms 采样，按下 PC13 低，松开高。 |
| [blink.c](blink.c) | [HEX](blink.hex) · [ELF](blink.elf) · [AXF](blink.axf) | HSI 16 MHz。每 250 ms 翻转 PC13，完整周期 500 ms。 |
| [pll.c](pll.c) | [HEX](pll.hex) · [ELF](pll.elf) · [AXF](pll.axf) | PH0/PH1 接 8 MHz 晶振，PLL 84 MHz。PA1 输出 PWM，PA0 下降沿翻转 PB0，PC13 每 10 ms 翻转。 |
| [pll.c](pll.c) | [HEX](pll25.hex) · [ELF](pll25.elf) · [AXF](pll25.axf) | `pll25` 对应 25 MHz 晶振，输出行为同上。构建时仅将 `HSE_MHZ` 从 8 换为 25。 |

`button` 和 `blink` 的 SysTick 使用 HCLK，`LOAD` 分别为 159999、3999999。按键例没有消抖，短于采样间隔的脉冲可能漏采。两个 PLL 例启用 PA0 内部上拉，PB0 初始低。每次 EXTI0 下降沿翻转 PB0 并累加 `edges`，保持和释放不触发。机械按键抖动可能触发多次。

## PLL 与启动故障定位

上电使用 HSI。外部晶振就绪后配置稳压器 Scale 2，`M` 为 8 或 25，`N=336`、`P=4`、`Q=7`。PLL 输入 1 MHz，VCO 336 MHz，PLL48CLK 48 MHz。切换前配置 Flash 两个等待周期，APB1 二分频，APB2 和 AHB 不分频。确认 `SWS=2` 后，HCLK、PCLK1、PCLK2、TIM2CLK 分别为 84、42、84、84 MHz。实际晶振频率须与镜像对应，固件只检查就绪位和切换状态。

PA1 选 AF1，TIM2_CH2 使用高有效 PWM1。`PSC=83`、`ARR=999`、`CCR2=250`，每周期 1000 µs，高电平 250 µs。运行期 SysTick 的 `LOAD=83999`，周期 1 ms。PC13 每 10 个节拍翻转一次，完整频率 50 Hz，建议用波形观察。

[board.h](board.h) 将记录放在 SRAM `0x20000100` 起的 8 个小端 32 位字。PLL 例复位时显式初始化这些字段。

| 地址 | 字段 | 含义 |
| --- | --- | --- |
| `0x20000100` | `stage` | 2 等待 HSE，3 等待 PLL，4 切换时钟，8 正常运行。启动失败将当前阶段的最高位置 1。 |
| `0x20000104` | `error` | 正常 0，Flash 等待周期读回不符为 1，超时为 3。异常入口写入 IPSR，此时 `stage=0xffffffff`。 |
| `0x20000108`、`0x2000010C`、`0x20000110` | `hclk`、`pclk1`、`pclk2` | 初始均为 16000000。确认切换后写入三个时钟的标称 Hz 值，未测频。 |
| `0x20000114` | `ticks` | 进入阶段 8 后的 SysTick 中断计数。 |
| `0x20000118` | `edges` | EXTI0 已处理的下降沿数，最低位对应 PB0。 |
| `0x2000011C` | `wait_ticks` | 启动阶段累计节拍，等待期间使用 HSI 的 `LOAD=15999`。 |

HSE、PLL 锁定、时钟切换分别最多等待 100、10、10 个启动节拍。缺晶振时约 100 ms 后读到 `stage=0x80000002`、`error=3`。固件关闭 SysTick，停在 `WFI`，PC13 保持高，TIM2 和 EXTI0 未启用。此检查仅覆盖启动过程。

## Windows 重编译与跨平台复核

在仓库根目录运行。默认工具为 Keil MDK-ARM Lite 5.14 的 ARM Compiler 5.05 update 1（build 106）、STM32F4xx_DFP 2.16.0 和 ARM CMSIS 4.2.0。可通过 `-Bin`、`-Dfp`、`-Core` 指定 ARMCC 可执行文件目录、DFP 根目录、含 `core_cm4.h` 的目录。默认输出在 `firmware/rebuild/`，可用 `-OutDir` 另选独立构建目录。

```powershell
pwsh -NoProfile -File .\examples\stm32f401\firmware\build.ps1
python -B -S examples/stm32f401/firmware/check_images.py examples/stm32f401/firmware/rebuild
```

[构建脚本](build.ps1)用 `--cpu=Cortex-M4 --fpu=none`，只引用寄存器与内核头文件。使用自带的[启动代码](startup.c)和[分散加载文件](stm32f401.sct)，无需 HAL、C 运行库或联网下载。设备包按下表选头文件。脚本编译两组并比较每个程序的 `fromelf --bin` 输出。两组相同，发布 xC 组的 AXF、同一文件的 ELF 副本及 `fromelf --i32` 导出的 HEX。链接时去掉了含绝对路径的 `.comment` 节，保留函数符号。再分发时一并保留 [NOTICE.txt](NOTICE.txt)。

| DFP 宏 | 型号 | Flash / SRAM |
| --- | --- | --- |
| `STM32F401xC` | CBU6、RBT6、VBT6 / CCU6、RCT6、VCT6 | 128 或 256 KiB / 64 KiB |
| `STM32F401xE` | CDU6、RDT6、VDT6 / CEU6、RET6、VET6 | 384 或 512 KiB / 96 KiB |

共用 Flash 上限 128 KiB，初始 MSP 选 `0x20010000`。复位和 SysTick 向量为 `0x0800005D`、`0x080000B9`。两档 PLL 的 EXTI0 向量为 `0x080000F5`，位于 `0x08000058`。常态 `WFI` 指令位于 `0x0800008C`。精简向量表仅覆盖内核异常和 IRQ 0–6，增加其他外设中断时需扩展向量表。

[Windows 实编记录](build.txt)包含工具版本、输入摘要、命令、向量和输出摘要。另选目录重编后，四例的 BIN、HEX、ELF、AXF 各自逐字节一致。有效 Flash 字节数依次为 `button` 272、`blink` 224、`pll` 916、`pll25` 916。两档 PLL 有效镜像只有 `0x08000370` 的 M 值不同。

复核随附镜像只需 Python 3.10+ 和仓库源码。[检查脚本](check_images.py)按 12 款芯片配置装载全部 12 份镜像，核对 23 个向量槽、连续 Flash 地址、构建输入及成品摘要。指定重编译目录时额外比对两组 BIN。

```sh
python -B -S examples/stm32f401/firmware/check_images.py
```

## 离线时序实测

在 macOS 安装 Unicorn 2.1.4 后可用以下命令复测，输出目录每次选新路径。`pll25.json` 同样搭配 `scenarios/pll.json` 或 `scenarios/no-hse.json`。

```sh
python -B prq.py simulate examples/stm32f401/button.json --scenario examples/stm32f401/scenarios/button.json -o out/f401-fw-button
python -B prq.py simulate examples/stm32f401/blink.json --scenario examples/stm32f401/scenarios/blink.json -o out/f401-fw-blink
python -B prq.py simulate examples/stm32f401/pll.json --scenario examples/stm32f401/scenarios/pll.json -o out/f401-fw-pll
python -B prq.py simulate examples/stm32f401/pll25.json --scenario examples/stm32f401/scenarios/no-hse.json -o out/f401-fw-no-hse
```

实测四个正常组合和两档缺晶振组合，每组分别装载 HEX、ELF、AXF，三种格式的事件序列相同。以下时间来自离线模型，分辨率为 1 µs，未测量实物和 Proteus 原生波形。

- `button` 在 24 ms 按下、65 ms 松开，PC13 在 30002 µs 变低、70002 µs 恢复高电平。
- `blink` 在 250001 µs 首次拉低 PC13，随后每 250000 µs 翻转。
- 两档 PLL 在 2–35 ms 窗口内各测得 32 个完整 PWM 周期，均为 1 kHz、25%。PB0 在 4000、19000 µs 翻转，PC13 在 10009、20009、30009 µs 翻转。
- 缺晶振时两档均在 100004 µs 写入 `0x80000002`，共收到 100 个启动节拍，未启动 TIM2。
