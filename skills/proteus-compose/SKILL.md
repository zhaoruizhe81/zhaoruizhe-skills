---
name: proteus-compose
description: 查询 Proteus 器件和封装，解析已有 .pdsprj 工程，或从 JSON 生成可编辑电路、自动布局布线、检查电气规则和绘制 SVG。支持按指定网络添加虚拟终端、示波器和被动 I²C 调试器，连续采集原生数字波形，导出 VCD 并离线复判。按仿真时间闭环执行 JSON 场景，自动按键、串口收发、滑端激励、重启、截图、断言和生成验收报告。用于 STM32F401、STM32F103C8T6、Blue Pill、数字逻辑和 51 单片机课程设计、Keil HEX、ELF、AXF、网表、ERC、仿真附图和 Word 实验报告。含 F401CCU6 FreeRTOS 整数端口调度及队列、双控制器 UART 通信、双轴主从同步与夹持联锁、L293D 关节伺服、正交编码器、PID、24C02B 保存及 OLED 动态刷新实测。支持 AT89C51 与 STM32 离线波形断言和复判，含 GPIO、按键、数码管、PWM、PLL、中断、UART、I²C、SPI、OLED、LCD、温湿度、ADC 和电机驱动测试。
---

# Proteus Compose · 声明式电路设计与仿真

## JSON 入口

**直接演示双轴搬运**　用[独立工程和两份 HEX](examples/demo/README.md)在 Proteus 8.17 直接操作按键、夹持反馈和虚拟终端。自动取证使用测量副本。`python -B scripts/review_demo.py --pixels` 用 Pillow 核对[原生截图与波形](build/demo/README.md)。交付时按[验包说明](references/demo-delivery.md)复查报告、固件和视频。

**双轴同步和双端夹持**　使用[双 F401 工程](examples/dual/README.md)及专用 `scripts/build_dual.py` 生成两个控制节点。两份 HEX 分别绑定 U1、U2。`python -BS scripts/review_dual.py` 从[原始回调](build/dual/README.md)复核双向 UART、编码器、停驱、夹具反馈和同步误差。分开判断驱动切断与机械停稳。

**原生闭环**　先 `extract` 核对引脚。按[场景格式](examples/run/README.md)声明 `channels`、`inputs`、`decoders` 和 `steps`。从 `python -BS prq.py run build/220/e1_key.pdsprj --scenario examples/run/e1.json --replay build/run/e1 -o out/run-e1` 开始。Windows 新采集去掉 `-S` 和 `--replay` 参数及目录，另选全新输出目录。查看 `report.html`、`checks.function` 和首个未通过的步骤。区分 [OLED 总线解码](references/run-decode.md)、实际屏幕和[电源保持预算](references/power-loss.md)。

**关节伺服与编码器**　用 [F401 关节工程](examples/stm32f401/joint/README.md)复现回零、跨零多圈和限位。`python -BS scripts/review_joint.py` 从原始回调独立核对 AB、驱动、串口及双槽恢复。PB8/PB9 接 24C02B，PB6/PB7 接 OLED。写入要查回读，恢复要区分同窗口重启与关闭重开。安装 Pillow 后用 `python -B scripts/review_joint.py --pixels` 对照[动态刷新与尾列](build/joint/README.md)。

**STM32F401 与 FreeRTOS**　先用[裸机探针和双任务工程](examples/stm32f401/rtos/README.md)区分向量、启动屏蔽、队列复制与延时换算问题。运行 `python -S scripts/review_rtos.py build/rtos/queue/capture/wave.vcd --mode queue` 复判。只在本例 Proteus 8.17 仿真副本使用首次 SVC 前清 BASEPRI 的兼容处理。ARMCC5 整数端口已有成功记录，硬浮点上下文待验证。

在包含 `prq.py` 的技能目录下执行命令，使用 Python 3.10 或更高版本。跨目录调用时，给 `prq.py` 和输入、输出传入明确路径。固件路径相对清单文件解析。[快速开始](README.md)提供无需安装 Proteus 的复判示例。

