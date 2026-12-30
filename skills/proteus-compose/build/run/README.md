# J6–J15 验收记录

发布版将采集报告中的本机路径换成技能目录下的相对路径，隐藏编译器安装目录，并更新两份高速试验索引中的报告摘要。工程、固件、原始回调、网表、截图和波形均保留采集时的字节。

Windows Proteus 8.17.02 原生执行，Mac 可从 `raw/` 复判。运行方式见[场景说明](../../examples/run/README.md)。下表场景名同时对应 `examples/run/名称.json` 和 `build/run/名称/`。所有关节场景均采用[加固固件](../../examples/stm32f401/joint/reliable/README.md)，原版高速对照单列。

| 原生报告 | 输入工程 | 已观察到的结果 |
| --- | --- | --- |
| [e1](e1/report.html) | [8051](../220/e1_key.pdsprj) | LED 阴极为低后按 K1，核对按下、40 ms 后释放。未以此判定所有灯效。 |
| [f401](f401/report.html) | [F401](../native/base/f401-native.pdsprj) | 启动文本、40% 和 80% 滑端电压、0x3c 地址 NACK 及 50 Hz PWM。NACK 为预期负例。 |
| [recovery](recovery/report.html) | [关节](../../examples/stm32f401/joint/reliable/Servo.pdsprj) | 目标 450°，实测串口 449°、PWM 0、ADC 3276。欠压保存，恢复电压后 R 仍被拦截。重启后串口和 OLED 写入均为 449°。附[图纸](recovery/screenshots/recovery.png)和[时间栏](recovery/screenshots/clock-recovery.png)。 |
| [moving](moving/report.html) | 同上 | 正转给定 900°，实测运动标记 0xd1。欠压后桥双低，报告 LOCK，重启要求寻零。 |
| [abrupt](abrupt/report.html) | 同上 | 反转给定 −900°，在反驱信号有效时直接停止重启，未施加 ADC 预警。报告 MOTION UNSAFE，R 被拦截。 |
| [fault](fault/report.html) | 同上 | 寻零触发负限位，告警、桥双低。R 和未释放时的 U 都被拦截。释放后查 READY，再确认、回零。 |
| [encoder](encoder/report.html) | [断开两相的副本](../../examples/stm32f401/joint/reliable/disconnected/Servo.pdsprj) | 无边沿触发 STALL/WIRE?，第二段保持 B 低并单独驱动 A 八个边沿，触发 SINGLE PHASE?，READY 0。 |
| [calibration](calibration/report.html) | [关节](../../examples/stm32f401/joint/reliable/Servo.pdsprj) | 超长帧尾部的 450 未被执行。参数 180 PPR、−5° 重启仍在。回零后立即查询为 −10°，再等 2.4 秒查询为 −5°、PWM 0。 |

`raw/project.SDF` 为重开副本后的原生网表。`raw/0.raw`、`raw/1.raw` 依次存放各会话的数字事件、输入回调、模拟采样和截止时刻。`wave.vcd` 对应首段，其余见 `wave-N.vcd`。`serial.log` 串接各段已解码的字符，按会话和信号源查询请用 `events.json`。满足末条条件后即可结束，最后一行未必完整。`project/` 只留用于接线比较的副本，重跑用表内输入工程及旁边的固件。

`replay.json` 绑定源工程、固件、场景、注入副本、模型及原始文件。复判检查原生报告、解压后工程各成员、SDF、输入及模拟电压，再比较步骤、事件和各段 VCD。摘要用于发现错配，未做外部签名。负例见[自动验收](../../tests/test_scenario_run.py)。

## 高速预警及供电预算

[正向](forward/capture/wave.vcd)和[反向](reverse/capture/wave.vcd)采用 J1 原版，均在 685 ms 预警。保存到停稳分别从 +180° 到 +322°、从 −176° 到 −315°。四组预警到 EEPROM 一致回读耗时 15.505–16.401 ms。按默认假设计算的保持时间 21.78 ms 可覆盖四次回读，前页仍忙时的最坏模型超出预算。参数与实测时序分列于[保持时间分析](../../references/power-loss.md)。

```sh
python -BS scripts/review_power_loss.py
python -BS -m unittest discover -s tests -p 'test_scenario_run.py'
```

上述场景验证模拟预警和同窗口重启。实际切断供电、忙写中断时的 EEPROM 内容、真实轴位及储能裕量仍待硬件验证。加固固件的竞争、非法双跳、坏槽和溢出反例另用 [C99 主机测试](../../tests/test_joint_reliable.py)，覆盖范围与原生仿真分开。
