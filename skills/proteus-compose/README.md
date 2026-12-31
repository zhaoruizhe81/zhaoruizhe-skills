# Proteus Compose

用 JSON 描述电路，用 `prq.py` 生成可编辑的 Proteus 工程，再用网表、引脚波形和断言核对结果。入口见 [SKILL.md](SKILL.md)。

**双轴独立演示**　解压[交付包](build/demo/delivery/delivery.zip)，在 Proteus 8.17 打开 `project/Demo.pdsprj`，让两份 HEX 留在同目录。按[操作手册](examples/demo/README.md)完成回零、夹持、换向、限位和恢复。另有[演示录像](build/demo/standalone/demo.mp4)、[图文报告](build/demo/delivery/report.pdf)和[实验记录](build/demo/README.md)。

**双轴主从同步**　[双 STM32F401 工程](examples/dual/README.md)包含两份独立固件，双向 UART、正交编码器、顺序回零、双端夹持、分段轨迹和故障联锁。`python -BS scripts/review_dual.py` 从[24 组原生记录](build/dual/README.md)复算前馈、交叉耦合、限位停驱和制动后滑移。

**按条件运行仿真**　用 [`prq.py run`](examples/run/README.md) 等待串口、操作按键、发送命令、调整滑端电压和重启，按仿真时间判定结果。[八组原生记录](build/run/README.md)可离线复判。查看[恢复报告](build/run/recovery/report.html)或[加固固件](examples/stm32f401/joint/reliable/README.md)。

**STM32F401 关节伺服**　[打开带终端的工程](examples/stm32f401/joint/README.md)，用 `450` 和 `-365` 验证跨零多圈运动。`python -BS scripts/review_joint.py` 复核 AB、串口、限位、24C02B 和 OLED。安装 Pillow 后运行 `python -B scripts/review_joint.py --pixels` 对照[五帧首行和尾列](build/joint/README.md)。

**STM32F401 与 FreeRTOS**　[双任务示例](examples/stm32f401/rtos/README.md)在 Proteus 8.17 上验证了首次 SVC、PendSV、1 ms 节拍、抢占和队列。运行 `python -S scripts/review_rtos.py build/rtos/queue/capture/wave.vcd --mode queue` 复核实测波形。适用范围为 ARMCC5 整数端口，硬浮点仍待验证。

**STM32F401 点亮 OLED**　打开[工程](build/oled/f401-oled.pdsprj)时把同目录的 `native.hex` 放在旁边。Proteus 8.17 已显示[三行文字](build/oled/oledClose.png)。运行 `python -S scripts/review_oled.py build/oled/capture/wave.vcd` 可复核全部 1,515 个字节的应答、清屏和字模。详见[清单与对照实验](examples/stm32f401/oled/README.md)。下方旧版 `native` 示例保留地址 NACK，供负例测试使用。

**从现有工程开始**　用 `search`、`device` 查真实库，用 `inspect`、`extract` 只读工程。`instrument inject` 按网络添加虚拟终端、示波器或被动 I²C 调试器。`wave` 记录 Proteus 原生数字电平变化，导出带仿真时间的 VCD。两条命令均使用独立副本。见[命令和结果协议](references/execution-tools.md)及[跨工程验收](build/wave/README.md)。

```sh
python -S prq.py instrument inject build/general/out/counter/counter.pdsprj --plan examples/wave/counter.inject.json --sdf build/wave/counter-injection/counter.SDF -o out/counter-scope
python -S prq.py wave build/native/base/f401-native.pdsprj --plan examples/wave/f401.json --replay build/wave/f401 -o out/f401-wave
```

这两条命令只需标准库。第一条把示波器接到计数器的四个网络，并用留存的网表复核。第二条从原始记录还原 PA6、PA2、PB6 和 PB7。打开 `out/f401-wave/wave.vcd` 查看边沿，或读 `wave.report.json` 的 `result.summary.channels.pwm`，实测周期 19.999 ms、高电平宽度 1.5 ms。Windows 重新采集时去掉 `-S` 和 `--replay` 及其目录，另选新输出目录。

`trace` 将桌面记录转成离散事件，`probe` 读取被动 I²C 调试器，`diagnose` 统一旧报告。见[首批执行工具验收](build/execution-tools/README.md)。

```sh
python -S prq.py inspect build/execution-tools/combined/f401-native.pdsprj
python -S prq.py probe build/execution-tools/probe/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --replay build/execution-tools/probe -o out/observe
```

第二条命令只需标准库。打开 `out/observe/probe.report.json`，在 `result.events[0]` 中可见首笔 `S 78 N P`。用新目录加 `--expect-ack` 再跑，工具会在第九拍报告 NACK，退出码为 1。

**复判一次真实的 F401 外设联调**　安装 Pillow 后，在仓库根目录执行下列命令即可从 [Proteus 桌面原图](build/native/README.md)重读仿真时钟、ADC、按键和 PWM 目标值。复判无需安装 Proteus，输出目录须为新目录。

```sh
python prq.py native build/native/terminal/f401-native.pdsprj --scenario examples/stm32f401/native/peripherals.desktop.json --replay build/native/peripherals -o out/peripherals-review
```

