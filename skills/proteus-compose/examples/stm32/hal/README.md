# STM32F103C8 双时钟 HAL 测试固件

发布包用 `llvm-objcopy --remove-section=.comment` 去掉两个 HAL ELF 中的本机构建目录。`build.txt` 留存编译时的原始文件摘要，发布版 ELF 的文件大小和摘要会变。用 `python examples/stm32/hal/check_images.py` 核对加载到 Flash 的全部字节。离线验收记录已用发布版固件重新采集。

| 程序 | 时钟输入 | HCLK / PCLK1 / PCLK2 | TIM2 输入 | PA1 高电平 / 周期 | PB1 翻转间隔 |
| --- | --- | --- | --- | --- | --- |
| [hsi.elf](hsi.elf) · [hsi.hex](hsi.hex) | 片内 HSI 8 MHz | 8 / 4 / 8 MHz | 8 MHz | 250 / 1000 µs | 1000 µs |
| [pll.elf](pll.elf) · [pll.hex](pll.hex) | 外部 HSE 8 MHz，PLL ×9 | 72 / 36 / 72 MHz | 72 MHz | 27.778 / 111.111 µs | 111.111 µs |

两例共用 [probe.c](probe.c)，只改变 `USE_HSE_PLL`。上电从内部 Flash 启动。外部晶振接 PD0/PD1，输入仍为 8 MHz。PA0 内部上拉，按键接地。每个下降沿翻转一次 PB0，保持或释放不翻转，未做消抖。PA1 用默认映射的 TIM2_CH2 输出高有效 PWM1，PB1 在 TIM2 更新中断翻转。PC13 初始高，进入运行阶段后每个 SysTick 翻转一次，两个程序均为 1 ms 间隔。PB0、PB1 初始低。主循环执行 `WFI`。

## 重建与校验

在 Windows 仓库根目录运行。默认工具目录为 `E:\Tools\Keil_v5\ARM\ARMCC\bin`，可传 `-Bin`。首次构建联网下载 33 个固定版本的源文件、头文件及许可证，共 2,205,397 字节。缓存位于 `examples/stm32/hal/rebuild/vendor/`。再次运行可传 `-Offline`，所有文件仍逐一检查 SHA-256。`-OutDir` 可指定另一构建目录。

```powershell
pwsh -NoProfile -File .\examples\stm32\hal\build.ps1
pwsh -NoProfile -File .\examples\stm32\hal\build.ps1 -Offline
python -B -S examples/stm32/hal/check_images.py examples/stm32/hal/rebuild
```

[构建脚本](build.ps1)使用 PowerShell 7 和 ARMCC5。`armcc`、`armlink`、`fromelf` 的完整命令、链接符号、分区和摘要见 [Windows 实编日志](build.txt)。日志对应 MDK-ARM Lite 5.14、ARM Compiler 5.05 update 1 build 106、PowerShell 7.6.11。重建目录另有 `.map`、`.dis`、`.bin`。脚本只在输出目录写入构建产物，无需安装 Keil 设备包。

在 macOS 或 Windows 上用 Python 3.10+ 检查随附成品，无需下载第三方库或启动模拟器。

```sh
python -B -S examples/stm32/hal/check_images.py
```

[检查脚本](check_images.py)通过仓库的 ARM 装载器分别解析 ELF 与 Intel HEX，逐地址比较，核对 59 个向量槽、RAM 初值以及 `fromelf --bin` 的摘要。指定重建目录后还比较本次导出的 BIN。实测在全新目录联网编译和在缓存目录离线编译，两次的 BIN、HEX 分别相同。ELF 内含路径，跨目录比较用实际装载字节。

| 镜像 | 连续 Flash 字节数 | 从 `0x08000000` 起的有效字节 SHA-256 |
| --- | ---: | --- |
| hsi | 4152 | `82b1bce67d54161f23c2cd74ff0347d81a2f57e050f3976d020ba138d4741495` |
| pll | 4160 | `9d9a0ac5c90c409e27692488bf5970cdbb1665107420a142981e82e4fffc5caf` |

如果按完整 64 KiB Flash 取摘要，尾部填 `0xff`，对应 HSI 为 `a35b1ba11a0ace7d3d9e72088a86a90f83f3644d9d400e7157f3347937b0a944`，PLL 为 `cc2264f86705f8f14d6c2f7c3a1929ecee387f583c2e6f699a7b9405e29b9755`。