**STM32F401 与 OLED12864I2C**　从[已点亮的示例](examples/stm32f401/oled/README.md)开始。v2 清单设 `"vccRail": "3V3"`，用 `["VCC", "OLED1.VCC"]` 接屏，明确使用 5 V 的负载另接 `5V`。生成器统一 3.3 V 端子名称和隐藏 VDD 绑定。用 `wave` 采集 PB6、PB7，`python -S scripts/review_oled.py build/oled/capture/wave.vcd` 只复核本例启动序列。另查[屏幕原图](build/oled/oledClose.png)。旧 `native` 联调工程保留 NACK 反例。实物的上拉电压须独立核对。

**在已有工程接仪表**　用 `inspect` 检查覆盖范围，`extract` 确认引脚、端子、网络编号及供电轨。`search`、`device` 核对本机库中的型号和封装。对能完整回读的 8.17 单张根图，按[清单](examples/wave/e1_key.inject.json)运行 `instrument inject`，在 Windows 加 `--verify` 重开副本、导出并比对完整 SDF。换源工程后重新取网号。

**测数字时序**　用 `wave` 直接指定[通道和仿真时间窗口](examples/wave/f401.json)，无需先接示波器。保留原始回调、VCD、网表和报告，使用 `--replay` 离线重算。采集完成看 `checks.capture`，波形复核看 `checks.waveform`，外设功能需另设判据。`trace` 复查桌面离散事件，`probe` 采集或复判一笔被动 I²C 事务。只有写事务明确要求应答时才加 `--expect-ack`。解读报告先看 `exitCode`、`stage` 和 `diagnostics`，旧报告可用 `diagnose`。适用版本和命令见[执行工具](references/execution-tools.md)。

**原生外设联调**　参考 [F401CCU6 工程](examples/stm32f401/native/README.md)。先核对[供电和引脚出线](references/power-models.md)、[版面](references/layout-review.md)及[构建产物身份](references/toolchain.md)，再用 `verify` 核对基础工程的 SDF 和 ERC。用[仪表清单](references/instruments.md)在独立副本添加终端或示波器，重开后核对全部网络。[`native`](references/native.md) 在 Windows 操作桌面和采集，`native --replay` 用 Pillow 在其他机器重读原图。记录每个外设的结果，本例的 OLED 地址未应答，参见[兼容性记录](references/f401-compatibility.md)。

**STM32F401** 从 [12 个型号与封装表](examples/stm32f401/README.md)选择 `device`、`profile`。CCU6 按键用 [button.json](examples/stm32f401/button.json)，84 MHz 用 [8 MHz 输入](examples/stm32f401/pll.json)或 [25 MHz 输入](examples/stm32f401/pll25.json)。`clockHz` 填 HSI 或 HSE 的实际输入频率。换封装时核对 VDDA、VREF+、VCAP 和脚号，换晶振同步修改固件的 PLLM。参考 [F401 外设场景](examples/stm32f401/lab/README.md)和[验收记录](build/stm32f401/README.md)。

**STM32F103** 从[裸片与 Blue Pill 示例](examples/stm32/README.md)选择清单。两类 STM32 均用 v2 的 `components` 和 `nets` 声明外接器件，核对封装、3.3 V 供电、启动和时钟。`compose` 支持 ARM HEX、ELF、AXF。`verify` 校验原生网表与 ERC，Proteus 功能结论另看[按键与闪灯记录](build/stm32/README.md)。

**STM32 离线仿真**使用 `python -m pip install unicorn==2.1.4` 后运行 `python prq.py simulate examples/stm32/pll.manifest.json --scenario examples/stm32/scenarios/pll.json -o out/pll`。复判已有记录可不安装依赖，改用 `python -S`，增加 `--replay build/stm32-offline/windows/1/pll` 并换新输出目录。虚拟设备写在场景里。先查 `checks.offlineExecution`、`offlineInput`、`offlineFunction`，再读 `evaluation.firstDifference`。参阅[边界和参数](references/stm32-offline.md)、[外设接线与用例](examples/stm32/lab/README.md)和[两端实测](build/stm32-offline/README.md)。仅 8051 使用 `--sim` 指定 uCsim。

按键、LED、矩阵键盘、七段数码管、PWM 和蜂鸣器驱动可用 [v2 数字外设](references/digital-peripherals.md)描述。选取[示例工程](examples/digital/README.md)，在清单 `peripherals` 绑定信号，在测试场景写动作和断言。用 `simulate` 核对 HEX 的数字波形，报告中单列 `verify` 取得的原生网表和 ERC。亮度、实际电流、声响及 Proteus 画布交互需另行验证。

