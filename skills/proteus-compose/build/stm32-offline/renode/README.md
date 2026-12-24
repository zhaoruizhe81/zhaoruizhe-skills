# STM2.1 · Renode 对照实验

发布副本将日志中的本机目录替换为 `<local>`，按发布文件重算 `capture.json` 的日志摘要。时间、寄存器值和模型配置均保持原样。

**保留 Renode 作为启动、寄存器和 GPIO 对照。正式验收采用 Unicorn 2.1.4 与项目内的 F103 外设模型。** 同一份 8 MHz 闪灯固件在两份 Renode 平台上的翻转间隔都是约 27.78 ms，设计值为 250 ms。PR #1125 修正了容量和启动别名，支持读回时钟切换状态，但写入 AHB 二分频后，TIM2 的计数速度仍然不变。

[Windows 18 份日志与摘要](windows/capture.json) · [Mac 18 份日志与摘要](mac/capture.json) · [采集和复判脚本](../../../scripts/probe_renode.py) · [第一阶段固件](../../../examples/stm32/firmware/README.md) · [Proteus 原生记录](../../stm32/README.md)

Windows 10.0.26300 x64、Python 3.13.14、Renode `1.17.1+20261123gite91f8232b`、.NET 10.0.14。两份平台各执行 `blink.elf`、`hse_blink.axf`、`button.elf`，每组冷启动三个独立进程。18 次均无界面退出，退出码为 0。各组的寄存器采样、GPIO 访问、虚拟时间和边界读回跨轮一致。另换新目录各跑一次，六组摘要仍一致。退出码表示采集完整，时钟和 GPIO 差异见下表。

Mac 端为 macOS 27.0（26A425）、arm64、Python 3.14.10。使用同版本官方镜像中的 `Renode.dll` 和原生 ARM 翻译库，由本机 .NET 11.0.0 托管。镜像只读挂载，临时目录中的依赖描述去掉了随包的运行时项，使用本机运行时。此结果未验证随包图形界面或默认启动器。两端使用相同平台、SVD 和固件。各 18 次独立启动，逐行比较内存边界、时钟、GPIO、CPU 读写、定时器和虚拟时间，观测值一致。

