# 双轴演示的时钟、启动和快照复判

[六组原始采集](../build/demo/)中，`base` 和 `full` 的 11 条完整快照都与两端节点一致。`copy` 的串口和 OLED 也逐条相符，但 11 条快照的夹持字段全部与节点帧冲突。`div` 和 `quiet` 的仿真时间都推进了 280 ms，前者未见输出，后者只发出了两段启动残行。

## 运行与判据

在仓库根目录用 Python 3.10 或更高版本运行。三个命令分别给出摘要、逐项证据和聚焦测试。只需要一种报告时运行对应的命令即可。

```sh
python3 -BS scripts/demo_diagnose.py build/demo
python3 -BS scripts/demo_diagnose.py build/demo --json
python3 -BS -m unittest discover -s tests -p 'test_demo_diagnose.py' -v
```

[脚本](../scripts/demo_diagnose.py)只读原件，结果写到标准输出。路径参数是包含 `builds/` 和采集目录的 `build/demo`，省略时按脚本所在仓库定位。退出码 `0` 表示本批次各项预期均满足，包括三个反例复现。`1` 表示文件缺失、数据损坏或断言失败，标准错误给出组名及原因。`2` 表示命令行参数有误。[测试](../tests/test_demo_diagnose.py)在同一份 JSON 上检查六组结果，时钟错位、截断、错误 ACK、指令边界等负例使用小样本。

`audit(Path('build/demo'))` 返回字典。`builds.<组名>.checks` 列出本组通过的判据，`targets.Master` 和 `targets.Slave` 包含编译日志摘要、向量、符号、调用点与 PC。`evidence` 记录采集绑定、原始 `T` 数量和文件摘要，`review` 包含计时和逐帧诊断，`comparison` 汇总跨组差值。失败抛出 `ValueError`。原生回调的完整场景重放由 `prq run --replay` 另行完成。

单独检查其他采集时用 `review(folder, slow_below=0.01)`。`clock.state` 区分未见回调、时间停滞、缓慢和持续推进，默认低于实时速度的 1% 记为缓慢。`status` 另标记无输出、残帧或中断。没有 `wave.vcd` 时，从 `raw/stream.raw` 读到最后一个完整的 `T`，保留 `nodes.<角色>.lastFrame`、`oled.lastSnapshot` 和已有的 `timeout.png` 路径。窗口退出与超时共用一条报错且没有截图时，`timedOut` 为 `null`。本页六组均完成采集，停滞和慢速实验另计。

## 构建和启动

[构建目录](../build/demo/builds/)按变体命名，`base` 对应 [display](../build/demo/display/)，其余组与采集目录同名。三组长轨迹使用 [display.json](../examples/demo/cases/display.json)，三组短采集使用 [boot.json](../examples/demo/cases/boot.json)，包含 40 ms 初始等待和 240 ms 观察。每组均使用 [同一测量工程](../examples/demo/fixture/Demo.pdsprj)。逐组核对 `build.json`、原始输入文件、双端编译日志、HEX、反汇编、`replay.json`、`report.json`、工程副本、SDF、原始回调与 VCD 摘要。同场景各组的原始 `I` 输入序列相同。

12 份日志均为 ARMCC 5.05 update 1 build 106，零错误、零警告。基础配置和变体处理见 [双目标工程](../examples/demo/firmware/)与 [构建脚本](../scripts/demo_variants.py)。`build.json` 中的 `source` 记录变体处理前的输入。复判还检查 `fromelf --text -c` 的 `ER_FLASH` 逐字节与 HEX 对应，复位和 SysTick 向量指向各自的 `Reset_Handler` 与 `tick`。下表以主机 / 从机为序，时刻为仿真毫秒，首帧时间取最后一个字节停止位中心。

| 组别及构建选项 | 首控 ms | 首帧完成 ms | 自报 PC | 每端控制沿 / 有效包 | 每端 ACK 匹配 |
| --- | --- | --- | --- | ---: | ---: |
| [base](../build/demo/builds/base/) 标量快照、局部刷新 | 1.1261375 / 1.120825 | 3.247790277 / 3.244040277 | `0800186C` / `08001288` | 2260 / 452 | 451/451 |
| [startup](../build/demo/builds/startup/) 复位直接跳转 `__main` | 1.1256375 / 1.120325 | 3.247290277 / 3.243540277 | `08001854` / `08001270` | 279 / 56 | 55/55 |
| [div](../build/demo/builds/div/) `DIV_START` | 未见 | 未见 | 未见 | 0 / 0 | 无样本 |
| [quiet](../build/demo/builds/quiet/) `QUIET_START` | 未见 | 未见 | 未见 | 0 / 0 | 无样本 |
| [copy](../build/demo/builds/copy/) `COPY_PEER` | 1.1261375 / 1.120825 | 3.247790277 / 3.244040277 | `080018E8` / `08001288` | 2260 / 452 | 451/451 |
| [full](../build/demo/builds/full/) `FULL_SCREEN` | 1.1261375 / 1.120825 | 3.247790277 / 3.244040277 | `080017F8` / `08001288` | 2260 / 452 | 451/451 |

四组有控制沿的采集均收到完整的 `MASTER READY UART` 和 `SLAVE READY UART`。首次 `CTRL` 上升沿后，每个控制周期翻转一次，周期须在 0.99–1.01 ms。节点按 115200、8N1 每五周期发一个 20 字节包，检查节点号、校验和、结束符、序号和对端 ACK。起始包序号均为 0，尚未收到对端数据时 ACK 为 255。后续 ACK 按发包之前已收齐的对端包核对。两端回零时允许模式和位置不同。

