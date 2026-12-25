# 清单与测试场景 v2

从仓库根目录运行。清单描述电路，场景描述时序和预期。两者的 `schemaVersion` 都填整数 `2`。已有 [v1](manifest.md) 清单和场景可原样运行。更换端口时也要检查固件写入的端口，清单不会修改 HEX 中的指令。

| 要做的电路 | 修改起点 | 可复核内容 |
| --- | --- | --- |
| 纯数字逻辑 | [计数器](../examples/counter/manifest.json) | 74LS160、74LS10 的 A 单元、BCD 显示和 2 Hz 时钟，无 MCU 和 HEX |
| 现有模块加支路 | [四键八灯加红灯](../examples/e1_key/mixed.json) | 在 P2.0 增加 D1 和 R13，指定位置与方向 |
| 更换位号、端口和按键 | [换脚工程](../examples/remap/manifest.json) | U5 的 P2.3 输入，P1.5 输出，[按键](../examples/remap/press.json)及[多口同步输入](../examples/remap/pins.json) |
| 数字外设 | [矩阵键盘、数码管和脉冲输出](../examples/digital/README.md) | 用 [peripherals](digital-peripherals.md) 绑定引脚，在场景中检查按键、段码、刷新率、PWM 或蜂鸣器驱动 |
| STM32F103C8T6 或 Blue Pill | [五份工程清单](../examples/stm32/README.md) | 裸片或开发板的供电、时钟、ARM 固件、原生按键与闪灯 |
| STM32F401 | [封装、容量和示例](../examples/stm32f401/README.md) | 12 款裸片、HSI、HSE、PLL、EXTI 和 TIM2 PWM |

## 从清单生成工程

静态校验只需 Python 3.10+。完整构建需 Proteus 器件库和模板、Pillow。Windows 交互桌面上可继续用 `verify` 打开工程副本，核对 SDF 和原生 ERC。

```powershell
python -S prq.py validate examples/counter/manifest.json --syntax-only
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py compose examples/counter/manifest.json --snapshots -o out/counter/counter.pdsprj
python prq.py verify out/counter/counter.pdsprj --manifest examples/counter/manifest.json --out out/native/counter
python prq.py compose examples/e1_key/mixed.json --snapshots -o out/mixed/mixed.pdsprj
python prq.py compose examples/remap/manifest.json --snapshots -o out/remap/remap.pdsprj
```

`--snapshots` 同时导出电气快照和布线场景。把快照带到无器件库的机器后可用 `check`、`render`。只需快照时也可单独执行 `snapshot`。重新运行时使用新的输出路径。

```sh
python -S prq.py check out/remap/remap.electrical.json --manifest examples/remap/manifest.json -o out/remap/remap.erc.json
python -S prq.py render out/remap/remap.scene.json --erc out/remap/remap.erc.json -o out/remap/remap.svg
```

## 器件和接线

STM32 清单可在顶层设置 `vccRail`，取值为 `5V`（缺省）或 `3V3`。它同时决定 `nets` 中的 `VCC`、`power_pins` 和全局隐藏 VCC 脚使用哪条供电轨。显式 `3V3`、`5V`、`GND` 的含义固定。切换前核对所有依赖该别名的负载，其他架构不接受这个字段。见[双电源实例](../examples/stm32f401/oled/oled.json)。

用[清单 Schema](../schemas/manifest.v2.schema.json)检查字段。`validate --syntax-only` 还检查重名、端口范围、重复占用和相对路径。库内器件、符号引脚和布局由有库端复核。

