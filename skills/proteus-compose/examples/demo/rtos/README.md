# D12 双轴 FreeRTOS 对照

两端共用 [App](../firmware/App) 的 `node.c`、`control.h`、`node.h`、`oled.c` 和 `link.sct`，保留节点间 115200 8N1 的 20 字节帧及终端 9600 8N1。`DEMO_RTOS=1` 排除裸机 `main`、SysTick 配置和前台休眠。独立的 [start.s](start.s) 把 SVC、PendSV 和 SysTick 交给内核，EXTI9_5、USART1、USART2 仍进入 App。裸机使用原来的 `App/start.s`。

## 构建与采集

从仓库根目录执行。下列两组分别使用新的输出路径。裸机对照使用同次迁入的 App 编译产物。建议在 Windows 短路径运行。

```powershell
$env:ARMCC_BIN = 'E:/Tools/Keil_v5/ARM/ARMCC/bin'
python -BS scripts/demo_rtos.py build -o out/d12-normal
python -BS scripts/demo_rtos.py build --stress -o out/d12-stress
```

`build.json` 保存编译选项、输入及两份 HEX 摘要。`compile.log` 保存编译器版本和命令。核对 `Master.map`、`Slave.map` 的向量及栈布局，分别绑定 `Master.hex` 到 U1、`Slave.hex` 到 U2。分发固件时附上生成的 `FreeRTOS-LICENSE.md`。保留每组使用的工程、场景、固件、原始回调和完整 `wave.vcd`。

三组均用同一份[带负载的场景](../cases/load.json)和同一测量板冷启动，固定 16 MHz HSI、输入、负载和采集窗口。`M90,240;-60,220` 后另有未回车的 `M4`，断链期间仍须停驱。MUTE1 在两端均有驱动时拉高，一直保持到记录结束。建议断链后至少采 450 ms，以覆盖锁定及下一行诊断。调整时间时三组一起调整。

| 通道后缀 1、2 对应 U1、U2 | 引脚 | 用途 |
| --- | --- | --- |
| `CTRL`、`CONSOLE` | PA0、PA2 | 每次 `tick()` 入口翻转，终端启动行和统计 |
| `TX`、`A`、`B` | PB6、PA8、PA9 | 节点帧和正交位置 |
| `FWD`、`REV`、`STOP` | PB0、PB1、PA15 | 方向输入双低、联锁输出 |
| `DRAG` | PA7 | 负载输入 |
| `RX1`、`MUTE1` | U1 PA3、PA4 | 终端命令和主端静默 |
| `CLAMP`、`BRAKE` | PB9、PB12 | 有记录时额外检查夹持保持和无额外制动 |
| `SCL`、`SDA` | U1 PB13、PB14 | 可选，统计已应答并有 STOP 的 OLED 数据写入 |

## 调度与观测

两个应用任务各使用 512 个 32 位栈字，空闲任务 192 字。任务栈、队列和控制块均静态分配。链接文件为 MSP 单独预留 `0x2000F000` 至 `0x20010000` 的 4 KiB。开启二级栈检查和断言，异常路径清 PB0/PB1、拉高 PA15，保留夹持。外设 ISR 不调用内核 API。

控制任务优先级 2，调度器启动后才 `node_init()` 并使能外设中断。每 1 tick 用 `xTaskDelayUntil` 定期执行原 `tick()`，包括节点收发、终端命令、联锁和控制。之后以零等待投递 4 字节刷新序号。深度 4 的队列满时只丢刷新请求，控制不等显示。通信显示任务优先级 1，发送启动标记，合并积压请求并调用 `node_foreground()` 读取最新快照、发送状态和服务 OLED。压力版只增加该任务每轮 12 tick 的延时，形成可测的排队与溢出。常规组 OLED 写入也可能短暂积压。

两端各自在 PA2 约每 250 ms 发一行统计。格式示意如下，数值不代表实测。

```text
@R1P2/1L12T125Q4D79J96M0W11S420/372
```

`R` 为节点，`P` 为控制和通信显示优先级，`L` 为附加延时，`T` 为已完成控制次数，`Q` 为最大队列深度，`D` 为累计投递失败次数，`J` 为内核节拍和 SysTick 当前值换算的最大周期偏差，单位为 16 MHz 时钟周期。`M` 为未能按期阻塞的次数，`W` 为最老请求的最大等待拍数，`S` 为两个任务的历史最小剩余栈字数。控制时序以外部 PA0 边沿为独立依据，内核时间无法发现硬件节拍完全丢失的情形。

## 离线复判

```sh
python -BS scripts/demo_rtos.py review build/demo/normal/wave.vcd --mode normal
python -BS scripts/demo_rtos.py compare build/demo/load/wave.vcd build/demo/normal/wave.vcd build/demo/stress/wave.vcd -o out/d12.json
python -BS -m unittest discover -s tests -p test_demo_rtos.py -v
```

