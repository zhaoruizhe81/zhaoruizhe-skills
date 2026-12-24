# STM32F103C8T6 与 Blue Pill 共用固件

两种目标共用同一组文件。BOOT0 接低，从片内 Flash 冷启动。`blink` 和 `button` 保持复位时的 HSI 8 MHz，`hse_blink` 专门测试外部 8 MHz 晶振。三个程序都先将 PC13 锁存为高，再配置成 2 MHz 推挽输出，避免初始化时主动点灯。

| 程序 | 文件 | 可观察行为 |
| --- | --- | --- |
| 闪灯 | [blink.hex](blink.hex) · [blink.axf](blink.axf) · [blink.elf](blink.elf) | 启动时灯灭，约 250 ms 后亮，约 500 ms 后灭，重复周期 500 ms。PA0 不参与。 |
| 独立按键 | [button.hex](button.hex) · [button.axf](button.axf) · [button.elf](button.elf) | PA0 高时 PC13 高，灯灭。按下接地后 PC13 低，灯亮。松开恢复高电平，灯灭。按住上电也会点亮。 |
| 外部晶振诊断 | [hse_blink.axf](hse_blink.axf) | 等待 HSE 就绪并确认已切换系统时钟后，开始与 `blink` 相同的闪灯。等待期间保持灭灯。 |

裸片 LQFP48 的 PC13 为 2 脚，PA0 为 10 脚。两种目标均外接 1 kΩ 限流电阻和低有效 LED，阴极接 PC13。按键例用 `PULLUP` 将 PA0 拉到 3.3 V，常开 K1 接在 PA0 与 GND 之间。将所选固件放在 `.pdsprj` 旁，`PROGRAM` 只填文件名。

[blink.c](blink.c) 选择 HCLK 作为 SysTick 时钟，`LOAD = 1,999,999`，每 2,000,000 个时钟进入一次中断并翻转 PC13。主循环执行 `WFI`。采样间距应小于半周期，按整周期采样可能一直看到同一状态。

[button.c](button.c) 将 PA0 设成浮空输入，每 10 ms 在 SysTick 中断内读取 `GPIOA_IDR` 并更新 PC13。没有上电演示或软件消抖。按下、保持、松开和无输入对照见[独立运行记录](../../../build/stm32/README.md)。

## HSE 启动诊断

[hse_blink.c](hse_blink.c) 按外部 8 MHz 晶振配置，保留复位时的非旁路模式。先置 `RCC_CR.HSEON`，等 `HSERDY=1` 再写 `RCC_CFGR.SW=01`。只有读到 `SWS=01`，才调用原来的 `blink.c` 启动 SysTick。任一条件未满足就持续等待，PC13 保持高，不回退到 HSI 闪灯。首次点亮约在切换成功后 250 ms，另需计入起振和切换时间。该测试检查启动时的 RCC 状态，不测晶振实际频率或运行中失振。

```powershell
pwsh -NoProfile -File .\build_hse.ps1
```

[独立脚本](build_hse.ps1) 只对 `startup.c` 传入 `-Drun=start_hse`，将启动调用指向时钟检查函数。输出在 `rebuild/hse/`。见[实编日志](build_hse.txt)和下方 Flash 摘要。

## Windows 重编译 HSI 两例

在本目录执行以下命令。脚本默认使用 `E:\Tools\Keil_v5\ARM\ARMCC\bin`，可用 `-Bin` 指定其他 ARMCC5 目录。默认输出在 `rebuild/`，保留随附样例。需要另选输出位置时传入 `-OutDir`。

```powershell
pwsh -NoProfile -File .\build.ps1
Get-FileHash .\rebuild\*.bin -Algorithm SHA256
```

构建只使用本目录的 C 源码、头文件及分散加载文件。[startup.c](startup.c) 提供内核异常向量和复位入口，直接调用各自的 `run()`。未使用第三方启动文件、HAL、C 运行库、外设中断或需启动时初始化的静态 RAM 数据。`rebuild/*.dis` 可查看反汇编，`rebuild/build.txt` 记录工具版本、完整命令、链接统计和摘要。

## 三份固件的编译与交叉校验记录

[HSI 日志](build.txt)与 [HSE 日志](build_hse.txt)记录 Windows 上使用 Keil MDK-ARM Lite 5.14、ARM Compiler 5.05 update 1 (build 106) 的编译、链接与导出结果。下表对比 `fromelf --bin` 导出的字节与当前工程所装载的字节。

Flash 为 64 KiB，起点 `0x08000000`。SRAM 为 20 KiB，初始 SP 为 `0x20005000`。三套程序的 Thumb 复位向量和 ELF 入口均为 `0x08000041`，首条指令在 `0x08000040`。

| 程序 | Flash 有效字节 | Flash SHA-256 |
| --- | ---: | --- |
| blink | 152 | `e42ba62d80494c6f7267f01e8200942da61666bbf9907af443886d9447c640ec` |
| button | 200 | `bc755c446e445753b4424b523c40285295efce7687241fa4723ddcaee64240ee` |
| hse_blink | 196 | `93b81a9c0a1473ce8a33a7d5038742cb36155e1409b3512a9fc3906f3f65e3b8` |

每个程序只链接一次。`armlink` 输出的 AXF 已是小端 ARM ELF32。两份 HSI 示例将同一文件另存为 `.elf`，并用 `fromelf --i32` 导出 Intel HEX。HEX 的 04 扩展线性地址为 `0x0800`，05 启动地址为 `0x08000041`。实际装载的字节与 `fromelf --bin` 输出一致。跨目录重编译时，源码路径可能影响 ELF 符号和注释，比较 Flash 时使用上表摘要。

在 macOS 上用 LLVM 独立复核。两份 HSI 示例各有三种格式，HSE 示例只提供 AXF。

```sh
llvm-readelf --file-header --program-headers blink.axf button.axf hse_blink.axf
llvm-objcopy -O binary hse_blink.axf - | shasum -a 256
for app in blink button; do
    llvm-objcopy -I ihex -O binary "$app.hex" - | shasum -a 256
    llvm-objcopy -O binary "$app.axf" - | shasum -a 256
    llvm-objcopy -O binary "$app.elf" - | shasum -a 256
done
```