初次 Mac 采集中，调度提示插在一条 [PA0 读取记录](console-interleaved.log#L25) 的标签和数值之间。复判先移除固定格式的启动、暂停和恢复提示，再核对五次 `IDR` 读取及三轮一致性。删去数值或混入错误日志均会使复判失败。保留原始日志，不用另一轮的值补齐。

## 实测差异

| 检查 | 官方 `stm32f103.repl` | PR #1125 `stm32f103x8.repl` |
| --- | --- | --- |
| 装载与复位 | Flash 映射 512 MiB、SRAM 256 MiB，地址 0 和 4 读回 0。CPU 从 ELF 推断 `VTOR=0x08000000` | Flash 64 KiB、SRAM 20 KiB，地址 0 和 4 与 Flash 起点的 SP 和复位向量一致 |
| 超出 C8 容量的首个字 | 在 `0x08010000` 和 `0x20005000` 写入的两个标记都能读回 | 两处均读回 0，本测量只检查这两个地址 |
| HSI 闪灯 | [四次 ODR 写入](windows/stock-blink-1.log)，首个完整周期约 55.56 ms | [同样的写入时刻](windows/pr1125-blink-1.log)，周期同左 |
| HSE 启动 | [1.0 和 1.1 ms](windows/stock-hse_blink-1.log) 均停在 `0x0800008A` 读取 `CFGR`，`SWS=0`、`SYST_RVR=0` | [读回 `CFGR=0x05`](windows/pr1125-hse_blink-1.log)，`SWS=01`，开始闪灯。周期仍约 55.56 ms |
| TIM2 每 100 µs 的增量，写 HPRE 前后 | `1000 → 1000`，实测 10 MHz，`CFGR` 仍为 0 | `7200 → 7200`，实测 72 MHz。HSI 的 `CFGR` 从 `0x00` 到 `0x80`，HSE 从 `0x05` 到 `0x85` |
| PA0 施加高、低、高，PC13 响应 | [读到 `1,0,0,1,1`](windows/stock-button-1.log)，2、4、6 ms 时 PC13 为高、低、高 | [输入与输出一致](windows/pr1125-button-1.log)，两版读取间隔均约 1.111 ms，设计值为 10 ms |

**启动与引脚。** 所有日志都记录初始 `SP=0x20005000`、`PC=0x08000041`。固件[先写 BSRR，再设推挽输出](../../../examples/stm32/firmware/startup.c)。两版均报 `Trying to set the state of the input pin #13`，1 ms 时 PC13 连接为低，预装高电平未生效。[对应版本 GPIO 实现](https://github.com/renode/renode-infrastructure/blob/137582ff0564c25f0bf3ea24870018c87a66f88c/src/Emulator/Peripherals/Peripherals/GPIOPort/STM32F1GPIOPort.cs#L175-L190)跳过输入模式下的置位。闪灯时 ODR 和连接状态已变高，GPIOC 的 IDR 仍为 0。按键例在 0、2、4 ms 向 PA0 依次施加高、低、高，换电平前先采样。CPU 读取 IDR 的钩子与监视器采样分开记录。

**时钟与采样。** 两份平台的 SysTick 均为 72 MHz。`LOAD=1,999,999`，按 8 MHz 应每 250 ms 翻转，Proteus 裸片 HSI 和 HSE 的五周期平均区间分别为 490–540 ms 和 460–510 ms。Renode 以 `emulation RunFor` 推进虚拟时间。三组能闪灯的运行中，首次 ODR 写在 27,777,770 ns，PC13 在 27.777 ms 为低、27.778 ms 为高，实测夹住边沿的窗口为 1 µs。钩子以 ns 记录时间，启动阶段两次不同写入都标成 0 ns，未证明逐指令或纳秒级引脚精度。

**独立控制。** 结束固件采样后才由监视器开启 TIM2，设 `PSC=0`、`ARR=65535`、`CNT=0`，先运行 100 µs，再写 `HPRE=/2` 并运行 100 µs。8 MHz 且 APB1 不分频时应得到 `800 → 400`。最后写入容量边界标记 `0xA55AA55A`、`0x5AA55AA5`。这些操作只测模型。第一阶段的 HSE 程序直接切换外部晶振，本实验未测 HAL、PLL 锁定、物理电平或板载 LED。

## 版本与复现

[官方发布页](https://github.com/renode/renode/releases/tag/v1.17.1) 的两个下载包均已核对大小和 SHA-256。Windows 的 `renode-1.17.1.windows-portable.zip` 共 116,693,370 字节，摘要为 `226e7f984e9532847733ef3befe11063a225991e6ad7e7c1423d1f59edf2e744`。Mac 的 `renode-1.17.1.osx-arm64-portable.dmg` 共 87,842,014 字节，摘要为 `4582bf2e2e7b9e413559dac9c87839cd4067c7da37890765011c692e44561e60`。

| 原始输入 | SHA-256 |
| --- | --- |
| [官方 v1.17.1，`e91f8232b`](https://github.com/renode/renode/blob/e91f8232b77f0b73d8f0804da6d2b231be4af046/platforms/cpus/stm32f103.repl) | `63c4a3f5ec1d349a2dfa9e219c0952f78fcc887d31b6669bff217816bb750c31` |
| [PR #1125](https://github.com/renode/renode/pull/1125) 调研时未合并，[固定 `9efb56e59`](https://github.com/renode/renode/blob/9efb56e59cbd48e25f1c5b409a11afc035a2a9de/platforms/cpus/stm32f103x8.repl) | `31ced2f2d26e714326155fc9c953bd464ac9e9ce09a75d0a836fb29ae50e26c3` |
| [两平台共用的 STM32F103.svd.gz](https://dl.antmicro.com/projects/renode/svd/STM32F103.svd.gz) | `c8f03172f4dee4c233b450a7ac49d7e44e75fb4097e8c462b0d028489a39b5ec` |

同一系统上两份平台由同一程序执行。为离线运行，只把 `ApplySVD` 的远程 URL 换成解压后的 `./chip.svd`。各端的 `capture.json` 保存版本、平台文件、固件文件、各组监视器脚本和日志的摘要。两端日志含不同的主机时间和路径，跨端比较使用原始观测值及虚拟时间。

在仓库根目录使用 Python 3.10+。前两条命令只需标准库和留存日志。第三条命令联网获取缺少的三个小文件，同时核对本地转换结果与固件。最后一条命令将 `--renode` 指向解压后的可执行文件，在新目录离线采集。Mac 使用同一脚本并传入相应的可执行文件路径。

```sh
python -B -S scripts/probe_renode.py --review build/stm32-offline/renode/windows
python -B -S scripts/probe_renode.py --review build/stm32-offline/renode/mac
python -B -S scripts/probe_renode.py --sources out/renode-inputs --fetch --review build/stm32-offline/renode/windows
python -B -S scripts/probe_renode.py --sources out/renode-inputs --renode renode_1.17.1-portable/renode.exe --repeat 3 -o out/renode-new
```

`META` 依次列出 0、4、Flash 起点及起点加 4 的读数、SRAM 与 Flash 字节数、SysTick 和 TIM2 频率。`SAMPLE` 列出虚拟 ns、PC、RCC 的 CR、CFGR、APB2ENR、GPIOC 的 CRH、IDR、ODR、PC13 连接状态、SysTick 重装值和 GPIOA 的 IDR。`GPIOA` 是总线读后记录，`GPIOC` 是写前记录，三列为虚拟 ns、寄存器偏移、值。`TIM2` 列出虚拟 ns、CNT、CFGR。`BOUNDS` 为两个标记的回读值。主机时间只用于超时中止。
