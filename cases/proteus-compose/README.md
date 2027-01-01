# Proteus Compose 案例库

**想一次跑通多个实验**，下载 [11 个案例合集，含配套 Core，约 5.19 MiB](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/proteus-cases.zip)。解压后进入 `proteus-cases/`，用 Python 3.10 或更高版本运行以下命令。复判使用包内记录，无需安装 Proteus。

```sh
python -IBS review_all.py
```

**只想使用一个案例**，下载 [Core ZIP](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/proteus-compose.zip) 和表中对应的 ZIP。解压到同一个目录，让 `proteus-compose/` 和案例目录并排放置。在上级目录运行 `python -IBS matrix/review.py --core proteus-compose`，把 `matrix` 换成案例编号。安装 Skill 只需 [Core 目录](../../skills/proteus-compose/README.md)，可将所有实验留在项目目录中。

## 合集中的 11 个案例

| 单包下载 | 编号 | 复核内容 |
| --- | --- | --- |
| [8051 四键八灯](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/e1_key.zip) | `e1_key` | 9 个正常场景和 3 份错误固件的首次偏差 |
| [4×4 矩阵键盘](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/matrix.zip) | `matrix` | 16 键按下和释放、行列扫描及锁存 |
| [七段数码管](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/seven_segment.zip) | `seven_segment` | 从段选与位选还原 `1.2` 及刷新率 |
| [PWM 与蜂鸣器](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/pwm.zip) | `pwm` | 频率、占空比和按键使能，声压另测 |
| [数字逻辑计数器](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/counter.zip) | `counter` | 2 Hz 时钟、Q0 延迟及 29 ns 清零脉冲 |
| [STM32F103 与 Blue Pill](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/stm32f103.zip) | `stm32f103` | 5 份工程、网表及 PC13 翻转周期 |
| [STM32F401 基础外设](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/stm32f401.zip) | `stm32f401` | 时钟、串口、PWM 和早期 I²C 无应答记录 |
| [OLED 与 I²C](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/oled.zip) | `oled` | 3.3 V 上电显示，24 笔事务和旧供电对照 |
| [FreeRTOS 调度与队列](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/rtos.zip) | `rtos` | 6 组成功、5 组指定故障、4 组硬浮点缺结束帧 |
| [传感器与通信协议](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/sensors.zip) | `sensors` | 离线虚拟外设，3 组正常场景和 10 组反例 |
| [关节伺服加固版 J6–J15](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/reliable.zip) | `reliable` | 位置恢复、运动中预警、限位和编码器异常。实物掉电另验 |

## 另外 3 个独立案例

| 单包下载 | 编号 | 复核内容 |
| --- | --- | --- |
| [关节伺服 J1–J5](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/joint.zip) | `joint` | 编码器、运动控制、EEPROM 和 OLED 动态刷新 |
| [双轴同步控制](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/dual.zip) | `dual` | 双节点 UART、主从同步、联锁和 24 组原生实验 |
| [双轴独立演示](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/archives/demo.zip) | `demo` | 两套布局、测量副本及终端画面。另见[可运行工程、录像与报告](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/demo/delivery/delivery.zip) |

安装 Pillow 后，`joint` 和 `demo` 可加做逐像素检查。输出结果请使用新文件名。

```sh
python -IB joint/review.py --core proteus-compose --pixels -o joint.json
python -IBS dual/review.py --core proteus-compose -o dual.json
python -IB demo/review.py --core proteus-compose --pixels -o demo.json
```

## 版本与证据

使用[下载文件摘要](SHA256SUMS)核对 ZIP。[发行清单](release.json)列出 14 个案例及执行包的绑定信息。开发提交为 `004089c78afa8531e53da337a707ff63f838ace4`，配套 Core 的 `manifest.json` 摘要为 `66fd6d4a1702227696074681cdecfc73a6cc0b635513579a849210bcc50a6568`。版本不符时请从同一提交取回两个压缩包。使用上一版 Core 时，可下载[上一版配套案例](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/d00c7e4a529e64a740cd5d62b3a2dd8bc0c2e2f9/cases/proteus-compose)。

`pass` 表示记录与预定判据相符，包括能识别指定故障和缺失证据。重放不会重新启动 Proteus。要实采需 Windows、Proteus 8.17 与对应后端。完整旧工程和原始记录可从[历史资料索引](legacy.md)取得。