该场景验证调节电位器、按住回中、松开恢复。PA6 实际脉宽由[示波器截图](references/instruments.md#scope)独立复核。OLED 返回 `ADDR_NACK`，[显示测试未通过](references/f401-compatibility.md)。重新采集可从[样例工程](examples/stm32f401/native/README.md)和[桌面运行说明](references/native.md)开始。另见[器件供电与出线](references/power-models.md)、[版面复核](references/layout-review.md)和 [CubeMX / Keil 构建](references/toolchain.md)。

**STM32F401** 支持 [12 个裸片型号](examples/stm32f401/README.md)和 Cortex-M4 离线执行。[工程包](build/stm32f401/stm32f401-projects.zip)内有 CCU6 按键和闪灯、RET6 与 VET6 的 84 MHz PLL 示例，以及各型号的按键工程。查看 [Proteus 原生记录和双端复判](build/stm32f401/README.md)或运行 [F401 外设实验](examples/stm32f401/lab/README.md)。

**STM32F103C8T6 与 Blue Pill** 支持生成[五份可编辑工程](build/stm32/stm32-examples.zip)，加载 ARM HEX、ELF、AXF，并在 Mac 和 Windows [离线执行固件](references/stm32-offline.md)。[独立验证包](build/stm32-offline/stm32-offline.zip)含运行代码、示例和 84 组可复判轨迹。从[外设示例](examples/stm32/lab/README.md)可测试通信、显示、传感器和电机驱动。原生 [Proteus 按键与闪灯](build/stm32/README.md)和[离线验收](build/stm32-offline/README.md)分别记录。

无需安装 Proteus 或仿真引擎即可试一次 STM32 串口、I²C 和 SPI 复判。在仓库根目录用 Python 3.10+ 指定一个新输出目录。

```sh
python -S prq.py simulate examples/stm32/lab/bus.manifest.json --scenario examples/stm32/lab/bus.json --replay build/stm32-offline/windows/1/bus -o out/bus-review
```

![4×4 矩阵键盘与七段数码管原理图](build/digital/matrix.png)

## 先试 16 个键

进入包含 `prq.py` 的目录，用 Python 3.10+ 执行以下命令。复判使用随包的 Windows 采样记录，只依赖 Python 标准库。每次选择新的输出目录。

```sh
python -S prq.py validate examples/digital/matrix/manifest.json --syntax-only
python -S prq.py simulate examples/digital/matrix/manifest.json --scenario build/digital/windows/all-keys.json --electrical build/digital/out/matrix/matrix.electrical.json --replay build/digital/windows/all-keys -o out/all-keys
```

打开 `out/all-keys/simulate.report.json`，查看 `checks.offlineInput` 和 `checks.offlineFunction`。这组测试依次按下、释放 `0` 到 `F`，检验键值、显示内容和松键消隐。改过固件、接线或测试场景时，用 `--sim /path/to/ucsim_51` 替换 `--replay` 及其目录，重新采样。

## 生成工程

Windows 上安装 Proteus，配置实际安装路径。以下示例用预编译的 HEX 生成工程，`verify` 会在交互桌面打开工程副本，导出 SDF 并读取原生 ERC 对话框。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -m pip install Pillow pywin32
python prq.py compose examples/digital/matrix/manifest.json --snapshots -o out/matrix/matrix.pdsprj
python prq.py verify out/matrix/matrix.pdsprj --manifest examples/digital/matrix/manifest.json
```

把生成的工程与 HEX 放在同一目录。`verify` 需要 Windows OCR。原生网表与 ERC、离线电气规则和固件测试分别给出结论。检查告警和 `untested` 项，再决定是否交付。

| 想做的事 | 从这里开始 |
| --- | --- |
| 搭纯逻辑电路、增加器件或换端口 | [清单 v2](references/manifest-v2.md) · [工程包](build/general/examples-v2.zip) |
| 验证按键、LED、矩阵键盘、七段显示、PWM 和蜂鸣器数字驱动 | [外设字段](references/digital-peripherals.md) · [三个示例](examples/digital/README.md) · [工程包](build/digital/digital-projects.zip) |
| 在 Mac 或 Windows 从快照检查接线、出 SVG | [四键八灯](examples/e1_key/README.md#offline) · [离线检查说明](references/offline-erc-svg.md) |
| 换 HEX 测试新程序 | [uCsim 构建](build/f0/README.md) · [仿真范围](references/offline-8051.md) |
| 从源码和附图生成实验报告 | [报告格式](SKILL.md#6-报告与附图) · [生成脚本](scripts/make_docx.py)，另装 `python-docx` |

## 安装与复验

从[技能合集](https://github.com/zhaoruizhe81/zhaoruizhe-skills#安装)安装 `proteus-compose`。保留整个目录，升级时将旧版移出客户端的技能目录，避免重复加载。运行 `python -B -m unittest discover -s tests` 可检查安装副本。缺少 Proteus 器件库时，依赖真库的测试会跳过。

AT89C51 离线执行使用 uCsim 0.9.12，按 12 MHz、12T、4 KiB 程序空间建模。STM32F103C8 和 STM32F401 使用 Unicorn 2.1.4 与各自的寄存器和外设模型。数字信号能验证固件驱动，实际电流、亮度、声音和机械响应需要单独测量。按需安装 Proteus、器件库、Keil 或仿真引擎。

工程生成使用随附的 [proteus-auto](https://github.com/AwAIreE/proteus-auto)，原作者 awaire，保留 [MIT 许可](vendor/proteus-auto/LICENSE)。本项目调整了工程写入、布线信息读取和严格回读等逻辑。其他资料来源见[电气规则与绘图调研](references/offline-erc-svg.md)和[8051 仿真调研](references/offline-8051.md)。
