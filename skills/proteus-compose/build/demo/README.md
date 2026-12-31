# 双轴独立演示实测记录

公开版将采集报告中的路径改为仓库相对路径，并替换构建日志、反汇编和编译选项中的本机目录。构建摘要、交付清单和 ZIP 摘要已按发布文件重算。工程、固件、原始回调、波形、截图、录像及 Word 和 PDF 报告均保留原始字节。

解压[交付包](delivery/delivery.zip)，在 Proteus 8.17 打开 `project/Demo.pdsprj`，两份 HEX 留在工程旁。首次运行可按[操作手册](../../examples/demo/README.md)逐步对照[完整电路图](standalone/circuit.png)、[Word 报告](delivery/report.docx)、[PDF 报告](delivery/report.pdf)和[连续录像](standalone/demo.mp4)。

## 两套独立工程

标准和备用布局均在 Windows 原生窗口启动。两份 [SDF A](standalone/Demo.SDF) 和 [SDF B](alternate/Demo.SDF) 各有 54 个器件、80 个端子、180 个网络。两版的位号、供电、端点与对应固件相同，移动了 22 个器件，重新布置了 21 条网络。见[逐网检查](layout.json)及[遮挡反例](../../examples/demo/board/README.md)。

- [标准布局](standalone/desktop.json)用右键 Paste 发送 `G` 和 CRLF。[单端夹紧](standalone/single.png)时禁止搬运。双端夹紧后，主从轴[正向](standalone/positive.png)为 +32°、+31°，[反向](standalone/negative.png)为 −34°、−32°。触发 [K6](standalone/limit.png) 后显示 `F21`，保持 `CC`。
- 松开 K6，按提示发送 `U`、`O`，拨回两只开关，发送 `H` 再回零。新命令触发[第二次运动](standalone/second-motion.png)。[停止再运行](standalone/restart-wait.png)保留 `CC`，提示 `OPEN BOTH`。[关闭重开](standalone/reopen-wait.png)恢复 `OO`，等待主轴回零。两种情况均未自动续跑旧轨迹。原记录的进程号只保留了末次值，复开用前后窗口句柄和原图核验。
- [备用布局](alternate/desktop.json)用英文键盘输入小写 `g`，同样核对了回零、单端等待、双端换向和限位停驱。两套布局共复读 28 个终端状态。

## 测量副本与单变量对照

[综合结果](result.json)包括 16 组完整波形复判和一次故意暂停。独立工程的操作记录与自动激励分别保存。下面的延时按仿真时钟计算，停驱时刻取电气信号。实物制动距离、夹持力和安全等级均未测量。

| 验收内容 | 证据和结果 |
|---|---|
| 状态驱动 | [串口原文](sequence/serial.log)、[波形](sequence/wave.vcd)和[12 组暂停图](sequence/screenshots/)逐步对应。18 条串口快照与 OLED 一致，1,564 字节全部应答。`CO` 持续 180 ms，未启动搬运。2,340 ms 触发 K6，主从停机线分别延迟 2.029 和 1.005 ms。图像按实际暂停时间复核。 |
| OLED | [数字上拉](display/)和 [4.7 kΩ 电阻](resistor/)首次显示四行均约 68.44 ms，各 1,160 字节全应答。[整屏刷新](full/)四行需 110.17 ms，八页需 119.79 ms，共 12,158 字节全应答。三组分别匹配 11 条快照，覆盖 9 次符号变化和 2 次旧字符清除。数字上拉仅用于仿真。 |
| 终端与启动保护 | [输入组](typing/)慢输间隔 420 ms，CRLF、LF、CR 各触发一次。末尾 `M9` 没有行尾，未执行，节点断链仍联停。[限位保持](limit/)提示 `CHECK K6`，[两端已闭合](held/)提示 `OPEN BOTH`。 |
| 时钟与启动 | [延迟回复](slow/)使推进速度降至实时的 0.704%。[暂停](stall/)在 100 ms 后停止推进，保留[现场](stall/timeout.png)。[除法对照](div/)时间推进但未见输出，[启动残行](quiet/)只出现部分标记。[结构体复制](copy/)的串口与 OLED 同时出错，11 条夹持状态均与节点帧冲突。见[启动路径、编译和反汇编](../../references/demo-diagnose.md)。 |
| 双目标构建 | [CubeMX 生成后构建](builds/cube/build.json)与[异目录清洁构建](builds/clean/build.json)的主从 HEX 各自一致。核对编译源文件、引脚和 U1、U2 绑定。见[工程边界](../../examples/demo/firmware/README.md)。 |
| 实时任务 | [裸机、双任务、队列压力](rtos.json)同轨迹同步峰值均为 13°，均方根误差分别为 4.345、4.333、4.336°。最大周期抖动分别为 3.215、10.625、13.563 μs，断链至双轴停驱分别为 30.070、30.435、30.436 ms。[重叠组](overlay/)保护窗口内有两笔写屏，30.445 ms 联停。见[调度配置](../../examples/demo/rtos/README.md)。 |

## 视频及报告

[短测](preview/preview.mp4)后录制了 81 秒、810 帧的 1920×1040 视频。按[时间轴](narration/timeline.json)抽验 21 个事件。片尾[波形窗口](scope.png)来自 `sequence` 测量副本的历史记录，关闭重开另存原图。视频无声，已备[字幕](narration/demo.srt)和[讲解稿](narration/讲解稿.md)。**本人录音待补。**

[报告规格](spec.json)列出 14 个图示步骤，含总览和附录共 16 页。交付包按[清单](delivery/manifest.json)解压复核 63 项，并解码全部视频帧。见[验包结果](delivery/review.json)和[依赖与重建方法](../../references/demo-delivery.md)。

从仓库根目录执行。第一条仅需 Python 标准库，第二条增加 Pillow 像素检查，第三条在新目录复验已有 ZIP。

```sh
python -BS scripts/review_demo.py
python -B scripts/review_demo.py --pixels -o demo-review.json
python -B scripts/demo_delivery.py verify build/demo/spec.json build/demo/delivery/delivery.zip -o demo-verify
```