`CONSOLE1/2` 按 9600、8N1 解出 `@PC XXXXXXXX`。本批次 PC 均落在 `tick` 内 `MOV r0,pc` 后的存储指令。`startup` 省去显式设置 VTOR 及屏障，两端首控都提前了 0.5 µs。短采集只覆盖启动和回零初段。

`div` 组的 [主机反汇编](../build/demo/builds/div/Master.asm)与 [从机反汇编](../build/demo/builds/div/Slave.asm)分别在 `0800131E`、`0800105A` 调用 `__aeabi_uldivmod`。随后校验商，失败分支进入 `WFI` 循环，成功分支才调用 `node_init`。两端 `CTRL`、`TX`、`CONSOLE` 全程为 `z`，缺少运行时 PC，现有证据不足以确定 CPU 停在哪条指令。`quiet` 先初始化并安排启动横幅，随后关闭串口和 SysTick。主从分别留下 `MA` 和 `SL`，没有完整横幅或节点包。

## 时钟与显示

`clock.json` 每项包含仿真 ps 和相对单调时钟 ns。原始 `T` 从零开始，间隔 5 ms，逐点与时钟数组、末尾 `END`、会话终点及 VCD 窗口核对。首末回调之差为表中墙钟耗时。`beforeFirstNs` 与 `afterLastNs` 分别列出首回调之前和最后一次回调之后的耗时，均不计入仿真速度。墙钟读数来自这一次采集，原始 `T` 可以验证仿真时标，不能独立重建墙钟读数。

| 组别 | 回调点 | 仿真 ms | 墙钟 s | 首次四行完整 ms | I²C 字节 / NACK | 串口与屏幕匹配 | 快照与节点一致 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base | 453 | 2260 | 45.6455 | 68.436450 | 1160 / 0 | 11/11 | 11/11 |
| startup | 57 | 280 | 5.5338 | 68.435950 | 387 / 0 | 1/1 | 1/1 |
| div | 57 | 280 | 1.3518 | 未见 | 0 / 0 | 无样本 | 无样本 |
| quiet | 57 | 280 | 2.4374 | 未见 | 0 / 0 | 无样本 | 无样本 |
| copy | 453 | 2260 | 59.5017 | 68.436450 | 1053 / 0 | 11/11 | 0/11 |
| full | 453 | 2260 | 50.8602 | 110.170825 | 12158 / 0 | 11/11 | 11/11 |

各时间窗口按左开右闭归账。启动截至双端首次控制所在窗口，首屏截至四行首次完整所在窗口。之后若窗口内任一编码器有有效 AB 跳变，或窗口起点距上一跳变不足 30 ms，计入运动。无有效 AB 证据的静止候选窗口单列 `unknown`。串口包与 I²C 事务按完成窗口归账。以下是 [base 时钟](../build/demo/display/clock.json)的四段结果。

| 阶段 | 仿真 ms | 墙钟 s | 双端有效包合计 | I²C 字节 |
| --- | ---: | ---: | ---: | ---: |
| 启动 | 5 | 0.0443892 | 2 | 0 |
| 首屏 | 65 | 1.1234678 | 26 | 349 |
| 静止 | 610 | 7.8875075 | 244 | 127 |
| 运动 | 1580 | 36.5901360 | 632 | 684 |

`base` 与 `full` 的 11 条快照文字逐条相同，各观测到 9 次符号变化、2 次尾部清除。局部刷新少传 10,998 字节，减少 90.46%，四行完整时刻提前 41.734375 ms。`full` 首次写满八页在 119.7871375 ms，窗口内完成 11 次整屏。末次未闭合写入的 110 个完整九拍字节计入总量，不计入完整画面。显示结论来自 [OLED 总线复原](../scripts/demo_oled.py)，画布亮度和可见性另验。

## 复制版反例

[复制版 `snapshot`](../build/demo/builds/copy/Master.asm) 在 `08001866` 和 `08001870` 两次调用 `__aeabi_memcpy4`。基线逐字段读取。对每条完整快照，以串口起始前的最近主控周期为参照，用最近主机帧和 AB 增量复算主轴位置，从当时已收齐的从机帧读取从轴位置，按从轴减主轴再减偏置复算误差。夹持取双方 `flags` 的 `DC_CLOSED` 与 `DC_OPEN`，故障和报警分别取两端故障码和报警位的逻辑或。断链、跨回零或节点数据过旧时跳过该条，报告中单列 `skipped`。

| 复制版快照起点 | 节点帧及编码器所示 | 串口和 OLED 共同显示 |
| --- | --- | --- |
| 约 41.5 ms | `OO F00` | `-O F00` |
| 约 440.3 ms | `CC F00`，两端 flags 均为 43 | `-- F11`、`CHECK K6` |
| 约 640.4 ms | 主轴 34、从轴 33、误差 −1，报警位均为 0 | 位置和误差一致，额外显示 `ALARM` |

11 条快照的位置和误差全部吻合。夹持有 11 条错误、故障码有 9 条错误、报警有 8 条错误。该结果将偏差定位到复制版的显示数据路径。仅凭静态调用点和启动 PC，无法断言运行库函数本身有缺陷。
