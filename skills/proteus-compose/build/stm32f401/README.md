# STM32F401 验收记录

[工程包](stm32f401-projects.zip) · [选择芯片与运行命令](../../examples/stm32f401/README.md) · [原生采样摘要](review.json) · [双端执行记录](windows/results.json)

发布副本已隐去构建报告、ERC 截图和 OCR 文本中的本机目录。`review.json` 中的截图摘要对应发布图片。原生网表、固件、40 帧仿真采样和执行轨迹保持原样。

## 原生工程

Proteus 8.17.37159 的 `CM4_STM32.LIB` 上，12 个型号都完成了按键工程生成、DSN 与 CDB 严格回读、快照电气检查与 SVG 导出。见[各型号的封装、容量和工程摘要](variants/packages.json)。下表列出另行打开副本验证的 4 份工程。原生 SDF 的器件和网络逐项匹配，原生 ERC 均为零错误，四份原件与固件摘要均保持不变。

| 工程与原理图 | 芯片 | 器件 / 规范化网络 | 未引出槽位 | 原生证据 |
| --- | --- | --- | --- | --- |
| [按键](out/button/button.pdsprj) · [SVG](out/button/button.svg) | CCU6 | 16 / 90 | 48 | [SDF 与 ERC](native/button/bc1d25ffc0724572a92467ef61f7396e/verify.report.json) |
| [闪灯](out/blink/blink.pdsprj) · [SVG](out/blink/blink.svg) | CCU6 | 14 / 90 | 48 | [SDF 与 ERC](native/blink/5749c5693de54baba2fd5e7e2d2d30e7/verify.report.json) |
| [8 MHz 晶振](out/pll/pll.pdsprj) · [SVG](out/pll/pll.svg) | RET6 | 22 / 91 | 34 | [SDF 与 ERC](native/pll/c1204110d99f4a6a907e925b40ef3794/verify.report.json) |
| [25 MHz 晶振](out/pll25/pll25.pdsprj) · [SVG](out/pll25/pll25.svg) | VET6 | 25 / 90 | 1 | [SDF 与 ERC](native/pll25/9121cf98881c40ba939ade1f539e43e5/verify.report.json) |

通用符号有 92 个引脚槽位。C 和 R 封装未引出的 `VDDA`、`VCAP_2` 先前被识别为未驱动的输入。生成器依据指定封装的 `*PINOUT`，仅在嵌入工程的器件符号上将明确未引出的空号槽写作无源占位。回读检查槽位、类型与连线指针，原生 SDF 单列检查未引出脚是否孤立。V 型的实际供电脚保留原属性。安装目录里的 `.LIB` 未修改。

![CCU6 按键、释放及闪灯的原生帧裁剪](evidence.png)

图中保留了 Proteus 原始时间栏。上排依次为空闲、按住和松开，蓝色引脚方块为低电平，红色为高电平。下排连续三帧对应闪灯变化。

- [按键 9 帧](run/button/samples.json)中 PA0 和 PC13 同为 `HHLLLHHHH`，D1 在中间 3 帧亮起。
- [无操作对照 7 帧](run/idle/samples.json)中两脚保持高电平，D1 全程熄灭。
- [闪灯 24 帧](run/blink/samples.json)中相邻帧有 17 次电平变化，D1 亮灭逐帧与 PC13 低有效相符。截图只能说明采样时的状态。下述频率和占空比来自离线波形。

## 固件与复判

在 Mac 和 Windows 上分别用 Unicorn 2.1.4 运行 Cortex-M4 固件。每端 12 个正例共 93 条断言，独立冷启动三轮，另有 18 个反例各运行一次。两端共 54 对 `trace.jsonl` 逐字节相同，绑定、执行状态和判定也一致。Mac 用标准库复判了全部 Windows 记录。

| 观察项 | 离线实测与对应报告 |
| --- | --- |
| [按键](windows/1/button/simulate.report.json)与[闪灯](windows/1/blink/simulate.report.json) | 24 ms 按下、65 ms 松开。PC13 在 30002 和 70002 µs 响应。闪灯周期 500 ms。 |
| [8 MHz](windows/1/pll/simulate.report.json)与[25 MHz](windows/1/pll25/simulate.report.json) | 两组均切换到 84 MHz，APB1 为 42 MHz，TIM2 输入 84 MHz。PA1 实测 1 kHz、25%。两次 PA0 下降沿都有 PB0 翻转。 |
| [缺 8 MHz](windows/1/pll-timeout/simulate.report.json)与[缺 25 MHz](windows/1/pll25-timeout/simulate.report.json) | 100004 µs 时固件写入 `0x80000002`，错误码 `3`，留在 16 MHz HSI，TIM2 未启动。 |
| [外设实验](../../examples/stm32f401/lab/README.md) | 五份独立固件和一份替换总线应答的场景。协议记录与固件 RAM 同时核对。 |
| [反例及首处差异](mac/results.json) | 包括错误分频、边沿、占空比、显示、字节、总线模式、传感器校验及电机方向。反例只有命中指定失败断言才算验收通过。 |

`scripts/review_f401.py` 依赖 Pillow，按这批截屏的固定坐标复核 40 帧、工程和固件，更新 `review.json` 及 `evidence.png`。换分辨率或布局后应重新确定取样位置。以下命令从仓库根目录执行。

```sh
python scripts/review_f401.py
python -S examples/stm32f401/firmware/check_images.py
python -S scripts/accept_f401.py --review build/stm32f401/windows -o out/f401-review
```

[Windows 回归](windows-tests.log)全部 403 项通过。[Mac 回归](mac-tests.log)通过 398 项，跳过 5 项 Windows 真库测试。既有 F103 的 84 份记录、8051 v1 四键八灯和 v2 换脚示例复判通过。PLL 的原生波形、实物板时序、电流和亮度未测。
