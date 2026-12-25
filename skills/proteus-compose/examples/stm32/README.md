# STM32F103C8T6 与 Blue Pill

[下载五份可编辑工程和配套固件](../../build/stm32/stm32-examples.zip) · [原生验收记录](../../build/stm32/README.md) · [固件源码与重编译](firmware/README.md)

解压后保持每个子目录中的工程和固件相邻，在 Proteus 8.17 打开 `.pdsprj`，按 F12 运行。先试 `bare` 或 `board`，按住 K1 时外接 D1 亮，松开时灭。两份工程都使用外接指示灯，便于观察同一信号。

| 清单 | 目标 | 同目录固件 | 观察点 |
| --- | --- | --- | --- |
| [bare.json](bare.json) | LQFP48 裸片，HSI | `button.hex` | K1 拉低 PA0，PC13 跟随 |
| [board.json](board.json) | Blue Pill，HSI | `button.elf` | 相同按键逻辑，使用板级引脚映射 |
| [bare_blink.json](bare_blink.json) | LQFP48 裸片，HSI | `blink.elf` | PC13 每 250 ms 翻转一次 |
| [board_blink.json](board_blink.json) | Blue Pill，HSI | `blink.hex` | 同一段 Flash 程序，改用 HEX |
| [hse.json](hse.json) | LQFP48 裸片，HSE | `hse_blink.axf` | 等待外部晶振就绪并切换成功后闪灯，另设独立 5 V 电阻支路 |

## 从清单重建

从仓库根目录执行。第一条命令可在 Mac 上运行。生成需要带 `CM3_STM32.LIB`、`BluePill.LIB` 和默认模板的 Proteus 安装，验证还需要相应的 Cortex-M3 仿真模型、Windows 交互桌面和 OCR。随例提供已编译固件。

```powershell
python -S prq.py validate examples/stm32/bare.json --syntax-only
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -m pip install Pillow pywin32
python prq.py compose examples/stm32/bare.json --snapshots -o out/bare/bare.pdsprj
python prq.py verify out/bare/bare.pdsprj --manifest examples/stm32/bare.json
python -S prq.py check out/bare/bare.electrical.json --manifest examples/stm32/bare.json -o out/bare/bare.erc.json
python -S prq.py render out/bare/bare.scene.json --manifest examples/stm32/bare.json -o out/bare/bare.svg
```

切换案例时替换命令里的清单名、目录和文件名。使用新输出目录。`compose` 严格回读并复制对应固件，`verify` 打开成品副本、比对网表和读取 ERC。`check` 和 `render` 可在无库机器上复核同版快照。原生功能证据见[按键与闪灯](../../build/stm32/README.md)。

## 离线执行与复判

用同一份 `bare.json` 检查按下和释放 PA0 时 PC13 的变化。第一条命令只用 Python 标准库。后两条会在当前 Python 环境安装引擎并重新执行固件。

```sh
python -S prq.py simulate examples/stm32/bare.json --scenario examples/stm32/scenarios/button.json --replay build/stm32-offline/windows/1/bare -o out/arm-review
python -m pip install unicorn==2.1.4
python prq.py simulate examples/stm32/bare.json --scenario examples/stm32/scenarios/button.json --electrical build/stm32/out/bare/bare.electrical.json -o out/arm-run
```

查看[时钟与中断示例](hal/README.md)、[通信与传感器等五组示例](lab/README.md)、[场景说明](../../references/stm32-offline.md)和[双端验收记录](../../build/stm32-offline/README.md)。

## 改接线时要保留的约束

- 使用 `schemaVersion: 2`、`minimalSystem: true` 和显式 `components`、`nets`。STM32 清单不接受 `modules` 和 `peripherals`，离线虚拟外设写在场景的 `peripherals`、`bus` 或 `sensors` 中。固件路径相对清单，`PROGRAM` 写入文件名。工程生成时校验 64 KiB Flash、20 KiB SRAM、栈顶和 Thumb 复位入口。
- [裸片配置](../../profiles/stm32f103c8t6.json)用 `STM32F103C8` 和 `stm32f103c8t6`，选定 `QFP50P900X900X160-48`。`U1.PA0`、`U1.PA0-WKUP`、`U1.10` 是同一脚，`U1.PC13` 对应 2 脚。PC0–PC12 与 PD2 未引出。自动生成 BOOT0、PB2 下拉、NRST 上拉与复位电容、去耦和模拟电源连接，保留 PA13、PA14 给 SWD。
- [开发板配置](../../profiles/bluepill.json)用 `BLUEPILL` 和 `bluepill`。`U1.H1.5` 对应 PA0，`U1.H1.2` 对应 PC13。数字 `U1.10` 沿用模型脚号，排针第十位应写 `U1.H1.10`。板级模型复用自身的启动和时钟电路，额外把可见 VBAT 接到 3.3 V。
- 两种目标的 `clockHz` 均为 `8000000`。裸片 `clockSource` 可选 `HSI` 或 `HSE`，板级当前只选 `HSI`。裸片 HSI 写 `OSC=0`，示例用 100 kΩ 下拉闲置的 OSCIN_PD0。HSE 自动接入 8 MHz 晶振和两只 18 pF 电容，占用 PD0 和 PD1。板载晶振属性和裸片 HSE 均为 `OSC=8MHz`。所有示例 `CLOCK_SCALE=Off`，实际系统时钟由固件配置 RCC。
- 电源明确写 `3V3`、`5V`、`GND`。本组清单使用默认配置，`VCC` 表示 5 V。隐藏 VDD 和标为 VDD 的端子绑定到 3.3 V 的 `VCC/VDD`，VCC 单独绑定 `+5V`。改绑见 [`vccRail`](../../references/power-models.md)。裸片 VDD 为 24、36、48 脚，VSS 为 23、35、47 脚。VDDA、VBAT 接 3.3 V，VSSA 接地。
- 这组按键使用 Proteus 的 `PULLUP` 数字上拉，PA0 配成浮空输入。按键、上拉和 PA0 三端同网。D1 的阳极通过 1 kΩ 接 3.3 V，阴极接 PC13。更换为电阻上拉或其他模型后需要重新实测输入响应。