- `name` 为工程名。省略 `mcu` 时至少声明一个 `components` 器件，不使用按键或灯组模块，构建不需要 Keil 和 HEX。
- `mcu` 选择 [AT89C51](../profiles/at89c51.json) 时，`ref` 可换，`profile` 可填 `at89c51`，`device` 填 `AT89C51`，`clockHz` 为 `12000000`，`minimalSystem` 为 `true`。`firmware` 指向清单目录内的相对路径。发布时工程和 HEX 同目录。
- STM32 使用 `minimalSystem: true`、显式器件与网络，区分 `3V3`、`5V`、`GND`。固件支持 `.hex`、`.elf`、`.axf`。下文模块与输入示例面向 8051。
- F103 使用 `STM32F103C8` 配 `stm32f103c8t6` 或 `BLUEPILL` 配 `bluepill`，`clockHz` 为 `8000000`。见[两种目标](../examples/stm32/README.md)和[离线场景](stm32-offline.md)。
- F401 例如 `STM32F401CC` 配 `stm32f401ccu6`。`clockSource` 为 `HSI` 时 `clockHz` 填 `16000000`，`HSE` 时填 4000000 到 26000000 之间的晶振频率。见[完整型号表](../examples/stm32f401/README.md)及[虚拟外设](../examples/stm32f401/lab/README.md)。
- `modules` 可省略，`keys` 与 `led_bar` 各至多一组。`target` 对应 MCU 位号。`port` 取 P0–P3，`start` 从 0 计，连续 `count` 位须在同一端口内。`active` 取 `low` 或 `high`。上拉或下拉电阻使用 `pullOhm`，灯组限流电阻使用 `resistanceOhm`。
- 每个 `components` 项必填 `ref`、`device`，可选 `value`、字符串字典 `properties`、`part`、`at`、`rotation`、`layerHint`。`part` 默认 A，一个位号当前只声明一个单元。`at` 是网格坐标 `[x,y]`，整体居中后按相对位置复核。`rotation` 可取 0、90、180、270。`layerHint` 是整数布局提示。
- `nets` 每项为至少两个端点的数组，或带 `name` 与 `pins` 的对象。三端同网一次写全。`VCC`、`GND` 可放入端点数组，也可将器件端点列入 `power_pins`、`ground_pins`。同一物理脚只声明一次，最小系统和模块已经占用的端点也遵守此规则。
- 计数器选用 `CLOCK` 器件，属性 `CLOCK` 设为 `2Hz`，输出脚写 `CLK1.*`。该器件、频率和 `U1.CLK` 的连接均可从原生 SDF 复核。仅在图纸上看到时钟形状不足以证明时钟网有驱动。

## 输入与断言

[场景 Schema](../schemas/scenario.v2.schema.json)使用毫秒定义 `durationMs`、`actions` 和 `expect`。动作可按键名写 `pressed` 或 `released`，也可按引脚写 `low` 或 `released`。高有效按键空闲时施加下拉。相同时刻同一端口的不同位合并写入，跨端口动作之间不推进时间。对同一脚同时发出多条动作会报错，即使使用不同别名。

在换脚示例中，`U5.24`、`U5.P2.3/A11` 和 `U5.P2.3` 是同一输入。`U5.6`、`U5.P1.5`、`D1.K` 和 `net:mirror` 指向同一输出。整口按两位十六进制字节比较，单脚按 `00`、`01` 比较。`holds` 检查一段时间内的稳定值，`sequence` 可相对某次动作检查首次响应、顺序和步长。断言使用实测输入和波形，缺少必要边沿时保留 `untested`。

有 uCsim 0.9.12 时可加载新固件或直接使用样例。Windows 版本的 VCD 构建说明见[引擎验收](../build/f0/README.md)。

```sh
python -S prq.py simulate examples/remap/manifest.json --scenario examples/remap/press.json --electrical build/general/out/remap/remap.electrical.json --sim /path/to/ucsim_51 -o out/press
```

无模拟器时可直接复判仓库内的 Windows 记录。复判沿用原清单、场景、固件以及采集时绑定的电气快照。改过这些输入后应重新采集。

```sh
python -S prq.py simulate examples/remap/manifest.json --scenario examples/remap/press.json --electrical build/general/out/remap/remap.electrical.json --replay build/general/windows/press -o out/replay
```

## 能力范围

[引擎接口](../proteus_compose/engine.py)将识别、校准和波形采集与[信号映射](../proteus_compose/signals.py)、断言、复判分开。目前实际接入 [uCsim](../proteus_compose/ucsim_backend.py)，支持 AT89C51 DIP40、12 MHz、12T、4 KiB 片内程序和[已覆盖的指令范围](../build/f2/README.md)。新增芯片需要验证模型、封装及后端能力。

`simulate` 观察 GPIO 数字值。按网络名采样要求该网能唯一对应一个 GPIO。直接接电源或连多个 GPIO 的网络不做联合求解。P0 为开漏口，波形不证明实际上拉或负载能力。CPU 读取证据限于已核对读取指令的四键八灯固件。数码管内容可从段选和位选波形解码。实际亮度、电流、声响、纯逻辑计数功能与 Proteus 内部按键交互需分别取证。详见[通用化验收](../build/general/README.md)和[数字外设验收](../build/digital/README.md)。
