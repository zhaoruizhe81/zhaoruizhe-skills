# Proteus 8.17 桌面运行与独立复判

已有采样用 [`prq.py trace`](execution-tools.md) 导出 GPIO、串口、操作与 PWM 事件。被动 I²C 事务用 `probe` 读取原生调试器的时间、字节和第九拍，保留原图和树节点。见[跨平台复判记录](../build/execution-tools/README.md)。

`prq.py native` 用单个工程副本运行一次交互场景。它从 Proteus 的 `ANIMATING` 状态栏读取仿真时间，在画布上操作控件，从引脚颜色或虚拟终端采样。`verify` 检查工程与原生网表，`simulate` 执行离线模型，三者结果分别记录。示波器截图按[两档时基](instruments.md#scope)单独复判。

## 先复判已有记录

从仓库根目录运行，使用 Python 3.10+ 和 Pillow。可在 Mac 上复判，无需 Proteus。每次指定全新输出目录。

```sh
python -m pip install Pillow
python prq.py native build/stm32f401/out/button/button.pdsprj --scenario examples/stm32f401/native/button.desktop.json --replay build/native/button -o out/button-review
python prq.py native build/native/terminal/f401-native.pdsprj --scenario examples/stm32f401/native/peripherals.desktop.json --replay build/native/peripherals -o out/peripherals-review
```

保留同目录固件及原始场景字节。复判首先比对 `native.trace.json` 中的工程、固件和场景 SHA-256，再按步骤重读 PNG、仿真时钟和串口字形。原 `native.report.json` 不参与判定。摘要能发现文件错配，证据来源还需核对采集环境。

## Windows 实采

准备 Proteus 8.17、Pillow、pywin32 和仓库引擎。录屏另需 PATH 上可用的 FFmpeg，包含 gdigrab 和 libx264。当前标定取自 Windows 主屏 1920×1080、100% 缩放、底部任务栏、最大化窗口。实采会移动鼠标并短时占用前台，请留出交互桌面。工程须引用一个同目录的 ASCII 文件名 `.hex`、`.elf` 或 `.axf`。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python -m pip install -e ./vendor/proteus-auto Pillow pywin32
python prq.py native build/native/terminal/f401-native.pdsprj --scenario examples/stm32f401/native/peripherals.desktop.json --video -o out/desktop-run
```

程序在新目录复制工程和固件，核对副本及运行窗口 PID，操作前核对前台进程、鼠标和画布控件。异常时释放按键并关闭本轮进程。等待仿真时间最多 110 秒墙钟时间。首次 12 秒或后续连续 5 秒读不到时钟会中止。`--video` 仅录制主窗口，10 帧/秒，无音轨，限 120 秒和约 60 MB，开始前需空闲 20 GiB。浮动终端另存 PNG。视频用于回看，定量判读使用逐步截图。

## 场景 v1

两份可运行配置见[按键电平](../examples/stm32f401/native/button.desktop.json)与[电位器及保护](../examples/stm32f401/native/peripherals.desktop.json)。换工程、分辨率、界面主题或画布缩放后先对照原图复核位置。时钟、颜色或终端字体不匹配时需要重新标定识别器。

| 字段 | 规则 |
| --- | --- |
| `version`、`size` | 版本 `1`。尺寸为主屏原点至主窗口客户区右下角，本机 `[1920,1032]`。运行坐标以该截图左上角为原点。仪表放置脚本另用窗口客户区坐标。 |
| `toleranceMs` | 0 至 2000 ms。每步须在 `atMs` 至 `atMs + toleranceMs` 完成。`atUs` 和 `afterUs` 是动作或串口采集前后的仿真时间，精度受状态栏刷新限制。 |
| `probes` | 探针名映射到 `[x,y]`，取电平标记内部像素。红色为 `H`，蓝色为 `L`，其余颜色未知。纯串口场景用 `{}`。 |
| `steps` | 2 至 50 步。整数 `atMs` 严格递增，最大 120000。首末步骤均为观测。 |
| `click`、`press`、`release` | 动作步骤只填时间和一种操作，值为坐标。按住后在原点松开。每次操作后安排观测，确认输入相对上次观测发生变化，并断言对应输出。 |
| `input`、`expect` | 观测步骤中分别声明输入和输出探针的期望电平，二者不可复用同一探针。 |
| `uart` | 字段到字符串的精确匹配。`ADC` 和 `KEY` 是输入，其余指定字段为输出。只识别默认 450×250 终端的绿色 6×12 字形，支持大写字母、数字、空格、`=._+-`。只取最后一条非空行。字段缺失、重复键、无法解析或画面文字未更新均不采用旧行补齐。 |

每步保留 `frame-*.png`。操作与串口步骤另存 `after-*.png`，串口步骤还保留 `uart-*.png` 和 `.txt`。`checks.execution` 要求至少两个仿真时间递增的采样。`checks.function` 仅覆盖声明的输出。例如当前场景核对 `PWM_US`，OLED 的状态另见[兼容性记录](f401-compatibility.md)。

退出码 `0` 表示声明的断言通过，`1` 表示观测不符或输入、证据校验失败，`2` 表示环境或读写异常，`3` 表示证据不足。检查 `gaps`、`mismatches` 或 CLI 的 `error`。需要新断言时修改场景并重新采集，旧记录仍绑定旧场景。