## 启动与观察点

[分散加载文件](stm32f103c8.sct)限定 Flash 为 `0x08000000` 起 64 KiB、SRAM 为 `0x20000000` 起 20 KiB，顶部预留 1 KiB 栈空间，初始 MSP 为 `0x20005000`。[复位入口](startup.c)从 `0x08001028`（HSI）或 `0x08001030`（PLL）拷贝 16 字节未压缩初值到 `0x20000000`，再将 `0x20000100` 到 `0x200001b3` 清零。初始四个字依次为 `8000000`、`1`、`16`、`0`，对应 `SystemCoreClock`、`uwTickFreq`（低字节）、`uwTickPrio` 和 `uwTick`。`SystemInit()` 设置 VTOR，随后执行 `run()`。

| 入口 | 向量号 / IRQn | 向量槽 | HSI / PLL 的 Thumb 指针 |
| --- | --- | --- | --- |
| Reset | 1 | `0x08000004` | `0x08000af5` |
| SysTick | 15 / −1 | `0x0800003c` | `0x08000b39` |
| EXTI0 | 22 / 6 | `0x08000058` | `0x080000ed` |
| TIM2 | 44 / 28 | `0x080000b0` | `0x08000bd5` / `0x08000bdd` |

跟踪指令地址时去掉 Thumb 指针最低位。两份镜像的 `HAL_Init`、`SystemClock_Config`、`HAL_RCC_OscConfig`、`HAL_RCC_ClockConfig` 分别位于 `0x08000338`、`0x08000b64`、`0x080005ec`、`0x0800041c`。`HAL_InitTick` 在 `0x0800035c`，初始化和时钟切换各调用一次。`HAL_IncTick` 在 `0x08000328`。常态 `WFI` 位于 HSI 的 `0x08000ff2` 和 PLL 的 `0x08000ffa`。

`probe` 为十个连续的小端 `uint32_t`。运行时可同时比对 `0x20000000` 的 `SystemCoreClock`、`0x2000000c` 的 `uwTick`、中断记录和波形。

| SRAM 地址 | 字段 | 预期 |
| --- | --- | --- |
| `0x20000100` | `stage` | 正常依次写 1 至 8，到 8 才启用 PC13 翻转 |
| `0x20000104` | `error` | 正常 0。HAL 出错时保存返回值，异常时保存 IPSR |
| `0x20000108` | `hclk` | 8000000 或 72000000 |
| `0x2000010c` | `pclk1` | 4000000 或 36000000 |
| `0x20000110` | `pclk2` | 8000000 或 72000000 |
| `0x20000114` | `ticks` | 每次 SysTick 调用 `HAL_IncTick()` 后读回 `HAL_GetTick()` |
| `0x20000118` | `edges` | 完成的 EXTI0 回调数，PB0 电平为其最低位 |
| `0x2000011c` | `updates` | TIM2 溢出中断处理次数，PB1 电平为其最低位 |
| `0x20000120` | `start_tick` | 进入阶段 8 时的 HAL 节拍。PC13 翻转次数为 `ticks - start_tick` |
| `0x20000124` | `hal_version` | `0x01010a00`，由 `HAL_GetHalVersion()` 返回 |

阶段 1–7 依次对应 HAL 初始化、振荡器、系统和总线时钟、GPIO、PWM 初始化、CH2 配置、PWM 启动。HAL 返回错误时将阶段号最高位置 1，`error` 为 1、2、3 时分别表示错误、忙、超时。其他异常写 `stage=0xffffffff`。HAL 按节拍差大于阈值判超时，HSE、PLL、时钟切换的阈值分别为 100、2、5000 个节拍。等待 HSE 时 SysTick 已工作，GPIO 和 TIM2 尚未启动。

## 寄存器与时序

下表给出冷启动后与两例直接相关的寄存器。时钟和端口的断言只取相关位，保留芯片校准值和只读状态位。

