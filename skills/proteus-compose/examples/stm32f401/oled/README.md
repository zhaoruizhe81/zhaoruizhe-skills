# STM32F401CCU6 驱动 OLED12864I2C

从仓库根目录进入 `build/oled`，保持 [f401-oled.pdsprj](../../../build/oled/f401-oled.pdsprj) 和 [native.hex](../../../build/oled/native.hex) 同目录。在 Proteus 8.17 中运行，等仿真时间超过 0.36 秒，观察三行文字和最右边的 A、B、C。`capture` 目录是带记录器的采集副本。

![原生显示](../../../build/oled/oledClose.png)

发布版遮盖了显示截图的任务栏和 ERC 截图中的本机目录。编译记录隐藏主机名，报告使用技能根目录下的相对路径，`<local>` 表示本机工具所在位置。工程、固件、网表和波形保留采集时的原始字节。

## 对照实验

| 工程与供电 | 固件 | 原生结果 |
| --- | --- | --- |
| [旧工程](../../../build/native/base/f401-native.pdsprj)，屏接 5V | [旧棋盘格](../native/native.hex) | [地址第九拍为高](../../../build/execution-tools/probe/probe.trace.json)，黑屏 |
| 新工程，屏接 VCC，VCC 绑定 3.3 V | 同一份旧棋盘格 | [中央 64×32 棋盘格](../../../build/oled/checkerBoard.png) |
| 同一新工程 | [静态页缓冲](native.c) | [三行文字](../../../build/oled/oledFull.png)，24 笔事务、1,515 个字节均应答 |

复测棋盘格时，将新工程复制到独立目录，旁边放 `examples/stm32f401/native/native.hex`。旧 HEX 的 SHA-256 为 `3bee15d19f587ef1670c1ae4f4b94f814d762df602d4e80233b92b01bef6b00b`。两版保持 HSI 16 MHz、PB6/SCL、PB7/SDA 和 4.7 kΩ 上拉到 +5 V。对照说明更换供电配置足以恢复这组模型的显示，未单独鉴定仿真器内部失效机制。

[清单](oled.json)将 `vccRail` 设为 `3V3` 并将屏接到 `VCC`。只改 `vccRail` 不会改变原有显式 `5V` 接线。3.3 V 的可见端子和隐藏 VDD 统一使用 VCC 名称，舵机与上拉仍接独立的 +5 V。详见[供电配置](../../../references/power-models.md)。这是仿真配置，实物须另核对上拉电压、器件额定值与引脚模式。

## 从原始记录复判

在仓库根目录使用 Python 3.10+，输出目录须为新目录。

```sh
python -S prq.py wave build/oled/f401-oled.pdsprj --plan examples/stm32f401/oled/wave.json --replay build/oled/capture -o out/oled-replay
python -S scripts/review_oled.py out/oled-replay/wave.vcd
```

第一步从原始回调重建 VCD。第二步核对本示例的完整启动序列。7 位地址为 `0x3C`，写字节为 `0x78`。检查每个第九拍、初始化命令、八页各 128 字节全零、页 1/4/7 的整页字模和最后的 `AF`。每次写入前显式清空静态页缓冲，末字符覆盖第 120–124 列。字模判据固定于这个示例，换内容需另写预期。连续刷新仍待测试。

[关节实验](../../../build/joint/README.md)使用另一份固件，已核对五次动态刷新后的首行像素，包括长文本缩短后的尾列清零。

## Windows 重新生成

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py compose examples/stm32f401/oled/oled.json --snapshots -o out/oled/f401-oled.pdsprj
python prq.py verify out/oled/f401-oled.pdsprj --manifest examples/stm32f401/oled/oled.json --out out/oled-verify
python prq.py wave out/oled/f401-oled.pdsprj --plan examples/stm32f401/oled/wave.json -o out/oled-capture --timeout 70
python scripts/review_oled.py out/oled-capture/wave.vcd
```

默认使用随附 HEX。重编译用 `./examples/stm32f401/oled/build.ps1 -ArmccBin E:/Tools/Keil_v5/ARM/ARMCC/bin`，产物放到 `rebuild`。先核对[编译记录](build.txt)，测试新固件时让清单副本引用重编结果。

[原生网表和 ERC](../../../build/oled/verify.report.json)已通过，[ERC 截图](../../../build/oled/erc.png)显示零错误。[离线检查](../../../build/oled/offline.erc.json)保留 5 项 `untested`，涉及 SDA 双向驱动、SCL 和舵机控制输入，以及 PB6、PB7 的 5 V 上拉路径。静态检查无法从网表确定这些运行条件。