`review` 接受 `bare`、`normal`、`stress`。`compare` 依次读三组，核对 RX1 指令、偏差和负载，允许命令完成时刻、断链和负载变化相差一个 5 ms 场景步长。输出相对裸机的差值。退出码 0 表示已通过该组必检项，1 表示输入、构建或判据失败。缺少 SCL/SDA 或无运动期成功写入时，OLED 项单列 `untested`。`stopWindowWrites` 为实际与静默至双端停驱窗口重叠的写入数，零次时没有同时刷屏的证据。

- 从完整 M 命令结束后 20 ms 到静默前，每 1 ms 同时采两轴 AB 四倍频位置。以各端最后一帧已回零的 READY 位置校准原点，并逐帧核对 RUN 位置误差不超过 1°。计算从轴减主轴再减设定偏差的绝对峰值及 RMS。两轴同时须有闭合反馈、有效帧、连续序号和正确 ACK。
- 每次 PA0 翻转对应一拍，计算周期最小值、最大值和相对 1 ms 的最大绝对偏差。周期超出 0.5 至 1.5 ms 开区间、缺少断链前后统计或发生任务错期均判失败。压力组还需在静默前观测到队列满、等待至少 4 拍、已发生溢出，并在后续观测到溢出计数增长。
- PA15 与 PA0 由 `node_init()` 同一次 GPIOA 模式写入配置。仅当记录从零时刻开始、STOP 首三态为 `1 → z → 0`、首毫秒内高阻不超过 1 µs、同端 CTRL 同刻从高阻转低且两方向脚在首拍前已拉低且未驱动时，才把这个前缀记入 `stopStartup`。从该低电平开始检查联锁，之后任何 `x`、`z`、提前触发或锁定解除都判失败。方向脚在 STOP 触发后再次拉高也判失败。
- 从端 STOP 必须在主端最后有效帧末停止位中心后 29 至 32 ms 触发。主端应在从端触发后 1.5 ms 内联停，方向脚最迟在各自 STOP 后 0.1 ms 双低且持续到结束。两轴均须在最后有效帧后 34 ms 内停驱。`bothOffMs` 从 MUTE1 上升沿计，`lastValidToOffMs` 从最后有效帧计。两者均只描述驱动撤销，机械停稳另查编码器。

### 三组实测复判

三份 1.92 s 记录中，两个 STOP 的启动高阻均持续 562.5 ns。每轴各有 1919 个控制入口沿。MUTE1 于约 1380 ms 拉高，三组各取 914 个同步样本。队列投递失败数截至各端最后一条完整统计行。

| 记录 | 峰值 / RMS（°） | PA0 最大抖动，主 / 从（µs） | 投递失败，主 / 从 | 静默至双停（ms） | 最后有效帧至双停（ms） |
| --- | --- | --- | --- | --- | --- |
| [裸机](../../../build/demo/load/wave.vcd) | 13 / 4.3453 | 3.2152 / 2.9375 | 无队列 | 30.0699 | 31.8860 |
| [常规](../../../build/demo/normal/wave.vcd) | 13 / 4.3331 | 8.3125 / 10.6250 | 5 / 0 | 30.4353 | 31.8848 |
| [积压](../../../build/demo/stress/wave.vcd) | 13 / 4.3356 | 11.7500 / 13.5625 | 1152 / 1102 | 30.4358 | 31.8848 |

两组 RTOS 串口 `J` 均回报零，PA0 实测存在抖动，表中采用 PA0。积压组两端在断链前已出现队列满和投递失败，仍按时联停并保持夹持。运动期三组分别有 19、19、20 次 OLED 数据写入，静默到双停之间均为 0 次。现有证据覆盖队列积压时的保护，未覆盖断链窗口内同时刷屏。

## 内核来源和仿真限制

[FreeRTOS-Kernel V11.1.0](https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/dbf70559b27d39c1fdb68dfb9a32140b6a6777a0) 的[上游归档](https://codeload.github.com/FreeRTOS/FreeRTOS-Kernel/tar.gz/dbf70559b27d39c1fdb68dfb9a32140b6a6777a0) SHA-256 为 `31e570365bc3feb7fbbfa36b93cbc4e2da22f4d02801a1b1513b0f25594f1cea`。`kernel/` 仅保留 `tasks.c`、`queue.c`、`list.c`、本配置所需头文件、`portable/RVDS/ARM_CM3` 和 [MIT 许可](kernel/LICENSE.md)，源码保留上游版权声明及 LF。

仅适用于 [Proteus 8.17 整数端口对照](../../stm32f401/rtos/README.md)。ARMCC5 `-O2 --cpu=Cortex-M4 --fpu=SoftVFP`，构建时核对原端口摘要，仅在输出副本的首次 `svc 0` 前清 BASEPRI，保留内核临界区。实物中断时序、硬浮点和其他端口需独立验证。定向测试包含三份实测 VCD 的离线复判、预处理、模拟编译器参数检查和合成波形反例。
