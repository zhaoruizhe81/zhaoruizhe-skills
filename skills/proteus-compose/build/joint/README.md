# 关节伺服原生验收 · Proteus 8.17

[打开交互工程](../../examples/stm32f401/joint/README.md)或从仓库根目录执行 `python -BS scripts/review_joint.py`。需要逐像素比对时运行 `python -B scripts/review_joint.py --pixels -o out/joint-review.json`，要求 Pillow 和新的报告路径。标准库模式会核对原图摘要、总线内容和采样时刻，像素项保留 `untested`。两种模式都不启动 Proteus。

[复判脚本](../../scripts/review_joint.py)从原始回调重建波形，核对输入边沿、工程成员、网表、固件、编译记录及预期结果。`pass` 表示成功样例和故障样例均复现。每个 `*1` 单次实验目录下的 `input.txt` 与 `wave.json` 分别定义输入和采集，`bench/` 为激励副本，`capture/` 保存原生 SDF、原始回调、VCD 和采集报告。发布版报告以技能根目录为基准，`<local>` 表示本机工具。交接说明与构建日志已移除主机名和本机安装路径，`bench.json` 中的报告摘要随路径更新。工程、固件、网表、原始回调、VCD 和图片均保留原始字节。

## J1 与 J5 · 供电、回读和交互副本

保留[原交接](../stm32f401/joint-servo/README.md)。[真实库记录](j1/audit.json)中 L293D 的 VS、VSS 标志为 110，GND 为 6。默认 DIL16 的 VS、VSS 为 8、16，地为 4、5、12、13。SO20W 分别为 10、20，地为 4–7 和 14–17。旧件仅在嵌入定义摘要和原始槽位完全符合时兼容，隐藏电源脚仍拒绝接线。见[错脚和隐藏脚反例](../../tests/test_joint_power.py)。

[重建工程](j1/out/Servo.pdsprj)与[交接工程](../stm32f401/joint-servo/base/Servo.pdsprj)的启动采集 [SDF](j1/fresh/Servo.SDF) 逐字节一致。交接回调可还原原 VCD。另一次[重采](j1/fresh/wave.vcd)的 A、B 电平序列相同，边沿最大差分别为 35,737 和 77,129 ps，PWM、TX、SCL、SDA 完全一致。首次 `sample` 关闭超时，验收采用完整的 `fresh`。另对[带终端的示例](../../examples/stm32f401/joint/Servo.pdsprj)重开，核对[36 件、97 网](terminal/instrument.report.json)及[终端接线](terminal/Servo.SDF)。该项只验收接线，运动依据下列自动激励副本。

## J2 · 多圈运动和制动

[7.5 秒记录](motion1/capture/wave.vcd)含 2,181 个 AB 边沿。按回零时刻换算带符号位置，与 8 条含位置的应答对齐。给定 450°、−365°，实测 449°、−364°，跨零相距 813°。正、负限位后再次同向给定都返回 `LIMIT BLOCK`。PB0/PB1 双低时 PA6 仍可为高，需同时核对 AB 是否继续移动。[判据](../../proteus_compose/motion.py)和[缺相、错向、漏拦截反例](../../tests/test_motion.py)可独立复用。

下表使用同一 450° 阶跃的 354.115–2300 ms 窗口。稳定要求末段连续至少 100 ms 误差在 ±1°、双低制动、AB 静止。后续查询到位与本窗口内满足稳定条件分别判定。

| 固件 | 起点 → 末位 | 超调 | AB / 桥换向次数 | 末段静止 | 稳定时间 |
| --- | --- | --- | --- | --- | --- |
| [基线](motion1/capture/wave.vcd) | −7° → 449° | 33° | 3 / 7 | 98.796 ms | 窗口内不足 |
| [去积分](noi1/capture/wave.vcd) | −7° → 450° | 31° | 3 / 9 | 130.361 ms | 1815.525 ms |
| [固定补偿](constant1/capture/wave.vcd) | 1° → 448° | 27° | 8 / 16 | 0 ms | 窗口内不足 |

## J3 · 保存、写保护和会话

用 [PB8/PB9 译码器](../../proteus_compose/serial_memory.py)核对起止、重复 START、逐字节 ACK、槽位 CRC、写后回读。再[联合核对](../../proteus_compose/joint_memory.py)串口、告警、制动和后续运动。

