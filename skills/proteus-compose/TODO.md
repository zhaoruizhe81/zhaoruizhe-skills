# Proteus Compose 实施清单

## 双轴独立演示与工程交付 · 已验收（12/12）

[操作手册](examples/demo/README.md) · [交付包](build/demo/delivery/delivery.zip) · [原生实测及复判](build/demo/README.md)

**待补素材**　本人讲解音轨尚未提供。[81 秒录像](build/demo/standalone/demo.mp4)为无声原片，另附[字幕](build/demo/narration/demo.srt)和[讲解稿](build/demo/narration/讲解稿.md)。

保留[双轴试验台](#dual-axis)的 13 项验收和 [24 组原始记录](build/dual/README.md)。以下任务把独立工程中试过的做法整理成可复用能力，并补齐回归测试。每项勾选前须能从仓库重建、复测并复判，原型数据与交付版实测分开存放。

### P0 · 脱离外部试验台，稳定运行并可重复操作

- [x] **D01 · 独立双轴示例。** 在 [双节点示例](examples/dual/README.md)旁增加独立版本，封装原点、限位、夹持反馈、虚拟终端和 OLED。仅用 `.pdsprj` 和两份相对路径 HEX 冷启动，在 Proteus 8.17 依次操作 K1、K5、`G`、SW1、SW2、K6。核对顺序回零、单端到位 `CO` 禁止运动、双端到位 `CC` 正反向同步、限位双轴停驱且保持夹持。
- [x] **D02 · OLED 上拉与局部刷新。** 固定时钟与输入，分别对照 4.7 kΩ 电阻和 3.3 V 数字 `PULLUP`、整屏和变化字符刷新。核对 I²C 应答、首次完整显示、符号变化和旧字符清除，用串口快照复核主从位置、误差和夹持状态。注明数字上拉仅用于仿真。
- [x] **D03 · 仿真速度诊断。** 记录启动、首帧、静止和运动各段的仿真时间增量、实际耗时、串口帧数与 I²C 字节数。分别复现时间停滞、推进缓慢和时间正常但无输出，超时时保留最后有效帧和现场截图。
- [x] **D04 · ARMCC 5 启动与快照排障。** 留存两端启动标记、PC、反汇编和构建选项。分别对照启动路径、`__aeabi_uldivmod` 调用和结构体复制与标量快照，核对首个控制周期、首帧及两端数据一致性。单次暂停所在函数不足以判定根因。
- [x] **D05 · CubeMX 与 Keil 双目标构建。** 生成主从各自的 `.ioc`、`.uvprojx`，明确生成代码与自定义启动、链接和应用文件的边界。逐端核对引脚、时钟和实际编译的源文件，换目录清洁重建并保存日志、HEX 摘要与控制器绑定关系。用重建产物复跑 D01。
- [x] **D06 · 虚拟终端输入。** 在 9600、8N1 下实测手输、右键 Paste、大小写、CR/LF/CRLF、慢速输入和残帧。每条有效命令只执行一次。分开验证人工输入等待时间与节点通信超时，输入未结束时断链仍须联停。
- [x] **D07 · 重启与输入复位。** 分测停止再运行、关闭重开、限位保持和夹持开关残留。启动前记录实际电平，提示需释放的开关，验证旧轨迹不会自启。故障解除后按恢复流程重新回零、夹紧并执行新命令。

### P1 · 自动取证、版式与交付复核

- [x] **D08 · 按状态驱动演示。** 扩展现有 [run 场景](examples/run/README.md)，按回零、`CO`、`CC`、换向和故障回报推进 D01。按仿真时间保持按键，另设实际耗时上限。每步关联输入、串口原文、OLED 原图与波形，缺少目标状态时报告首个失败步骤。
- [x] **D09 · 连续录屏与讲解素材。** 录前短测终端、OLED 和独立波形窗口能否入画，录后按事件时间抽帧核对。生成时间轴、字幕与本人讲解稿。另加的历史对照波形须标明来源和工况，缺少本人音轨时单列待补项。
- [x] **D10 · 独立布局与遮挡检查。** 对同一逻辑网表生成两种功能分区和走线，逐网核对端点、供电与位号。检查标注白底、线段、操作热区和显示区重叠，保留白框遮挡夹具的反例。在原生窗口复开并实际点击核验。
- [x] **D11 · 报告与交付包核验。** 按步骤导出带图注的实测图、完整电路图和实际参与构建的源码清单。核对 Word 与 PDF 的图文、分页和附录，解压到新目录检查工程引用、双 HEX 摘要、视频可播放性及文件清单。加入缺文件、旧固件和主从互换反例。
- [x] **D12 · FreeRTOS 双任务对照。** 保留裸机版，在相同轨迹与负载下增加控制和通信显示任务，记录优先级、队列溢出和周期抖动。对比同步峰值、均方根误差及断链至双轴停驱时延，验证显示刷新或队列积压时保护仍有效。

<a id="dual-axis"></a>
## 双轴主从同步与双端夹持 · Proteus 8.17 仿真验收（13/13）

**P0 10/10，P1 3/3。** [双轴工程](examples/dual/README.md)由专用脚本建立两套最小系统，分别绑定主、从 HEX，保留 [v2 清单](schemas/manifest.v2.schema.json) 的单 MCU 接口和[单轴记录](build/run/README.md)。运行 `python -BS scripts/review_dual.py`，从[24 组原生记录](build/dual/README.md)复算下列判据。夹持反馈与扰动由试验台输入，实物安全另验。

### 实施顺序与排障方法

先核对两轴独立驱动、编码器和双向通信，再验证联锁、回零与联动。前馈和交叉耦合各保留开关对照，超限分为恢复和持续故障两类。

1. **有疑点先联网查。** 先找器件手册、官方应用说明，再查公开工程、论文和同类问题的实测记录。记下链接、版本、接线和适用条件。位置同步参考 [Beckhoff MC_GearInPos](https://infosys.beckhoff.com/content/1033/tf55xx_tc3_mc3/22979701131.html)，速度前馈参考 [LinuxCNC PID 的 FF1](https://linuxcnc.org/docs/html/man/man9/pid.9.html)，交叉耦合参考 [Chu 等的双驱动实验](https://doi.org/10.1299/jsmec.47.939)。
2. **查完直接实现并实测。** 先跑通最小工程，核对原生网表、固件和输入响应，再接入双轴场景。每项都写明预期、判据和实测结果，附可复判的原始记录。
3. **仍未通过就做单变量对照。** 从同一初态重跑，固定固件版本、时钟、负载、轨迹和采样条件中与本次无关的项。每次只改一个因素，例如前馈增益、从轴负载或通信延迟。保留基准组、实验组、首个分歧时刻和复现命令。证据不足标记 `untested`，保留未勾选状态。

### P0 · 双轴基本功能与协同动作

- [x] **01 · 双轴电机控制。** `jog` 逐轴、同时和反向点动，另一轴占空比与方向保持独立。
- [x] **02 · 双编码器反馈。** 四路 A/B 按 90 PPR 四倍频复算，正反向、跨零及一动一停时与帧位置差不超过 1°。
- [x] **03 · 双轴顺序回零。** 主轴先置零再启动从轴。两端各自寻零超时均禁止同步。
- [x] **04 · 主从位置同步。** 按从轴位置减主轴位置再减设定偏差复算，0° 和 +12° 两组换向后稳态误差均在 ±1° 内。
- [x] **05 · 前馈补偿。** `base/feed` 仅改变速度前馈，分段测加速、匀速、换向和超调。峰值同步误差 19° 降至 5°，从轴超调增至 6°。
- [x] **06 · 双控制器通信。** 逐方向解码 115200 波特的交叉 TX/RX 网，核对 5 ms 帧、序号、应答、编码器和从轴目标。上位机命令另走 9600 波特串口。
- [x] **07 · 同步误差控制。** `brief/recover/slow/sync` 对照阈值内扰动、超 38° 报警降速、回到 22° 清除和持续越限锁定。
- [x] **08 · 双轴安全联锁。** 两端分别触发限位，较晚一轴也在 1.06 ms 内停驱，仍有滑移。故障未解除时重发命令无效。
- [x] **09 · 双端夹持控制。** 独立夹紧、到位反馈和停稳释放。单端未到位、反馈丢失和矛盾分别验证禁止启动或联锁停机。
- [x] **10 · 运动轨迹规划。** 两段串口轨迹核对目标、速度、换向和最终位置。拒绝越界目标、零速度、空段和超时残帧。

### P1 · 同步优化与异常恢复

- [x] **11 · 交叉耦合同步控制。** `load/cross` 固定前馈与扰动，仅改变耦合开关。同步峰值 32° 降至 25°，两轴相对规划轨迹的 RMS 误差增加，已检查修正方向及限幅。
- [x] **12 · 通信超时保护。** 单向静默、双向静默或坏帧均按最后有效帧超时停机。恢复后旧指令未自启，经确认、回零及重新夹紧后执行新目标。
- [x] **13 · 失步故障检测。** `track/jam/sync` 分别核对持续跟踪异常、驱动中无边沿和持续同步偏离。无边沿只判疑似堵转或断线。

**统一验收口径。** 联调前在场景中明确位置单位、同步偏差、运动速度、采样周期、误差阈值与持续时间、通信超时、联锁停驱时限和夹持到位条件。按同一仿真时间轴保存两轴编码器、PWM、方向、原点、限位、夹持反馈、报警及双向串口记录。用实测位置核对同步，用驱动波形和编码器分别判断停驱与停稳。仿真结果与实物机械安全验证分开记录。

## 关节可靠性与通用闭环 · 2026-12-31

[八组原生场景及报告](build/run/README.md)和[加固固件](examples/stm32f401/joint/reliable/README.md)与 J1–J5 基线分开。Windows 728 项通过，Mac 721 项通过，7 项真实器件库测试由 Windows 覆盖。以下勾选按列出的仿真或主机试验验收，实板另列。

- [x] **J6 · 运动中断。** 原版正反向制动后仍移动 +142°、−139°。加固版驱动前写入并回读运动标记，运动预警和无预警重启均转寻零，静止预警可恢复。
- [x] **J7 · 保持时间。** [四组预警时序与预算](references/power-loss.md)覆盖写入、忙轮询、回读、串口确认、前页忙写和截止时刻扫描。ADC 判决采用外部动作给出的时间上界。
- [x] **J8 · 恢复联锁。** LOCK、FAULT、SEEK 均拦截 R。释放限位并满足恢复条件后，U 确认再寻零。
- [x] **J9 · 编码器诊断。** 断开 AB 的原生副本验证无沿和单相。非法双跳与疑似漏脉冲另有[主机测试](examples/stm32f401/joint/reliable/host.c)。无沿也可能是堵转。
- [x] **J10 · 参数持久化。** 180 PPR 和 −5° 重启可读。主机测试覆盖参数坏页、回退和位置记录兼容性。
- [x] **J11 · 串口异常。** 超长帧不执行尾部角度，主机覆盖队列溢出、帧间隔和接收错误。
- [x] **J12 · 中断与主循环。** 主机测试覆盖共享快照、总线期间欠压与事件竞争，Windows 实测核对状态、ADC 和位置回报。
- [x] **J13 · 输入。** 指定网络自动施加按键、数字电平、串口和滑端电压，回读驱动结果。
- [x] **J14 · 观测。** [解码器](references/run-decode.md)按数字信号核对 UART、PWM、I²C、OLED 字模和显存列，另可直接断言 GPIO。
- [x] **J15 · 场景执行。** [`run`](examples/run/README.md) 实现 JSON 步骤、按仿真时间等待、超时诊断、同窗口重启、截图、报告和离线复判。现有 18 个顶层命令。
- [ ] **实板验证。** 在真实电源轨上测断电、忙写中断后的页内容和制动后轴移，用负载、电容及 ESR 实测值复核保持预算。

## STM32F401 关节伺服 · 2026-12-30（5/5）

[原交接](build/stm32f401/joint-servo/README.md)保留基线和早期故障。[原生验收](build/joint/README.md)可用 `python -B scripts/review_joint.py --pixels` 复判。Windows 684 项全过，Mac 677 项通过，7 项真实库测试由 Windows 覆盖。

- [x] **J1 · P0 · L293D 显式供电。** 按脚名与标志核对 DIL16、SO20W，保留[隐藏脚及错槽反例](tests/test_joint_power.py)。交接回调还原相同 VCD，Windows 重建后启动 SDF 一致。
- [x] **J2 · P0 · 正交反馈与闭环。** [7.5 秒实采](build/joint/motion1/capture/wave.vcd)覆盖四倍频、正反转、跨零、多圈、PID 和双向限位。独立核对 2,181 个 AB 边沿与串口，补缺相和同向再给定反例，比较积分与固定补偿。
- [x] **J3 · P0 · 24C02B 保存与软恢复。** 检查双槽、回读、WP、坏槽、STOP、预警锁定及恢复运动。[同窗口重启](build/joint/cycle1/session.json)恢复 −83°，关闭重开后空槽寻零。未验证物理掉电。
- [x] **J4 · P1 · F401 兼容性。** 固定编译选项，单独替换 USART2 初始化、命令比较及行缓存比较。保留双向串口和[动态刷新原图](build/joint/frames/view/)。
- [x] **J5 · P1 · 可复用示例与验收。** [示例工程及构建说明](examples/stm32f401/joint/README.md)、[联合复判](scripts/review_joint.py)、[反例](tests/test_review_joint.py)及技能入口已就绪。

<a id="execution-tools"></a>
## 当前 P0 · 指定网络接仪表与连续采集（2/2）

- [x] **通用仪表注入。** `instrument inject` 支持已有仪表、多台布线、局部网络、独立脚和隐藏供电。对 [72 份工程](build/wave/injection-audit.json)的 3399 个可接网络完成回读核验，1262 个未引出的单脚网均被拦截。另有 4 份 Windows 重开网表。
- [x] **连续数字信号。** `wave` 采集 VSM 原始事件、导出 VCD，复判时重新计算边沿、频率、脉宽和占空比。已测计数器、8051、F103 和 F401 共 20 路，含 29 ns 脉冲、恒定供电、串口和 I²C 第九拍。见[原始记录与复判](build/wave/README.md)。

## 首批 P0 · [通用执行能力](GOAL.md#execution-tools)

- [x] **P0.1 · 器件查询。** `search`、`device` 支持选库、分页、精确查询与歧义报告。已核对真实 [MCU 封装](build/execution-tools/catalog/device_STM32F401CC_--package_QFN50P700X700X60-49.json)、显示模型和同名电阻，区分缺库与无匹配。
- [x] **P0.2 · 已有工程解析。** `inspect`、`extract` 只读导出单张根图，保留覆盖范围与遗漏。[72 份原件](build/execution-tools/inspection-audit.json)摘要未变，29 份配套 SDF 的器件、端点与电源逐网匹配。损坏与未知结构另有反例。
- [x] **P0.3 · 原生仪表生成。** `instrument` 支持结构比较、直接写入、模板、桌面与复判。三种单仪表在已验证的 F401 基准上直接生成，另经桌面添加[双仪表](build/execution-tools/combined/instrument.report.json)，四份工程均重开核对完整网表。
- [x] **P0.4 · 原生信号采集。** `trace` 复判 21 个离散事件。`probe` 从真实 I²C 调试器读取单笔事务，按时间、字节和第九拍核验，[ACK 对照](build/execution-tools/ack/measured.json)和 [NACK 反例](build/execution-tools/replay/assert/probe.report.json)均与原图相符。缺帧、缺拍和错配另有测试。
- [x] **P0.5 · 标准化诊断。** 首批 16 个命令和新增 `wave` 共 17 个顶层命令采用版本 1 结果协议，保留旧字段和退出码。`diagnose` 可转换历史报告。[测试](tests/test_diagnostics.py)覆盖参数、无效输入、环境、证据不足及断言失败。

**5/5**　[命令与适用范围](references/execution-tools.md) · [Windows 原生证据、Mac 复判与回归](build/execution-tools/README.md)

<a id="native-f401"></a>
## STM32F401 原生联调 · [验收目标](GOAL.md#native-f401)

本轮实测见[工程、原图、录像与回归日志](build/native/README.md)。下列勾选只覆盖列明的结果。

- [x] **N1 · 器件与布线。** 区分可见和隐藏电源脚，补齐 OLED 与舵机模型属性、回读和供电诊断。两版清单支持 `layout.stubLengthGrids`。[真库测试](build/native/n1-windows-power-models-tests.log)通过 8 项，见[字段说明](references/power-models.md)。
- [x] **N2 · 原生样例。** [F401CCU6 外设工程](examples/stm32f401/native/README.md)通过原生 SDF 与 ERC。已记录 ADC、PWM、UART、按键回中和 OLED 地址无应答的[实测差异](references/f401-compatibility.md)。
- [x] **N3 · 运行复验。** [`prq.py native`](references/native.md)按仿真时间操作按键和电位器，保存电平、终端原图和限时录像。Mac 复判了五步和七步场景，[反例测试](tests/test_native.py)覆盖缺失时钟、证据错配和输出错误。
- [x] **N4 · 终端与示波器。** [仪表清单](references/instruments.md)分别生成两个工程副本，重开后全量比对 SDF。两档时基交叉复核 PA6 周期、脉宽与占空比。
- [x] **N5 · 构建与交接。** [CubeMX 和 Keil](references/toolchain.md)支持生成、重建、校验固件身份及准备仿真副本。已实编并验证交换两个目标的 HEX 会触发错配。
- [x] **N6 · 版面复核。** [分区与朝向配置](references/layout-review.md)支持标注 SVG、导线穿越、文字遮挡和仪表留白检查，区分已确认的几何问题与排版建议。

- [x] **N7 · OLED 供电与回读。** v2 清单支持 `vccRail`。3.3 V 统一使用 VCC 端子和 `VDD=VCC`，[原生 ERC](build/oled/erc.png)无同网电源名告警。兼容原生另存的无封装单件附属记录，保留索引冲突检查。
- [x] **N8 · OLED 启动显示。** 保留[旧版地址无应答](build/execution-tools/probe/probe.trace.json)。原 HEX 换供电配置显示[棋盘格](build/oled/checkerBoard.png)。新固件使用静态页缓冲，[回归](tests/test_oled.py)检查地址、命令、数据应答、八页清零、文字末列与开屏命令。见[原图和波形](examples/stm32f401/oled/README.md)。

- [x] **N9 · FreeRTOS 整数端口。** [F401CCU6 调度实验](examples/stm32f401/rtos/README.md)在 ARMCC5 下核对首次 SVC、PendSV、SysTick、双任务抢占和队列。保留启动屏蔽、宽队列、延时换算对照组，[回归](tests/test_rtos.py)逐组复判原始记录。

### 原生联调待办

- [x] **P0 · OLED 动态刷新。** 关节示例变更给定，核对[五帧首行](build/joint/README.md)与同次总线写入，覆盖连续刷新、局部改写和长行变短后的尾列清除。改写中的第 15 帧单独保留。
- [ ] **P0 · 电气与保护。** 复核[离线 ERC 的五项待判](examples/stm32f401/native/evidence/offline.erc.json)，补测按住 K1 时的 PB0 电平与 PA6 脉宽。
- [ ] **P1 · 硬浮点与其他编译器。** 定位 RVDS/ARM_CM4F 启动时的异常取指，取得跨任务 S16 哨兵的完整记录。扩展 ARM Compiler 6 与 GCC 实测。
- [ ] **P1 · 仪表。** 被动 I²C 调试器已支持单笔观测。继续验证重复 START，为逻辑分析仪和电压表增加接线清单、完整网表核对与读数复判。
- [ ] **P1 · 版面修正。** 补齐 M1、OLED1、RV1 的 SVG 符号，复核 RV1 自身走线告警，修正 M1 原生读数倒置。在保持网表一致的前提下验证自动调整方向和留白。

**STM32F401 专用适配**　[示例与命令](examples/stm32f401/README.md) · [验收记录](build/stm32f401/README.md)

- [x] 登记 12 款裸片与 3 种封装，核对引脚、未引出槽位、稳压电容、模拟供电、程序与栈边界，逐型号生成、回读、检查及出图。
- [x] 4 份代表工程在 Proteus 8.17 核对 SDF 和 ERC。CCU6 另留按键、空闲对照和闪灯共 40 帧。
- [x] 接入 Cortex-M4、RCC、GPIO、EXTI、SysTick、TIM2_CH2、USART1、ADC1 与虚拟外设。实测 HSI 16 MHz、HSE 8/25 MHz、PLL 84 MHz 和无晶振超时。
- [x] 两端各执行 12 个正例三轮和 18 个反例一轮，核对 54 对轨迹并复判。保留 F103 及 8051 回归。

**STM32 扩展（21/21）**　[目标与调研依据](GOAL.md#stm32) · [一、工程生成（8/8）](#stm32-project) · [二、离线执行（6/6）](#stm32-offline) · [三、通信与传感器（7/7）](#stm32-devices)。下列 STM32 任务独立编号，原有 51 和通用化进度保留。

目标与清单示例见 [GOAL.md](GOAL.md)。四键八灯已完成 M1 和 M2 的 2.1–2.4，见[复现步骤](examples/e1_key/README.md)与[实测记录](build/README.md)。M2 仍缺 2.5 换目录整套重放。旧脚本保留作对照。

**通用化第一阶段**　五项已完成，见[清单与场景 v2](references/manifest-v2.md)和[三例验收](build/general/README.md)。M3 仍有 3.3–3.5 待做。

**常用数字外设**　第二阶段已完成，见[字段与模型范围](references/digital-peripherals.md)、[三份示例](examples/digital/README.md)和[跨平台验收](build/digital/README.md)。

**离线固件测试**　[8051 三项 P0](#firmware)已完成。`prq.py simulate` 支持更换 HEX、施加 JSON 按键、核对数字信号和无引擎复判。[双端验收](build/m4a/README.md)覆盖四键八灯。Proteus 工程内的按键复测仍列在 M4b。

**离线工具已验收**　[离线 ERC 与 SVG](#offline)已在四键八灯样例上通过跨平台复核，见[验收记录](build/offline/README.md)和[开源源码索引](references/offline-erc-svg.md)。M2 的桌面验收条件保持不变。

## 里程碑与依赖

| 优先级 | 里程碑 | 前置条件 | 退出条件 |
| --- | --- | --- | --- |
| P0 | M1 生成与回读 | 1.1、1.2 可并行 | 原版和改版均回读通过，只有预期的八处阻值变化，失败不会发布旧文件 |
| P0 | M2 独立复验 | M1 的已发布样例 | 新路径打开、原生网表、ERC、编辑重开、固件执行各有证据 |
| P1 | M3 通用声明 | 公共模型在 M1 固定后可开始，发布前完成 M2 | 六个案例复用同一入口，按案例列明通过范围 |
| P0 | M4a 离线固件验收 | M1 清单、两份已编译的 HEX、M2 的上电对照帧 | 按键输入有证据，时序可判定，能复测正反例，无需桌面 |
| P1 | M4b Proteus 功能验收 | M2 可重复启动，复用 M4a 的场景和判据 | 工程副本中的输入、端口响应、反例及复测有独立记录 |

## M1 · 清单生成可编辑工程

### 先固定一份可独立核对的样例

- [x] **1.1 建立基准。** 在 `examples/e1_key/` 放入 [目标清单](GOAL.md)、可重编译的最小自检源码、测试 HEX 和构建说明。对照 [原实验](scripts/build_examples.py#L49) 与 [接线函数](scripts/circuit_kit.py#L90) 手工列出预期，测试期望值不得调用待测展开器生成。自检程序与正式按键程序分开标识。
- [x] **1.2 定义清单契约。** 用 `schemas/manifest.v1.schema.json` 维护结构和取值，用 `references/manifest.md` 解释单位、路径基准、资源冲突及版本策略。先开放 `mcu`、`keys`、`led_bar`，实现后再开放其他字段。准备未知版本、重复 JSON 键、拼错字段、负阻值、端口越界和重复模块 ID 的失败样例。
- [x] **1.3 提供无库检查。** 在根目录提供 `prq.py` 作为未安装时的入口，业务逻辑放 `proteus_compose/`。`python prq.py validate examples/e1_key/manifest.json --syntax-only` 在无 `.LIB`、无 `win32`、无 HEX 的 Mac 上通过。把灯组 `count` 改成 9 后应返回 `1`，指出 `/modules/1/count` 使 P3.8 越界。静态阶段不导入 Proteus 驱动。此项可在 1.1 的固件准备好之前独立验收。

**1.1 的核对表**（供编写独立测试使用，省略电源符号的自动位号）

| 对象 | 逐项检查 |
| --- | --- |
| U1、Y1、C1、C2 | AT89C51，`CLOCK=12000000`，`PROGRAM=e1_key.hex`。XTAL1/2 分接 12 MHz 晶振两端及各自的 22 pF 电容，电容另一端接地，RST 接地，EA 接 VCC |
| K1–K4、R9–R12 | 对每个 `i=0..3`，`P1.i` 与第 `i+1` 个按键的 1 脚及 `R(9+i).1` 同网。按键 2 脚接地，电阻 2 脚接 VCC，阻值 10 kΩ |
| LED1–LED8、R1–R8 | 对每个 `i=0..7`，`P3.i` 直连第 `i+1` 个绿灯的 K，A 接同序号电阻的 1 脚，2 脚接 VCC。原版 220 Ω，改版 330 Ω |

### 把清单变成可检查的接线表

- [x] **1.4 展开模块。** 每次构建使用独立的位号分配器。把器件、属性、端点、供电和布局提示写入统一模型，保留模块 ID 与 JSON 路径。明确 R1–R8 和 R9–R12 的分配规则。连续构建两次及交换两个模块的书写顺序，预期位号与电气连接保持一致。复用或提取 `circuit_kit` 的接线规则，避免长期维护两套实现。
- [x] **1.5 在调用 `connect()` 前检查冲突。** 检出重复位号、两个独占模块抢占同一 IO、同一端点同时接电源和地。允许显式多端同网。用三端按键网络做正例，意外短接相邻键做反例。[底层连接函数](vendor/proteus-auto/core/schematic.py#L93) 会自动合并共享引脚的网络，合并后很难还原冲突来源。
- [x] **1.6 接入真实器件库。** 记录实际加载的 `core`、`PROTEUS_HOME`、库及模板路径。分别检测库目录、模板、GUI 和 Keil 的可用性。端点只在首个点分隔，保留 `P1.0`。精确名优先，别名或前缀须唯一，歧义列候选。完整 `validate` 检查器件、引脚、受支持属性及固件路径。缺 HEX 应阻断生成，缺 Keil 不影响使用已有 HEX。
- [x] **1.7 约定报告与退出码。** 每次运行记录 `runId`、工具版本、输入摘要、检查项、状态、原因、证据路径及产物摘要。建议 `0` 为必检通过，`1` 为清单或检查失败，`2` 为环境或执行异常，`3` 为必检证据不足。混合结果按 `2 → 1 → 3 → 0` 取退出码，同时保留各项结论。用缺库、坏清单和待人工判读三例验证。

### 生成、回读、发布

- [x] **1.8 实现 `compose`。** 从已校验模型构造全新的 `Schematic`，全部接线完成后布线一次，生成预览和原生工程。按清单目录解析 HEX，复制到暂存区，`PROGRAM` 只写裸文件名。校验会写入 DSN 的属性可无损编码，防止 [Latin-1 替换](vendor/proteus-auto/core/dsn_builder.py#L694) 将文件名写成问号。保留含空格路径、不可编码名和布线失败的回归样例。
- [x] **1.9 回读本轮工程。** 先核对 ZIP 完整性及 `ROOT.DSN`、`ROOT.CDB`，再让新实例解析根图。对照规范化模型双向比较器件、关键属性、连接集合与 HEX 摘要。测试另用 1.1 的独立预期校验结果。补齐现有[单向差异检查](vendor/proteus-auto/core/project_inspector.py#L927)，用交换两条 IO、多接一个空闲脚到电源、移除一只电容三个工程验证定位。通过重新生成构造反例，禁止直接替换 DSN 字符串。
- [x] **1.9a 识别回读不完整。** 针对[器件扫描异常](vendor/proteus-auto/core/project_inspector.py#L350)和[未知图元提前结束](vendor/proteus-auto/core/project_inspector.py#L490)注入测试，报告位号或解析停止位置。覆盖不全时，即使 `issues=[]` 也要阻止发布。诊断图只写入本轮目录，检查源目录没有新增或覆盖文件。
- [x] **1.10 隔离发布。** 使用独立运行目录，检查全部通过才发布一组产物。重名默认报错，显式覆盖须可回滚。若摘要显示工程已被手改，保留现场，比较可读字段，另存新版本。模拟已有同名成功结果后再触发布线或回读失败，旧文件摘要保持不变，失败报告中本轮发布列表为空。两次并发写同一目标只能有一个发布者。
- [x] **1.11 验收 M1。** 在两个干净目录分别构建 220 Ω 与 330 Ω 版本，保存规范化差异、回读差异和预览。核对表中 28 个非电源符号器件均存在，只有 R1–R8 的 `VALUE` 改变，固件摘要相同。重复构建原版，排除时间戳、运行目录和自动网名引起的无关差异。目检位号、极性和连线交点。

## M2 · 在 Proteus 中验证交付副本

- [x] **2.1 分离验证与重建。** `verify` 接收已生成工程和期望清单，复制工程及同目录 HEX 到新路径，打开前核对摘要。将 [驱动](vendor/proteus-auto/core/driver.py#L99) 中打开既有工程的部分与构建分离。旧 `build_and_verify()` 会重建工程、清理同名输出并保存，不能直接用于成品验收。测试将生成函数替换为一调用就失败的桩，验证路径仍应可执行。
- [x] **2.2 验证原生网表。** 在空目录导出本轮 SDF，核对工程标识和生成时间，保存原件。逐网记录端点差集，单列隐藏电源脚、全局电源端子、单端网络和未解析项。用同名错线工程和上一次的正确 SDF 测试，旧证据不得被接受。[现有比对](vendor/proteus-auto/core/sdf_verifier.py#L264)只覆盖位号和网络，器件型号与关键属性另从工程回读。
- [x] **2.2a 单独判读 ERC。** [现有驱动](vendor/proteus-auto/core/driver.py#L322)默认错误数为零。新增三个样例覆盖明确零错、明确有错和未读到结果，保存原文或截图。缺失对话框、未知语言或超时不得落为零错。只操作本轮进程的已知窗口，遇到未知弹窗先记录并停止自动操作。
- [x] **2.3 验证可编辑性。** 在 Windows 桌面打开副本，把 R1 从 220 Ω 改成 470 Ω，另存、关闭并重开。保存属性截图与新网表，确认仅 R1 改变。另做一次固件缺失测试，验证前后原始工程和 HEX 摘要保持一致。
- [x] **2.4 确认程序执行。** 最小自检固件输出已知 P3 序列，取得多个时刻的引脚记录。用输出恒定的对照固件重复，必须能区分两者。记录采样依据、仿真时间和固件摘要。留存原始帧，[经过调色裁切的图片](vendor/proteus-auto/core/driver.py#L398)仅用于展示，来源不明的剪贴板图片不得作为证据。详见[实测陷阱](references/pitfalls.md#L64)。
- [ ] **2.5 验收 M2。** 换目录重放 2.1–2.4。保存可重建输入、生成结果、独立验证报告和证据索引。明确哪份 HEX 受测。写出 `SKILL.md` 的最短执行路径，保留旧命令与版本限制，未测按键功能在报告中标记 `untested`。

## M3 · 从固定实验扩展到通用电路

第一阶段交付以下五项。

- [x] **清单 v2。** [器件和网络](schemas/manifest.v2.schema.json)与模块混用，纯逻辑工程可省略 MCU。
- [x] **MCU 配置。** [AT89C51 DIP40](profiles/at89c51.json)统一端口、封装脚号及复用名，支持更换位号与端口。
- [x] **网络、引脚和事件。** [端点映射](proteus_compose/signals.py)与[场景 v2](schemas/scenario.v2.schema.json)支持同网断言、同刻多端口输入及冲突检查。
- [x] **引擎解耦。** [采集接口](proteus_compose/engine.py)独立于场景和判定，已验证 uCsim、测试替身与无引擎复判。
- [x] **兼容与回归。** [旧版 16 例](build/general/v1/summary.json)、[旧波形复判](build/general/replay-v1/simulate.report.json)、三份原生工程和换脚双端测试均已核对。

第二阶段已通过以下验收。

- [x] **按钮与 LED。** 复用模块或命名网络，按有效极性检查按下、释放和亮灭，支持和原始信号断言混用。
- [x] **矩阵键盘。** 以行扫描驱动列输入，复判时检查列线和锁存记录。[逐键实测](build/digital/mac/all-keys/simulate.report.json)覆盖 0–F 和松键消隐，另有多键冲突、鬼键及证据缺失测试。
- [x] **七段显示。** 静态单字与动态位选，核对字符、小数点、消隐、位选重叠和刷新率。
- [x] **PWM 与蜂鸣器。** 逐周期测量有效脉宽、频率和占空比，区分有源使能与无源振荡，结论限于数字信号。
- [x] **跨平台与兼容性。** 三个工程经原生 SDF、ERC 核对。两端各四组正例、三组反例及复判结果一致，v1 与第一阶段 v2 的历史轨迹仍可复判。

M3 旧实验迁移按原计划单列，新外设样例未替代原题验收。

- [x] **3.1 接受元器件级声明。** 支持 `components`、`nets`、`power_pins`、`ground_pins` 和可选 `mcu`。显式网络可引用尚未占用的端点。[74LS160 计数器](examples/counter/manifest.json)无固件，使用 `CLOCK` 和 `74LS10` 的 A 单元。回读和 SDF 区分单元，同一位号多次声明会报错。
- [x] **3.2 支持混合与几何约束。** [四键八灯加 P2.0 支路](examples/e1_key/mixed.json)保留原有 46 组网络在旧端点上的连接。D1 与 R13 横向相隔 11 格，R13 旋转 90°。碰撞和非法旋转按器件定位。
- [ ] **3.3 迁移其余三个实验。** `e2_matrix` 查行列映射、K0–KF 编号和共阳段选，`e3_scan` 查 P0 段序与 P2 位序，`e4_stopwatch` 查两组独立数码管及 P3.7。逐例对照原始脚本、实际器件库及独立预期。数码管的显示效果另行取证。
- [ ] **3.4 统一入口。** 新 CLI 与 MCP 适配同一服务。保留旧 `proteus_build_circuit` 的生成加验证语义，显式处理 `tag/out_dir/sim_seconds`。[旧处理器](vendor/proteus-auto/mcp_server.py#L171) 未转发 `at`，还会跳过少于两个端点的网络。为两项补回归测试，比较两个入口的规范化输出和错误路径。
- [ ] **3.5 验收 M3。** 为四个实验、计数器和混合电路分别登记环境、清单、生成、回读、SDF、ERC、运行及功能状态。六例生成和回读均通过，M2 样例保持通过，其余未测项如实标注。将支持范围与字段说明同步至 Skill，按工程提供可复跑示例。

<a id="firmware"></a>
## M4a · 离线验收 8051 固件（P0，已完成）

范围限定为[四键八灯](examples/e1_key/manifest.json)、AT89C51 经典 12T、12 MHz、Timer 0 模式 1、P1 输入和 P3 数字输出。详见[候选引擎](references/offline-8051.md#engines)、[场景接口](references/offline-8051.md#contract)和[逐项验收表](references/offline-8051.md#cases)。

### P0 · 执行指定 HEX

- [x] **F0 验证执行引擎。** [独立脚本](scripts/f0_probe.py)在 Mac 和 Windows 上各冷启动三次，uCsim 0.9.12 的四份正式波形跨平台一致。校准 10 µs 脉冲与 Timer 0，分别确认 K2 外部输入、引脚、锁存、CPU 读取和 P3 反向序列。无输入对照通过，恒定固件按预期失败。与[既有四帧](build/README.md#上电采样)只核对可见状态。保留 [Windows 原版失败、补丁及两端成功记录](build/f0/README.md)。
- [x] **F1 核对受测文件与运行范围。** 构建与离线执行共用 [Intel HEX 装载器](proteus_compose/ihex.py)。[格式测试](tests/test_ihex.py)覆盖乱序、校验和、复位入口、扩展地址、4 KiB 边界、重叠、EOF 与记录类型。[执行前检查](proteus_compose/mcs51.py)定位未装载的跳转、截断指令和模型限制。双端实测[乱序且有地址空洞的第三份固件](tests/fixtures/sparse.hex)，全片回读匹配。
- [x] **F2 固定执行条件。** [执行入口](scripts/run_8051.py)每例先校准端口读改写、Timer 0、重复写和短脉冲，再冷启动受测 HEX。记录版本、频率、周期、停止时刻和原因。主机超时仅中止进程。[四组双端结果](build/f2/README.md)区分执行通过、自检失败与采样不足。[反例](tests/test_firmware.py)覆盖引擎中断、提前停止、漏采和回读差异。

### P0 · 施加按键输入

- [x] **I1 定义独立的 `scenario.json`。** [场景 v1](schemas/scenario.v1.schema.json)与清单分离。[解析器](proteus_compose/scenario.py)按模块 ID 和位序解析键名、方向与极性。可选同版电气快照复核物理端点。[回归](tests/test_scenario.py)覆盖未知键、冲突动作、超时、错版快照与接线错误。
- [x] **I2 观察输入生效。** [输入与采样](proteus_compose/simulation.py)按仿真时间合并同刻动作，保留未操作位。用 P1 外部驱动、引脚、锁存和波形共同核对输入。示例固件另记 CPU 读取。覆盖按下、松开、长按、同时按两键、组合转单键、短脉冲和抖动。缺少引脚证据时相应功能记 `untested`。

### P0 · 采集与判定信号

- [x] **A1 建立可复判的轨迹。** `trace.jsonl` 记录初值、变化、时间精度及覆盖终点。[判定器](proteus_compose/assertions.py)核对首响应、连续序列、间隔、保持与完整周期，记录首次偏差和差异位。[手写轨迹测试](tests/test_assertions.py)覆盖容差边界、同值写、额外跳变、错序、缺边沿、截断与未知电平。
- [x] **A2 验收四键八灯。** [独立编写的场景](examples/e1_key/scenarios)覆盖[验收表](references/offline-8051.md#cases)。恒定输出、错误方向和错误定时均在预期位置失败。屏蔽输入、截断采样和未知电平均待验。见[验收脚本](scripts/accept_simulate.py)。
- [x] **A3 发布与复验。** [公开命令](examples/e1_key/README.md#simulate)支持 `--replay`。Mac、Windows 各三轮，96 次冷启动的场景、固件、模型、归一化波形和判定逐组一致。96 次复判结论一致。[验收记录](build/m4a/README.md)保留命令、退出码和原始波形。两端全量回归及无引擎命令加载通过，Mac 跳过一项真库测试。

## M4b · 在 Proteus 工程中独立复验（P1）

- [ ] **4.1 先证明能控、能测。** 选 K1 和 P3 做实验，复位状态后记录按下、释放时 P1.0 的真实变化，并在同一仿真时间轴上采集 P3。先验证采样频率、时间误差与漏采情况，再决定采用仪器、引脚记录或人工复核。未观察到输入时不得把超时归咎于固件。
- [ ] **4.2 复用场景，重新取证。** 4.1 可重复后，在工程副本中施加与离线测试相同的动作，按原生采样精度记录实际时间窗。K1 后观察 `FE → FD → FB → F7`，再按 K2 验证反向切换。加入松开后不重复触发、完全不按键、错误方向、恒定输出四个对照。原生采样覆盖不足的断言保留待验。
- [ ] **4.3 验收 M4b。** 从独立初始状态连续重放三次，保存原始采样、动作时刻、期望与实际序列、首次偏差位置。正确固件三次均通过，错误固件三次均被识别，丢失采样或输入未生效记待验。离线与原生结论有分歧时并列保留信号和时间依据。再扩到原生 K3/K4 和秒表。

<a id="offline"></a>
## 已验收 · 离线 ERC 与 SVG

v1 四键八灯和 [v2 三例](build/general/README.md)均可使用快照。`snapshot` 可独立运行，`compose --snapshots` 可选附带快照。保留 `.resolved.json` 和 `.preview.png`。见[用法](examples/e1_key/README.md#offline)、[复验结果](build/offline/review/results.json)和[原生证据](build/offline/README.md)。

### 共用数据与复验

- [x] **S1 固定版本和来源。** [快照](proteus_compose/snapshots.py)记录版本、清单和器件库摘要。用器件、单元、引脚和网络标识关联清单路径，避开临时目录和时间戳。电气数据在展开后取，几何数据在最终布线后取。两项可独立运行。
- [x] **S2 验证无库复用。** 从 Windows 导出 220 Ω、330 Ω 和重复构建版，在无库 Mac 复跑。两次原版的规范化结果相同。覆盖[混版、过期摘要和缺字段](tests/test_snapshots.py)。

### 方向 E · 离线电气规则检查

- [x] **E1 保留完整网络。** `.electrical.json` 包含单端网、隐藏电源、供电别名、引脚类型、用途及来源。按两版实测 SDF 核对 28 个器件、46 个归一化网络，区分 22 个闲置脚和必接脚漏接。
- [x] **E2 检查确定性错误。** [规则](proteus_compose/erc.py)检查输出争用、短接、必需输入悬空。双向、三态、开漏及未知电源方向有独立[对照测试](tests/test_erc.py)。
- [x] **E3 增加 51 单片机规则。** 核对晶振、电容、RST、EA、按键偏置、LED 极性和串联限流路径。覆盖 C2 两脚误接、P0 缺上拉、P1 内部上拉、LED 反接和电阻被旁路。
- [x] **E4 估算负载。** 按[手册与模型](references/offline-erc-svg.md#example)检查 LED、单脚、端口组和全芯片稳态灌电流。比较单灯和八灯工况，缺参数时对应规则记 `untested`，估算超限告警。
- [x] **E5 验收诊断。** `.erc.json` 保存编号、严重性、位号、端点、路径、依据及建议。豁免需理由，指纹变化后失效。两版离线结果和原生证据分开保存，见[差异说明](build/offline/README.md)。

### 方向 R · SVG 原理图渲染

- [x] **R1 导出最终场景。** `.scene.json` 保存[实际引脚坐标和布线](vendor/proteus-auto/core/models.py#L63)、方向、边界、型号与属性。符号和标签在渲染时生成。独立折线与结点沿用布线结果。
- [x] **R2 画全四键八灯。** [标准符号](proteus_compose/svg.py)覆盖 MCU、晶振、电容、按键、电阻、LED、电源和地。依据变换后的引脚确定方向和极性。未知符号显式标记。
- [x] **R3 检查文字和走线。** 按估算字形边界避让。覆盖长中文、密集引脚、裁切、T 形分支、两种十字交点、断开的折线、零长线段和无效坐标，见[测试](tests/test_svg.py)。
- [x] **R4 验收图纸。** 对照 Proteus 样例原图复核器件与走线。两版 SVG 仅 R1–R8 阻值文字不同，几何相同。未将 SVG 的标签坐标写回 DSN。
- [x] **E + R 联合验收。** C2 容量错误标到对应引脚。移除诊断层后底图保持一致，跨版叠加报错。CLI 输出 SVG，其他格式、主题和更多器件另排。

<a id="stm32"></a>
## STM32 扩展 · 实施与验收

首批 STM32F103C8T6 裸片与 Blue Pill 已通过 Windows 上的 Proteus 8.17.37159 原生验收。见[五份工程和固件](build/stm32/stm32-examples.zip)、[重建方法](examples/stm32/README.md)和[验收报告](build/stm32/README.md)。

第二、三阶段沿用第一阶段的固件，并加入真实 HAL 和五组外设程序。参阅[运行与复判指南](references/stm32-offline.md)、[外设用例](examples/stm32/lab/README.md)和[双端验收记录](build/stm32-offline/README.md)。

<a id="stm32-project"></a>
### 第一阶段 · STM32 工程生成（8/8）

- [x] **STM1.1 多封装引脚解析与校验。** [扫描器](vendor/proteus-auto/core/lib_scanner.py)按 `PACKAGE` 选择 `*PINOUT`，支持带引号和无引号的脚名、`*` 未引出脚及 `24/36/48` 等同名多脚。通过[封装与缓存测试](tests/test_stm32_packages.py)和[符号回读测试](tests/test_stm32_symbol.py)。真库核对 LQFP48 全部 48 个位置，禁止使用 PC0、PD2 等未引出脚及不存在的封装。
- [x] **STM1.2 STM32F103C8T6 芯片配置。** [芯片配置](profiles/stm32f103c8t6.json)登记 Cortex-M3、64 KiB Flash、20 KiB SRAM、GPIO 和复用功能。PA0、`PA0-WKUP`、10 脚指向同一端点，重复占用和越界编号报错。旧 AT89C51 DIP40 继续通过回归。
- [x] **STM1.3 Blue Pill 开发板配置。** [板级配置](profiles/bluepill.json)登记排针、PC13 低有效 LED、启动、板载晶振和供电。`BLUEPILL` 使用板级模型，另接 VBAT 和清单中的外设，区分符号脚号与排针位置。外接 D1 用于观测，板载 LED 未单独目测。
- [x] **STM1.4 3.3 V 多电源网络。** 清单、展开、快照、SVG、回读、SDF 和离线 ERC 保持 3.3 V、5 V 与地独立。核对 `VDD/VSS`、`VDDA/VSSA`、`VBAT`，覆盖电源误并、漏接、非耐压脚接 5 V 的[反例](tests/test_stm32_erc.py)。旧版 5 V 快照仍可复核。
- [x] **STM1.5 STM32 最小系统自动生成。** [最小系统](proteus_compose/stm32.py)补齐供电、去耦、启动偏置、复位及可选晶振，保留 SWD。验证 HSI 与 HSE 启动、`OSC` 和 `CLOCK_SCALE`，检查启动悬空、缺件与调试口冲突。
- [x] **STM1.6 ARM HEX、ELF、AXF 固件支持。** [ARM 装载器](proteus_compose/arm_image.py)校验扩展地址、架构和装载段、Flash、栈顶和 Thumb 复位入口。两个 HSI 程序逐一核对[三种格式和 Keil Flash 摘要](examples/stm32/firmware/README.md)，HSE 使用 AXF。覆盖错架构、越界、截断和缺文件。`PROGRAM` 只写同目录文件名。参考 [Labcenter 固件格式说明](https://www.labcenter.com/compilers/)。
- [x] **STM1.7 Proteus 原生生成、回读、SDF、ERC。** 五份成品副本均通过严格回读、原生 SDF 逐网比对和 ERC，原件摘要不变。保留原生 ERC 原图。[真库反例](tests/test_stm32_integration.py)将 PA0 换为 PA1，回读报告能指出两个端点。
- [x] **STM1.8 LED 与独立按键真实运行。** [七组运行记录](build/stm32/review.json)共 104 帧。两个目标均有按下、保持、松开和无输入对照，PA0、PC13 与外接 D1 同屏。三组闪灯各记录至少五个周期。人工标定位置、读取仿真时间，脚本操作按键并复核电平。见[原图拼接](build/stm32/evidence.png)。

**阶段交付**　每个目标保留清单、固件源码与构建命令、实测固件、可编辑工程、预览、回读差异、SDF、ERC 和运行记录。按目标与格式列通过范围，板级样例不能代替裸片验收。

<a id="stm32-offline"></a>
### 第二阶段 · STM32 离线执行（6/6）

- [x] **STM2.1 Renode 技术验证。** 在 Mac 和 Windows 上分别对[上游 F103 平台](https://github.com/renode/renode/blob/v1.17.1/platforms/cpus/stm32f103.repl)与 [F103x8 候选方案](https://github.com/renode/renode/pull/1125)运行三份固件，每组冷启动三轮。[原始记录与版本摘要](build/stm32-offline/renode/README.md)显示，8 MHz 程序设定的 250 ms 翻转间隔实际约 27.78 ms，TIM2 也未跟随分频。正式后端采用 Unicorn 2.1.4 和仓库内的 F103 时钟、寄存器与外设模型。
- [x] **STM2.2 ARM 固件加载与启动检查。** [执行器](proteus_compose/arm_backend.py)复用 ARM 装载结果，核对 64 KiB Flash、20 KiB SRAM、复位向量、初始 SP、PC 和起止证据。覆盖[错误入口和异常停机](tests/test_arm_execution.py)、缺采样、损坏轨迹与 RAM 写入不全。
- [x] **STM2.3 GPIO 输入激励与输出采样。** 记录方向、外部驱动、锁存和输入值。核对按下、释放、未按、[同刻 PA0、PA12、PB15](examples/stm32/scenarios/multiple.json)及 16 位掩码。未证实的输入保留待验。五份工程均已绑定电气快照重跑。
- [x] **STM2.4 HAL 初始化与时钟验证。** [Keil HAL 固件](examples/stm32/hal/README.md)通过 HSI 与 HSE + PLL 启动、RCC 就绪和切换、总线分频及 RAM 标记核对。同一固件的外部时钟减半，实测 PWM 频率随之减半。缺失晶振时读到 HAL 超时码。
- [x] **STM2.5 SysTick、EXTI、TIM、PWM。** [独立判定](proteus_compose/arm_review.py)核对 SysTick、EXTI0 下降沿及 PB0 响应、TIM2 溢出和 CH2 PWM1。按实际时钟树、PSC、ARR、CCR 计算周期和占空比。错边沿、错分频、错占空比均定位到目标断言。轨迹分辨率 1 µs。
- [x] **STM2.6 复用六类数字外设断言。** [STM32 数字场景](examples/stm32/lab/digital.json)沿用按键、LED、矩阵键盘、七段数码管、PWM 和蜂鸣器的[既有判据](references/digital-peripherals.md)。六类均有正反例，缺矩阵列采样时标为待验。历史 8051 v1、v2 及 16 键轨迹复判通过。

**阶段交付**　[双端报告](build/stm32-offline/README.md)列出模型能力、时钟对照、原始轨迹和首次偏差。原生和离线状态独立。运行方法见[离线执行指南](references/stm32-offline.md)。

<a id="stm32-devices"></a>
### 第三阶段 · 常用通信与传感器（7/7）

- [x] **STM3.1 UART 串口收发与协议断言。** [USART1 9600 8N1](examples/stm32/lab/bus.json)按时刻注入 RX，核对 TX/RX 顺序、应答、超时和 RAM。覆盖错字节、接收错误、漏帧和迟到应答。
- [x] **STM3.2 I²C、SPI 总线。** [软件总线](proteus_compose/arm_bus.py)记录双向事务，检查地址、方向、起止、重复起始、ACK/NACK、片选、模式和位序。错误地址和错误模式均被检出。另换从机数据并检查程序读数。
- [x] **STM3.3 OLED SSD1306。** [I²C 示例](examples/stm32/lab/displays.json)从初始化、寻址和显存写入重建 8×8 像素，与独立图案对照。错误页、列均能定位。未覆盖 SPI 接屏。
- [x] **STM3.4 LCD1602。** 四位模式采集 RS、E、D4–D7，复核初始化、时序、光标及两行文本。[显示回归](tests/test_arm_display.py)包含半字节互换和缺少使能脉冲。未覆盖八位模式。
- [x] **STM3.5 DS18B20、DHT11。** [协议与 RAM 断言](examples/stm32/lab/sensors.json)核对复位应答、转换、位宽、CRC 和校验和。各测缺席、超时、坏校验，同时检查固件错误处理。
- [x] **STM3.6 ADC 电压输入。** 按通道、参考电压、12 位量化和采样窗口检查零点、中点、近满量程与阶跃。[负例](tests/test_arm_sensors.py)覆盖通道错误、参考电压不符和缺采样。未测实物噪声与精度。
- [x] **STM3.7 舵机、步进电机、直流电机驱动。** [三组控制信号](examples/stm32/lab/motors.json)实测脉宽、STEP/DIR、PWM 频率和占空比，覆盖反向、少脉冲、错误脉宽。实际转角、转速、转矩及负载电流未测。

**阶段交付**　[五组程序和场景](examples/stm32/lab/README.md)附源码和 Keil 实编 HEX。两阶段共 17 个正例、33 个反例，正例每端三轮。[Mac](build/stm32-offline/mac/results.json) 和 [Windows](build/stm32-offline/windows/results.json) 各 84 组记录逐一复判，轨迹逐字节相同。

## 独立扩展任务

| 启动条件 | 工作与验收 |
| --- | --- |
| M1 后需要从源码交付 | 接入 Keil C51 → BL51 → OH51，在隔离的源码目录编译，保留相对头文件和无扩展名的链接产物。删除旧 HEX 后故意引入编译错误，确认未发布旧固件。见 [编译约定](references/pitfalls.md#L242) |
| M2 后需要从 Mac 调度 | 先提供 `doctor`、`search`、`inspect`，区分库、模板、桌面与编译环境。再让 Windows 执行相同 CLI，单桌面串行仿真，用摘要核对往返文件和失败重试 |
| M2 后需要作业报告 | 将本轮证据映射到 [现有 Word 脚本](scripts/make_docx.py#L124) 的输入。禁止把预览当仿真图，检查图注、固件版本和未验项。新目录解包复跑一次 |
| M3 后出现重复需求 | LCD 与传感器见 [STM32 第三阶段](#stm32-devices)。其他 MCU、独立 `preview` 或只读 `diagnose` 按案例评估。新增 `extract` 前先量化可还原字段与丢失对象，禁止把初步提取结果用于覆盖原件 |

## 验证记录与交接

现有基线命令从仓库根目录运行。Windows 先按 [AGENTS.md](AGENTS.md) 设置 `PROTEUS_HOME`。按变更范围只选相关脚本，三个 `test_*.py` 的断言都在 `main()`，均需真实库。

```powershell
python scripts/build_examples.py --only e1_key --out build/baseline
python vendor/proteus-auto/tests/test_lib_scanner.py
python vendor/proteus-auto/tests/test_autorouter.py
python vendor/proteus-auto/tests/test_project_inspector.py
```

后续测试分为无库静态检查、离线固件仿真、真实库生成、Windows 桌面复验四组。勾选任务时附上环境版本、输入样例、实际命令、退出码和证据路径。开发者核对模型与负例，复验者用已发布文件独立验证，人工编辑与视觉判断单列。样例或工具版本变化后只复跑受影响的检查。