新电路优先使用[清单与场景 v2](references/manifest-v2.md)。纯逻辑参考[计数器](examples/counter/manifest.json)，模块与独立器件混用参考[增加 LED 支路](examples/e1_key/mixed.json)，更换 MCU 位号或端口参考[换脚工程](examples/remap/manifest.json)和[按键场景](examples/remap/press.json)。已有[四键八灯 v1](examples/e1_key/README.md)可按[原字段](references/manifest.md)继续使用。清单尚未覆盖的器件行为见第 2–3 节的 Python 接口。

```powershell
python prq.py validate examples/e1_key/manifest.json --syntax-only
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py compose examples/e1_key/manifest.json -o out/e1_key.pdsprj
python prq.py verify out/e1_key.pdsprj --manifest examples/e1_key/manifest.json --frames
```

第一行可在 Mac 离线执行。构建使用仓库内的引擎、真实库、模板和 Pillow。声明 `mcu` 时需要目标架构的已编译固件。验证需要 Windows 交互桌面、pywin32 和 Windows OCR。`verify` 只打开成品副本，核对网表和 ERC。`--frames` 另取四帧 200 DPI 原图与仿真时间供判读。上电自检、输入响应分别记录，未实测项保留 `untested`。

**日常检查和出图无需启动 Proteus。** 有库端用 `python prq.py snapshot examples/e1_key/manifest.json -o snapshots`，或在 `compose` 时加 `--snapshots`。之后 Mac 和 Windows 都能只用 Python 标准库复核该版电路。

```sh
python prq.py check snapshots/e1_key.electrical.json --manifest examples/e1_key/manifest.json -o review/e1_key.erc.json
python prq.py render snapshots/e1_key.scene.json --manifest examples/e1_key/manifest.json -o review/e1_key.svg
python prq.py render snapshots/e1_key.scene.json --erc review/e1_key.erc.json -o review/e1_key.marked.svg
```

