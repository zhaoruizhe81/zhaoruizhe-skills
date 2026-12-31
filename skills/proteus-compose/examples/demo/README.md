# 双轴同步搬运 · 独立演示

在 Proteus 8.17 中打开 [Demo.pdsprj](standalone/Demo.pdsprj)。运行只需要同目录的工程、[Master.hex](standalone/Master.hex) 和 [Slave.hex](standalone/Slave.hex)。U1、U2 各自执行对应固件，串口、OLED、原点按键、限位和两只反馈开关都在图上。可直接解压[交付包](../../build/demo/delivery/delivery.zip)，打开 `project/Demo.pdsprj`。首次使用可对照[视频](../../build/demo/standalone/demo.mp4)、[操作报告](../../build/demo/delivery/report.pdf)和[完整电路图](../../build/demo/standalone/circuit.png)。

## 操作顺序

在主窗口按 F8 查看全图，启动仿真。虚拟终端使用 9600、8N1。看到提示再操作，仿真速度受机器和图形负载影响。面板上绿色指示灯表示夹紧请求，工件是否夹紧看两端反馈。状态行的 `M`、`S` 是两端位置，`E` 为从轴减主轴，单位为度。

| 看到的状态 | 操作 | 核对结果 |
|---|---|---|
| `OPEN BOTH` 或 `CHECK K6` | 将 SW1、SW2 拨到释放位，松开所有按键 | `OO` 表示两端都打开。若仍有 F21，按下表的解锁步骤操作 |
| `PRESS K1 MASTER` | 按住 K1 至原点被识别再松开 | 主轴先完成寻零，再出现 `PRESS K5 SLAVE` |
| `PRESS K5 SLAVE` | 按 K5 后松开 | 出现 `SEND G OR C` |
| `SEND G OR C` | 点入虚拟终端，英文键盘输入 `g` 并回车，或右键 Paste 含换行的 `G` | `CLOSE BOTH`，计数加一 |
| `CLOSE BOTH` | 先拨 SW1，等 `CO` 再拨 SW2 | `CO` 时禁止运动，`CC` 后循环正向、反向和回程 |
| `G ENDS LOOP` | 观察正负位置，再按 K6 | `F21`，两端停驱并保持夹持。停驱后仍可能滑移 |
| `CHECK K6` | 松开 K6，等 `SEND U`，输入 `U` 回车 | `F00`、`SEND H OR G`，两端仍为 `CC` |
| 已解锁 | 发送 `O` 回车，再把两个反馈开关拨回打开 | 确认 `OO`，发送 `H` 回车，依次 K1、K5，重新发 `G` 并合上两端 |

**停止再运行会保留开关位置。** 本次实测，两端仍闭合时上电提示 `OPEN BOTH`。关闭再打开同一工程后，开关回到 `OO` 并重新寻零。每次以实际反馈为准。原点和限位低有效，回零按键需连续有效 12 ms 仿真时间。终端输入支持 CR、LF、CRLF，慢速输入和节点间 115200 波特通信各自计时。

## 两种布局和测量副本

- [标准布局](standalone/Demo.pdsprj)按主从分区。[备用布局](alternate/Demo.pdsprj)把控件集中在下沿。两版各自带两份 HEX，[图面说明](board/README.md)列出引脚、操作位置、遮挡反例和两版生成命令。
- [fixture](fixture/) 留出终端、开关和扰动输入，供 `prq.py run` 自动激励。[resistor](resistor/) 只换成 4.7 kΩ 上拉。[view](view/) 平移测量图纸以完整导出 OLED。数字 `PULLUP` 仅用于仿真，实物须核算供电和总线负载。
- [CubeMX 与 Keil 工程](firmware/README.md)说明重新生成与清洁构建。交付工程默认用裸机控制。[FreeRTOS 对照](rtos/README.md)提供两任务和队列压力测试，单独保存固件，避免混装。

## 复判与重新采集

从仓库根目录执行，Python 3.10+。首条命令只用标准库，第二条用 Pillow 重读两版终端原图及 12 个暂停时刻的 OLED 点阵。输出文件使用新路径。

```sh
python -BS scripts/review_demo.py
python -B scripts/review_demo.py --pixels -o review-demo.json
python -BS scripts/demo_diagnose.py build/demo
```

Windows 重新测量需配置 [Proteus 和原生模型](../../scripts/vsm/README.md)，安装 pywin32、Pillow、NumPy 并使用空闲桌面。`sequence` 按串口回报推进，[场景](cases/sequence.json)声明仿真时间。`--timeout` 是实际耗时上限，失败先看 `report.json` 的 `evaluation.firstDifference` 和最后一个有效回调。目录始终选新路径。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -B scripts/demo_view.py --firmware examples/demo/standalone -o out/demo-view
python -B scripts/demo_capture.py out/demo-view/Demo.pdsprj sequence -o out/demo-seq --timeout 720
python -B scripts/demo_capture.py examples/demo/fixture/Demo.pdsprj typing -o out/demo-typing
python -B scripts/demo_capture.py examples/demo/fixture/Demo.pdsprj boot --reply-delay-ms 580 -o out/demo-slow
python -B scripts/demo_capture.py examples/demo/fixture/Demo.pdsprj boot --pause-at-ms 100 -o out/demo-stall
```

最后一条故意暂停，预期超时，保留中断前原始数据和现场图。[启动与时钟判据](../../references/demo-diagnose.md)区分无输出、部分输出、推进缓慢和停滞。

## 原生操作和录像

桌面脚本只适用已校准的 1920×1080、100% 缩放、8.17 窗口及默认 450×250 终端，需英文键盘布局、Tk、ffmpeg。请使用独占测试桌面。脚本在新副本操作鼠标、键盘和剪贴板，捕获屏幕上方 1920×1040；其他窗口不得遮挡或弹入。窗口失焦或终端位置变化会中断。先以短片核准画面，再录全程。

```powershell
python -B scripts/demo_desktop.py examples/demo/standalone --preview --record build/demo/scope.png -o out/demo-preview
python -B scripts/demo_desktop.py examples/demo/standalone --paste --recover --record build/demo/scope.png -o out/demo-a
python -B scripts/demo_desktop.py examples/demo/alternate --layout b -o out/demo-b
```

`--record` 后接独立波形窗口使用的 PNG。`scripts/demo_scope.py -o out/scope.png` 用 Matplotlib 重绘入库的 `sequence` 波形。`scripts/demo_movie.py -o out/narration` 根据入库录像与事件原图生成字幕、时间轴和讲解稿。末段波形来自测量副本，关闭重开在录制结束后单独验证。实测记录与交付复查见[证据索引](../../build/demo/README.md)。
