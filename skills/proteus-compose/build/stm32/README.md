# STM32 工程生成验收

[五份工程和对应固件](stm32-examples.zip) · [清单与重建方法](../../examples/stm32/README.md) · [逐组结果](review.json) · [按键对照图](evidence.png)

Windows 上的 Proteus 8.17.37159 分别打开五份工程的副本。五份严格回读均通过，原生 SDF 与清单逐网匹配，原生 ERC 均为 0 错误，原件摘要保持不变。离线 `check` 也都通过，未报告问题。以下结论只覆盖表中实际运行的组合。

| 工程与预览 | 固件 | 器件 / 网络 | SDF、ERC 与回读 | 运行截图索引 |
| --- | --- | ---: | --- | --- |
| [裸片按键](bare.png) | `button.hex` | 15 / 56 | [验收报告](native/bare/35ca03cf233349258c9dcd81af778fd9/verify.report.json) | [9 帧](run/bare/samples.json) |
| [Blue Pill 按键](board.png) | `button.elf` | 5 / 36 | [验收报告](native/board/d7b5005fa60a461eab34809b4dcdc795/verify.report.json) | [9 帧](run/board/samples.json) |
| [裸片 HSI 闪灯](bare_blink.png) | `blink.elf` | 13 / 56 | [验收报告](native/bare_blink/2f8d11dccfd1460a99ed2698f1a5886f/verify.report.json) | [24 帧](run/bare_blink/samples.json) |
| [Blue Pill HSI 闪灯](board_blink.png) | `blink.hex` | 3 / 36 | [验收报告](native/board_blink/1bbb3732d02946b68fbf91fbe3fedd6f/verify.report.json) | [24 帧](run/board_blink/samples.json) |
| [裸片 HSE 闪灯](hse.png) | `hse_blink.axf` | 16 / 57 | [验收报告](native/hse/5fd294d788714087a7ecd427ada18e3f/verify.report.json) | [24 帧](run/hse/samples.json) |

各报告所在目录保留 `.SDF`、`erc.png` 和文字识别结果。`out/<名称>/` 中有成品、快照、预览、SVG 和生成报告。LQFP48 裸片的 SDF 仍列出 14 个未引出的符号脚。逐个确认这些脚只有孤立记录后，另列于 `sdf.unbonded`。HSE 示例同时验证了独立的 3.3 V 和 5 V 网络。

## 按键与闪灯

![第一行裸片，第二行 Blue Pill。从左到右为空闲、按住和松开](evidence.png)

在本次工程窗口里人工确定 K1 位置，[采集脚本](../../scripts/capture_stm32.py)校验进程和画布后，向按键发送真实鼠标按下、释放动作。图中保留同帧状态栏。两种目标的 PA0 与 PC13 均依次为 `HHLLLHHHH`，第 3 至 5 帧按住。外接 D1 只在低电平时亮。[裸片无输入对照](run/control_bare/samples.json)和[开发板无输入对照](run/control_board/samples.json)各 7 帧，全程高电平、灯灭。没有单独测量板载 LED、实际电流、按键消抖或实物硬件。

闪灯三组各有 24 帧，PC13 分别观察到 11、11、12 次翻转。按相邻采样夹住一次边沿、首末同方向边沿之间未漏采计算，五个完整周期的平均周期区间依次为 490–540、470–530、460–510 ms。三组均与 500 ms 设计值相符。窗口状态栏时间由人工读数，采样无法精确定位单次边沿。HSE 固件只有读到就绪和切换成功标志才会启动闪灯。

发布副本在五份 ERC 截图及其 OCR 副本中遮盖了编译目录，检查结果与工程名保持原样。`review.json` 中的 ERC 图片摘要对应发布副本。104 张运行截图保持原始字节。

## 复核原始记录

从根目录运行 `python -B scripts/review_stm32.py`，需要 Pillow。脚本检查五份构建产物、输入固件、原生报告、网表及 104 张原图的摘要，按[本批采集坐标与时间](capture-times.json)读出 PA0、PC13 和 D1 颜色，重新生成 `review.json` 和 `evidence.png`。坐标取自本批原图，窗口位置、缩放或布局变化后应重新标定。`verify` 中的执行与功能字段仍为 `untested`，运行结论单独来自这七组记录。

`python -B -m unittest discover -s tests -v` 共 296 项。[Windows](windows-tests.log)通过 295 项，跳过可选 `jsonschema` 检查。[Mac](mac-tests.log)通过 293 项，跳过 3 项真实器件库检查。各项至少在一端通过，包括把 PA0 换成 PA1 后定位两处端点差异的反例。历史 [v1 按键](regression-v1/simulate.report.json)与 [v2 换脚](regression-v2/simulate.report.json)轨迹复判均通过。