| 寄存器 | 地址 | 访问与预期 |
| --- | --- | --- |
| `RCC_CR` | `0x40021000` | HSI 保持开启且就绪，HSITRIM 为 16。掩码 `0x03030003` 下 HSI 为 `0x3`，PLL 为 `0x03030003`，后者还要求 HSE 和 PLL 均开启、均就绪 |
| `RCC_CR.PLLON` 位带 | `0x42420060` | PLL 例在 `0x08000854` 写 0，配置后在 `0x08000894` 写 1，映射到 CR 位 24。HAL 读 CR 位 25 等待 PLLRDY |
| `RCC_CFGR` | `0x40021004` | 分频切换时 APB1、APB2 暂设为 /16。最终掩码 `0x003f3fff` 下 HSI 为 `0x00000400`，PLL 为 `0x001d040a`。PLL 例 HSE 不分频，PLLMUL 编码 7，SW 和 SWS 均为 2 |
| `RCC_APB2ENR` / `RCC_APB1ENR` | `0x40021018` / `0x4002101c` | APB2 开 AFIO、GPIOA/B/C，掩码 `0x1d`。APB1 开 TIM2，位 0 为 1 |
| `FLASH_ACR` | `0x40022000` | HAL 启用预取，掩码 `0x17` 下 HSI 为 `0x10`，PLL 在切换前写入并读回 2 个等待周期，结果 `0x12` |
| `SCB_VTOR` / `SCB_AIRCR` | `0xe000ed08` / `0xe000ed0c` | VTOR 为 `0x08000000`。AIRCR 写键 `0x05fa`，PRIGROUP 取 3，四个有效优先级位均用于抢占优先级 |
| `SysTick_CTRL` / `LOAD` / `VAL` | `0xe000e010` / `0xe000e014` / `0xe000e018` | `LOAD` 初值 7999，再写 7999 或 71999。每次配置均清 `VAL`，`CTRL` 低三位为 7，时钟为 HCLK |
| `SCB_SHPR3` / `NVIC_IPR` | `0xe000ed23` / `0xe000e406` / `0xe000e41c` | 字节写，依次为 SysTick `0xf0`、EXTI0 `0x10`、TIM2 `0x20` |
| `NVIC_ISER0` | `0xe000e100` | 写 1 使能，依次写 `0x40` 和 `0x10000000`，最终 `0x10000040` |
| `GPIOA_CRL` / `GPIOB_CRL` / `GPIOC_CRH` | `0x40010800` / `0x40010c00` / `0x40011004` | PA0 输入上拉，PA1 复用推挽，CRL 低字节 `0xa8`。PB0/PB1 推挽，低字节 `0x22`。PC13 在 CRH 位 23–20 写 `2` |
| `GPIOx_ODR` / `GPIOx_BSRR` | 端口基址 `+0x0c` / `+0x10` | A/B/C 基址为 `0x40010800` / `0x40010c00` / `0x40011000`。PA0 的 ODR 位为 1。HAL 翻转读取 ODR 后写 BSRR，低半字置位，高半字复位 |
| `AFIO_EXTICR1` | `0x40010008` | 低四位清零，EXTI0 取 PA0。TIM2 使用复位映射 |
| `EXTI_IMR` / `EMR` / `RTSR` / `FTSR` / `PR` | `0x40010400` 起，偏移 `0` / `4` / `8` / `0x0c` / `0x14` | 位 0 的配置依次为 1、0、0、1。PR 在初始化和 EXTI0 响应时写 1 清除 |

TIM2 基址为 `0x40000000`，两例参数完全相同。

| 偏移 | 寄存器 | 预期 |
| --- | --- | --- |
| `0x00` / `0x04` / `0x08` | `CR1` / `CR2` / `SMCR` | CR1 从 `0x80` 到 `0x81`，向上连续计数、ARR 预装载。CR2 为 0，SMCR 的 SMS 为 0 |
| `0x0c` / `0x10` / `0x14` | `DIER` / `SR` / `EGR` | 初始化和通道配置后各写一次 `UG=1`。打开 UIE 前清 UIF，避免误计溢出。`DIER=1`，仅开更新中断。SR 写 0 清对应位，HAL 清更新中断时写 `0xfffffffe` |
| `0x18` / `0x20` | `CCMR1` / `CCER` | CH2 选择 PWM1 并开启预装载，`0x6800`。CC2E 为 1，CC2P 为 0，`CCER=0x10` |
| `0x24` / `0x28` / `0x2c` / `0x38` | `CNT` / `PSC` / `ARR` / `CCR2` | CNT 按 0 至 999 循环，PSC 为 7，ARR 为 999，CCR2 为 250。CNT 小于 250 时 PA1 高 |