| 试验 | 原生结果 |
| --- | --- |
| [预警](save1/capture/wave.vcd) | 共 6 次写入，紧急保存 −364°。ADC 从 2 恢复到 3276 后仍锁定，拒绝新给定。 |
| [仅 WP 接高](wp1/capture/wave.vcd) | 两次写入有 ACK，读回仍是 `FF`，报告 `HOME WRITE FAIL`、`WRITE FAIL`，屏幕总线出现 `EE FAIL`。 |
| [损坏新槽](bad1/capture/wave.vcd) | 经总线预置两槽，序号 8 的 CRC 错误，回退序号 7 并恢复 −364°。 |
| [启动 STOP](stop1/capture/wave.vcd) | 仅改变 GPIO 释放顺序，建立时间从 0 增至 6.5625 µs。示例保留基线 HEX，启动时序差异仍存在。 |

[会话档案](cycle1/session.json)的三轮均运行 1.32 秒仿真时间。[首次](cycle1/cycle/wave.vcd)保存 −83°，制动后 AB 走到 −79°。[同窗口重启](cycle1/restart/wave.vcd)恢复 −83°，给定 90° 后查询到 80°，已确认恢复后能运动，尚未确认到位。[关闭重开](cycle1/reopen/wave.vcd)两槽全 `FF`，进入寻零并拒绝未校零运动。三轮墙钟耗时为 76.53、94.63、92.77 秒，约为仿真时长的 58、72、70 倍。结果限于这次机器负载。没有切断实物供电。

## J4 · 串口和 OLED

[八份构建记录](binaries/)均使用 ARMCC 5.05 update 1 build 106、O3、C99。下列四份使用相同 HOME 和 RX，依次发送 `Q`、`-1000` 加回车、`Q`、`0` 加回车、`Q`。[接收代码](../stm32f401/joint-servo/src/joint.h)使用 32 字节环形缓冲和 16 字节命令区，数字命令在回车时补零，单字符命令在第 2 字节补零。空闲、初始化和完整显示行分开核对。

| 单变量 | SET 应答和屏幕总线 |
| --- | --- |
| [基线](original1/capture/wave.vcd) | 0、−1000、−1000、0、0。PB6/PB7 上有初始化和 12 行完整写入。 |
| [HAL 初始化](hal1/capture/wave.vcd) | RX 正常，TX 从高阻转为低，未解出字节，两条 I²C 总线均未见有效事务。 |
| [仅命令使用 strcmp](strcmp1/capture/wave.vcd) | 最后两次仍报 −1000，首行未缩短。 |
| [仅行缓存使用 strcmp](cache1/capture/wave.vcd) | SET 与基线一致，屏幕只见初始化。 |

这些差异只在本组固件和模型中验证，未定位到库或编译器缺陷。[取屏副本](frames/view/Servo.pdsprj)整图平移，原生 SDF 与基线逐字节相同。[22 组位图与时钟](frames/frames.json)保留原件。下表时间从同次暂停状态栏读取，选取首行完整写完且下一次写入尚未开始的时刻。用[同次回调](frames/view/)还原行内容，按字模逐点对照 128×8 显示点及尾部空列。

| 位图 | 状态栏时间 | 首行 |
| --- | --- | --- |
| [3](frames/view/frame-3.png) | [120.727920 ms](frames/view/time-3.png) | `POS 0 SET 0` |
| [8](frames/view/frame-8.png) | [312.839848 ms](frames/view/time-8.png) | `POS -8 SET 0` |
| [12](frames/view/frame-12.png) | [514.337785 ms](frames/view/time-12.png) | `POS -23 SET -1000` |
| [16](frames/view/frame-16.png) | [757.898215 ms](frames/view/time-16.png) | `POS -171 SET 0` |
| [19](frames/view/frame-19.png) | [943.679365 ms](frames/view/time-19.png) | `POS -141 SET 0` |

[第 15 帧](frames/view/frame-15.png)位于 717.32–722.13 ms 的首行改写区间，[暂停时刻](frames/view/time-15.png)为 719.827334 ms，新旧字符同时可见，故排除。其余页可能仍在写入，逐像素结论只覆盖上述五帧首行。
