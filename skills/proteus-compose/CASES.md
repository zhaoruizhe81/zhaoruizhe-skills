# 可选实验与历史版本

[14 个案例与下载说明](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/main/cases/proteus-compose) · [11 个案例合集，内含配套 Core](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/proteus-cases.zip)

合集覆盖四键八灯、矩阵键盘、数码管、PWM 与蜂鸣器、计数器、STM32F103 与 Blue Pill、STM32F401、OLED 与 I²C、FreeRTOS、传感器与通信协议、关节伺服加固版。解压后在 `proteus-cases/` 运行 `python -IBS review_all.py`。只需 Python 3.10+。单包使用同一批次的 Core，旧版本可从对应的 Git 提交取回配套文件。

执行包不需要下载案例。案例的测量原件固定在[完整版本 c297f74d](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose)。每个独立案例目录都有 `manifest.json`、`review.py` 和对应的判据。保留与清单匹配的执行包，在解压目录以外创建结果文件。

| 选择 | 复判内容 | 原档案 |
| --- | --- | --- |
| `joint` | 位置、通信、保存和重启，选验屏幕点阵 | [关节](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/joint) |
| `dual` | 双控制器、编码器与 24 组同步和故障试验 | [双轴](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/dual) |
| `demo` | 两版布局、测量副本、终端和屏幕，项目交付附件另取 | [独立演示](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/demo) |

```sh
python -IBS /path/to/dual/review.py --core /path/to/proteus-compose -o dual.json
python -IB /path/to/joint/review.py --core /path/to/proteus-compose --pixels -o joint.json
```

`--pixels` 适用于 `joint` 和 `demo`，需要 Pillow。脚本和清单必须来自可信的同一批构建。切换引擎前先复核案例绑定，不在新包上覆盖旧文件。业务条件或原始输入变化时重新采集，并保留先前版本。