APB1 分频为 2，故 `TIM2CLK = 2 × PCLK1`。每周期 `8 × 1000 = 8000` 个 TIM2 时钟，高电平 `8 × 250 = 2000` 个时钟。PWM 频率分别为 1 kHz 和 9 kHz，占空比均为 25%。PB1 每次更新翻转，完整方波频率为 PWM 的一半。PC13 完整周期为 2 ms。测量应跳过 GPIO 初始化电平和首个不完整周期。

### 本次离线执行核对

使用仓库的 `ArmEngine` 在 macOS 对两例各执行 ELF 和 HEX，运行 8 ms。PA0 在 2100、4350 µs 拉低，在 2750、5000 µs 释放，由内部上拉恢复高。两个格式生成的同例事件序列一致。按指令地址核对，两例均依次执行 `HAL_Init`、`SystemClock_Config`、`HAL_RCC_OscConfig`、`HAL_RCC_ClockConfig`，各命中一次，`HAL_InitTick` 各命中两次。

| 记录项 | HSI | PLL |
| --- | ---: | ---: |
| 进入阶段 8 | 176 µs | 71 µs |
| SysTick / EXTI0 / TIM2 中断次数 | 7 / 2 / 7 | 7 / 2 / 71 |
| PB0 两次翻转时刻 | 2102、4352 µs | 2100、4350 µs |
| PC13 相邻翻转间隔 | 1000 µs | 1000 µs |
| PB1 相邻翻转间隔 | 1000 µs | 111 或 112 µs |
| PA1 高 / 低电平宽度 | 250 / 750 µs | 27–28 / 83–84 µs |

去掉全部按键动作再运行 8 ms，两例 `edges` 均为 0，`ticks` 和 `updates` 与按键组相同。将 `pll.hex` 的外部时钟输入设为 0 并运行 104 ms，101033 µs 时观察到 `stage=0x80000002`、`error=3`。GPIO、TIM2 没有启动。以上时间来自本次离线模型，事件分辨率为 1 µs。同一微秒内记录的输入和响应仍有执行先后。实际晶振起振时间、硬件中断延迟和 Proteus 原生波形需分别测量。

## 依赖与许可

[来源清单](sources.sha256.txt)逐文件固定内容。脚本按 [STM32CubeF1 v1.8.6](https://github.com/STMicroelectronics/STM32CubeF1/tree/42472d601caa457b02d849c7de5f9792629ee324) 的子模块提交取源，保留原始文件。HAL 的 TIM 驱动引用 DMA 和 TIM 扩展符号，构建时编译对应单元，运行未启用 DMA。此目录只随附自有源码、编译成品、日志和许可文本。

| 上游 | 版本和提交 | 版权和许可 |
| --- | --- | --- |
| [STM32F1 HAL](https://github.com/STMicroelectronics/stm32f1xx-hal-driver/tree/77fbb30b7a1d02533980400083e48c559aae5a4f) | v1.1.10，`77fbb30b7a1d02533980400083e48c559aae5a4f` | © 2016、2017、2021 STMicroelectronics，[BSD-3-Clause](licenses/STM32F1-HAL.md) |
| [STM32F1 CMSIS Device](https://github.com/STMicroelectronics/cmsis-device-f1/tree/8a76309ed1250d817e9c888c4417171d2ba3ba63) | v4.3.5，`8a76309ed1250d817e9c888c4417171d2ba3ba63` | © 2017–2021 STMicroelectronics，[Apache-2.0](licenses/Apache-2.0.txt) |
| [CMSIS Core](https://github.com/STMicroelectronics/STM32CubeF1/tree/42472d601caa457b02d849c7de5f9792629ee324/Drivers/CMSIS) | `core_cm3.h` v5.0.8，`42472d601caa457b02d849c7de5f9792629ee324` | © 2009–2018 Arm Limited，[Apache-2.0](licenses/Apache-2.0.txt) |

分发含固件的工程时请一并保留 `licenses/` 和以上版权信息。
