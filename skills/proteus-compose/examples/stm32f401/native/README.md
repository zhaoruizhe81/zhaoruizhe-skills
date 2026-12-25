# STM32F401CCU6 原生外设样例

本目录保留原版 `ADDR_NACK`，用于比较电源配置和复判失败。需要显示文字或复测棋盘格时请用[已点亮工程](../oled/README.md)。

电路使用 HSI 16 MHz。转动 RV1 改变 ADC1 通道 0 的采样值，TIM3_CH1 将读数线性映射到 1000–2000 µs 的舵机脉宽，目标周期为 20 ms。K1 接 PB4，使用内部上拉及 R1 的 10 kΩ 外部上拉。按住 K1 或 ADC 转换超时时，D1 点亮，脉宽回到 1500 µs。松开 K1 后恢复随电位器变化。MCU 最小系统使用 3.3 V，舵机和 OLED 使用 5 V，共地。

## 生成工程

在安装了 Proteus 8.17 器件库及 Pillow 的 Windows 主机，从仓库根目录运行。用安装位置设置环境变量，每次生成使用新的输出目录。`compose` 会将清单引用的 `native.hex` 发布到工程旁。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -B prq.py compose examples/stm32f401/native/native.json --snapshots -o out/f401-native/f401-native.pdsprj
```

随附的 HEX 可直接用于生成。重建时用 ARM Compiler 5，脚本默认写入 `rebuild` 子目录，保留地图、AXF 和日志。复验新固件时，在单独的工作副本中把生成的 HEX 放到 `native.json` 旁再重新生成工程。见[原始编译记录](build.txt)。

```powershell
pwsh -NoProfile -File examples/stm32f401/native/build.ps1 -ArmccBin 'E:\Tools\Keil_v5\ARM\ARMCC\bin'
```

## 桌面复验

使用随仓库留存的基准工程可直接复现自动接线。下面两份 `.desktop.json` 绑定该工程的 SHA-256 及 1920×989 客户区。新生成的工程先运行 `python prq.py verify out/f401-native/f401-native.pdsprj --manifest examples/stm32f401/native/native.json --out out/base-check`，再按[仪表配置说明](../../../references/instruments.md)复核坐标与源文件摘要。实采需要独占鼠标，录屏另需 FFmpeg。

```powershell
$e = 'examples/stm32f401/native'
$b = 'build/native/base'
$pds = "$env:PROTEUS_HOME/BIN/PDS.EXE"
python scripts/verify_instruments.py apply "$e/terminal.json" "$b/f401-native.pdsprj" --companion "$b/native.hex" --profile "$e/terminal.desktop.json" --pds $pds -o out/tx
python scripts/verify_instruments.py apply "$e/scope.json" "$b/f401-native.pdsprj" --companion "$b/native.hex" --profile "$e/scope.desktop.json" --pds $pds -o out/scope
python prq.py native out/tx/f401-native.pdsprj --scenario "$e/peripherals.desktop.json" --video -o out/desktop-run
```

已有原图可直接按[复判步骤](../../../references/native.md)重算。七步场景验证 ADC、按键和目标脉宽。当前 OLED 实测停在 `ADDR_NACK`，尚未点亮。[独立示波器测量](../../../references/instruments.md#scope)覆盖 50% 和 60% 两种位置。

从基准图直接生成 I²C 监听副本用 [i2c-only.json](i2c-only.json)。在已有终端图上加调试器用 [i2c.json](i2c.json) 和 [i2c.desktop.json](i2c.desktop.json)。详见[执行命令](../../../references/execution-tools.md)与[首笔地址的逐位记录](../../../build/execution-tools/probe/probe.trace.json)。

## 人工复核

清单预留 U1.PA2（USART2 TX）。将虚拟终端 RX 直接接到 PA2，设置 9600、8N1。启动时发送 `F401 NATIVE HSI16`，之后每 25 个 PWM 更新事件输出一行。`KEY=1` 表示按住，`PWM_US` 是固件写入的目标脉宽。可用示波器在 PA6 独立测量周期和实际脉宽。

1. 将 RV1 调到明显偏离中点的位置，记录 ADC 值和 PA6 脉宽，并比较 RV1 两个位置下的变化。
2. 保持 RV1 位置，依次记录按键松开、按住、松开三阶段的 PB4、D1、PA6 和串口行。预期按住时点灯且脉宽 1500 µs，松开时熄灯并恢复先前脉宽。
3. 核对串口的 `OLED=` 字段和 OLED 画面。`ACK` 表示初始化指令、像素数据和开启显示指令均返回 ACK，预期画面为中央 64×32 像素棋盘格。`ADDR_NACK`、`CTRL_NACK`、`BYTE_NACK` 分别表示地址、控制字节、后续指令或数据字节未应答。`BUS_LOW` 表示启动时总线低电平或传输中 SCL 未拉高。OLED 应答异常后，ADC、保护、PWM 和串口继续运行。

各项证据及状态见 [F401 兼容性记录](../../../references/f401-compatibility.md)。