清单或库变化后重新导出。检查 `checks.offlineErc.active` 的未豁免告警，尤其是端口总负载。`check` 允许带告警通过。原生 ERC、仿真和功能结论分别记录。见[示例与退出码](examples/e1_key/README.md#offline)和[两版证据](build/offline/README.md)。

**离线测按键和时序。** 用 `python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --sim /path/to/ucsim_51 -o out/k2`。换固件用 `--hex`，核对接线用 `--electrical`。复判时用 `--replay out/k2` 替换 `--sim` 和路径，指定新输出目录。检查 `simulate.report.json` 中的 `checks.offlineExecution`、`checks.offlineInput`、`checks.offlineFunction` 与 `evaluation.firstDifference`。缺少所需采样时标记 `untested`。见[可直接复判的示例](examples/e1_key/README.md#simulate)、[模型限制](build/f2/README.md)和[双端记录](build/m4a/README.md)。

**8.17 手改阻值后，先使用 Tools → Netlist Compiler 导出新 SDF，再另存，关闭重开检查 Resistance。** 实测直接保存时，图纸和元件数据库可能保留不同的值。

## 0. 原生工程与验证

`.pdsprj` 是 ZIP 容器。生成器在 `ROOT.DSN` 和 `ROOT.CDB` 中保存图纸、器件与属性。用 `compose` 生成并严格回读，修改器件或接线后从清单重新生成。没有信号证据时，工程能打开也要保留固件执行和功能的待验状态。

构建 AT89C51 示例时，检查以下四项。

1. `PROTEUS_HOME` 必须指向**带版本号**的 Proteus 安装目录
2. MCU 必须接齐晶振 + 22pF×2 + RST→GND + EA→VCC
3. 固件 `PROGRAM` 写相对文件名，`.hex` 与工程放同一目录
4. 涉及画布坐标操作前，先把 Proteus 窗口最大化

`circuit_kit.add_minimal_system()` 负责最小系统接线。构建前配置安装路径，交付前核对工程与固件。

- **不要用脚本二进制改 `ROOT.DSN` 里的字符串**。工程有偏移表，字符串长度一变就错位，Proteus 打开即崩 `ISIS.DLL [00038BC8]`。改路径走 GUI 或者重新生成。
- **用段选和位选信号复核读数**。部分 7SEG 模型在画布上持续显示 `8`，可用 `simulate` 解码显示值和刷新率。详见 `references/pitfalls.md` 第 3 条。

---

## 1. 环境

分两类机器，职责不同：

| 机器 | 能做什么 |
|---|---|
| 装了 Proteus 的 Windows | 生成电路、跑原生仿真、导出网表与截图。安装 Keil 后可编译 C51 |
| Python 3.10+ | 校验清单语法、检查快照、出 SVG、复判轨迹。8051 新采集需 uCsim，STM32 需 Unicorn，Word 报告需 python-docx |

`Schematic()` 构造时要扫本机 `.LIB` 建引脚表，所以**电路生成这一半必须在装了 Proteus 的机器上跑**。

### 依赖

```powershell
# 器件库定位，必须显式设，否则会扫到别的版本库
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
```

`prq.py` 使用随附的 `vendor/proteus-auto/`。旧入口 `scripts/build_examples.py` 另可通过 `PROTEUS_AUTO_HOME` 指定外部引擎。

Python 侧：`core/` 是纯标准库（`driver.py` 需要 `pywin32`），`preview.py` 需要 `Pillow`，文档侧需要 `python-docx`。

Windows 上用同一个解释器安装依赖和运行命令，例如 `python -m pip install Pillow pywin32 python-docx`。

### 目录约定

```
<work>/
  src/            # .c 源码与生成的 .hex
  proj/gen/       # 生成的 .pdsprj，跑仿真时把 .hex 也放这里
  report/         # docx/pdf 与原理图 PNG
```

---

## 2. 最小可跑流程

先跑通这一个，再谈别的。它验证了整条链路是否通畅。

```python
import os, sys
SKILL = r'<skill 的绝对路径>'          # 含 SKILL.md 的那个目录
sys.path.insert(0, os.path.join(SKILL, 'vendor', 'proteus-auto'))
sys.path.insert(0, os.path.join(SKILL, 'scripts'))

from core.schematic import Schematic
from circuit_kit import add_minimal_system, add_keys, add_led_bar, save

sch = Schematic("demo")
u1 = add_minimal_system(sch, program="demo.hex")   # MCU + 晶振 + RST + EA
add_keys(sch, u1, port="P1", count=4)              # 4 键接 P1.0~P1.3
add_led_bar(sch, u1, port="P3", count=8)           # 8 LED 接 P3.0~P3.7

sch.layout_and_route()
save(sch, r"E:\Projects\Proteus\proj\gen\demo.pdsprj")
```

跑起来后立刻检查工程体积：**~17KB 说明器件库是对的，~5.9KB 说明 `PROTEUS_HOME` 没生效**。这个数值比任何日志都直接。

`scripts/build_examples.py` 已经把四个实验（独立键盘 / 矩阵键盘 / 数码管动态 / 秒表）写成完整可改的示例。首次真机跑通时四个工程的体积是：

```
e1_key.pdsprj        18222 bytes
e2_matrix.pdsprj     18189 bytes
e3_scan.pdsprj       17943 bytes
e4_stopwatch.pdsprj  17123 bytes
```

四个都在 Proteus 8.17 里正常打开，标题显示 `xxx - Proteus 8 Professional - Schematic Capture`，没有 `VGDVC.DLL` 崩溃。拿它们当起点改，比自己从零拼省事得多。

然后写个最小固件（下面第 4 节），编译，把 `.hex` 丢进 `proj/gen/`，打开工程按 F12。程序在跑的话，引脚方块会变色。

---

## 3. 电路生成

### 3.1 用 circuit_kit 拼常用的几种

```python
from circuit_kit import (add_minimal_system, add_keys, add_led_bar,
                         add_matrix_keypad, add_7seg_static, add_7seg_mpx8,
                         ep, ports, pin_name, save)
```

| 函数 | 用途 |
|---|---|
| `add_minimal_system(sch, program=...)` | MCU + 晶振 + 22pF×2 + RST + EA，四样齐备 |
| `add_keys(...)` | 一组独立按键，自带 10k 上拉/下拉 |
| `add_led_bar(...)` | 一排 LED + 限流电阻，默认低电平点亮 |
| `add_matrix_keypad(...)` | 4×4 矩阵，行在 P1 高四位、列在低四位 |
| `add_7seg_static(...)` | 单只数码管，每段串限流电阻 |
| `add_7seg_mpx8(...)` | 8 位动态扫描，段选/位选直连 |

位号冲突是真会报错的。按键上拉默认从 `R9` 起，就是因为 LED 限流占用 `R1~R8`。自己排位号时记住这条。

每张原理图独立记录电源和地终端的位号计数。

### 3.2 不够用就手写

kit 只覆盖最高频的几种。碰到它没封装的器件，直接调 `Schematic` 原语，写法很直白：

```python
sch.add("LS1", "SOUNDER", at=(40, 0))
sch.connect("LS1.1", ep(u1, "P3.2"))
sch.tie_ground("LS1.2", ref="GND_1")
```

`connect()` 会校验引脚名并把前缀匹配规范化，写错了立刻报错并列出该器件的全部可用引脚——比打开 Proteus 看引脚图快。完整 API 见 `references/proteus-auto-api.md`。

### 3.3 布线失败的处理

`layout_and_route()` 失败会抛 `RuntimeError`，错误信息里带诊断，形如：

```
网络 N$007 共 3 个引脚，跨度 18.0 x 4.5 格
单网络并行线估算需要约 9 格通道
失败引脚所在器件 RP1 与最近的 U1 之间间隙约 6.0 格
建议把 RP1 或 U1 沿空白方向拉开 至少 7 格
```

照着改 `at=` 坐标把器件拉开。经验值：**器件之间留 15~20 个网格单位**。这是几何约束，不是算法能绕过的——已经做过 gap 扫描验证，几何够时新旧算法都一轮布通。

三端一网（`DS1.A` + `P0.0` + `R1.1` 一次 `connect`）比拆成两次成功率高，布线器能一次规划走线。

---

## 4. 固件

### 4.1 编译

```powershell
$env:PATH = 'C:\Keil_v5\C51\BIN;' + $env:PATH
Set-Location E:\Projects\Proteus\src
& C51.EXE e1_key.c
& BL51.EXE 'e1_key.OBJ TO e1_key'    # 输出名不带扩展
& OH51.EXE e1_key                     # 产出 e1_key.hex
```

`BL51` 的输出文件**没有扩展名**，`OH51` 读的就是它。漏了这步会以为编译失败。

### 4.2 固件必须适配仿真环境

保留题目要求的按键逻辑。可单独安排上电自检，结束后等待按键。验收按键时同时记录按下、释放时的输入电平和对应输出，区分窗口失焦、按键未命中和程序错误。仅观察到上电流水时，报告只写已验证上电自检的对应阶段。

如果真的需要按键，优先用 `Shift+Pause` 停止 → 鼠标悬停按键按 `Space` 锁存 → `F12` 运行。Stop 之后 actuator 保留状态，按下状态能带进仿真。

### 4.3 一个容易漏的 bug

扫描式键处理里，`keyval` 置位后一定要清掉，否则松手后最后一次功能无限重复：

```c
switch (keyval) {
    case 1: forward();  break;
    case 2: backward(); break;
    ...
}
keyval = 0;      /* ← 漏这行，功能就锁死了 */
```

因为四个功能本身都是循环视觉效果，看起来像正常的流水灯，很难发现。但「按 K2 切到反向」这种切换在松手后无法判断是否生效。

---

## 5. 真机验证

验收已发布的清单工程使用上面的 `verify`。以下旧接口会重建同名工程并保存，仅在单独开发目录使用。旧接口返回 ERC 为零时仍需复核原始对话框。

```python
from core.driver import ProteusDriver
drv = ProteusDriver()
art = drv.build_and_verify(sch, out_dir, tag="e1_key", sim_seconds=2.2)
print(art.pdsprj_path, art.sdf_result, art.erc_errors, art.elapsed_sec)
```

它做的事：打开 Proteus → **最大化窗口** → 导出原生 `.SDF` 网表 → 与你 `connect()` 出来的期望网表做 100% 集合比对 → ERC → 跑仿真 → 导出 300DPI PNG。

那条「最大化窗口」不是可有可无的礼貌动作。窗口没最大化时画布底边约在 y≈1010 而任务栏从 y≈1040 起，按旧坐标点播放键会点在任务栏上，表现为「仿真完全没启动」。

### 怎么确认程序真的在跑

`native` 的 `checks.execution` 只确认采样间仿真时钟递增。`0 Message(s)`、`ANIMATING` 和 `CPU load` 均不足以证明目标固件按预期执行。

1. 核对工程和固件摘要，再按场景施加输入。对比操作前后引脚电平或串口读数，红色按高电平、蓝色按低电平、灰色按未知处理。
2. 读取 `checks.function` 及具体断言。串口中的目标脉宽要与引脚实测分开报告，显示器还要核对应答和画面。没有对应证据时保留待测结论。

状态栏也能区分：编辑态显示 `Left click the mouse to manually select a co-ordinate origin`，运行态才有 `ANIMATING: mm:ss`。但这只证明界面状态，仍要用上面两条复核。

### 截图工具

用 `verify --frames` 保存四帧原图和对应的时间栏。裁剪时保留原图，注明每帧的仿真时间。

放大判读引脚时裁剪窗口要留足左边距，电平小方块容易被切掉。MCP 自带截图工具的 `region` 在部分机器上不生效，别依赖它。

---

## 6. 报告与附图

用 `scripts/make_docx.py`，JSON 驱动，改内容不用改脚本：

```bash
python scripts/make_docx.py spec.json
```

```json
{
  "documents": [{
    "out": "../report/实验一-独立键盘.docx",
    "title": "实验一  独立键盘控制实验",
    "subtitle": "单片机原理与应用",
    "footer": "姓名（手写）：____________        附图页",
    "figures": [{"file": "../report/sch_e1_crop.png",
                 "caption": "图 1  独立键盘与 LED 显示电路"}],
    "notes": ["K1~K4 接 P1.0~P1.3，低电平有效，外部 10k 上拉。"],
    "code": {"source": "../src/e1_key.c", "entry": "main",
             "heading": "附：主程序代码", "max_lines": 30}
  }]
}
```

相对路径一律相对 spec 文件所在目录解析，所以 spec 放哪都能跑。

排版已经调好：A4、上下边距 1.8cm、左右 2.2cm、正文 10.5pt（中文宋体 / 西文 Times）、图宽 16.2cm、图注 9pt、代码 8.5pt 行距 11pt（压到 11pt 才能一页放 30 行代码）。中文字体必须手动设 `w:eastAsia`，否则会回落默认字体——`_set_font()` 已经处理。

单页附图的常规构成：标题 + 图 + 图注 + 引脚说明 + 关键代码 + 手写姓名栏。一份实验一页，别塞太多。

---

## 7. 数码管画面与引脚电平不一致

**7SEG 数码管画布不跟随电平。** 引脚电平实测正确，画布恒定显示 `8`。MPX8-CA / MPX8-CC / MPX1-CC / COM-CAT-GRN 四种器件，配 P0 直连、10k/1k/220Ω 上拉、独立电阻，全部无效。同一工程里 LED、SOUNDER、示波器都正常。

记录器件型号和引脚电平，再用[双位扫描示例](examples/digital/README.md)检查段序、共阳或共阴极性、位选和消隐时序。报告中区分离线解码值和实际画面。

其余坑（`GVDVC.DLL` 崩溃、`ISIS.DLL` 崩溃、`Reports Uploading` 挡启动、控件 ID 全是 256、输入法吃按键……）全部收在 `references/pitfalls.md`，按「现象 → 真因 → 处理」组织，报错信息可以直接搜。

---

## 8. 交付

一般的作业交付物：

```
单片机实验报告-<题目>.zip
  ├─ 实验报告.docx        # 完整报告，七段结构
  ├─ 仿真附图.docx        # 原理图 + 说明，单页
  ├─ src/*.c              # 源码
  └─ proj/*.pdsprj + *.hex # 工程与固件同目录，双击可跑
```

打包前检查生成报告与回读结果。含 MCU 的工程还要确认 `PROGRAM` 指定的固件和 `.pdsprj` 在同一目录，属性仅写文件名。纯逻辑工程可省略固件。

客户只要截图文档时就不必带工程，一份 Word 更省事。

---

## 参考

- `references/pitfalls.md` —— 踩坑速查，按报错/现象索引
- `references/proteus-auto-api.md` —— `Schematic` / `DsnBuilder` / `ProteusDriver` 完整接口与引脚速查
- `scripts/circuit_kit.py` —— 高频电路接线器
- `scripts/build_examples.py` —— 四个典型实验的完整可改示例
- `scripts/make_docx.py` —— JSON 驱动的报告/附图生成
