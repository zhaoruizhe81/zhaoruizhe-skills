# F1–F2 验收记录 · 更换 AT89C51 固件

在 Mac 和 Windows 上各跑了四组。使用相同版本的 uCsim 0.9.12，保留 Windows 的 [VCD 文件模式补丁及构建说明](../f0/README.md)。每次先校准引擎，再用独立进程从 `0000h` 冷启动受测程序。全过程无需 Proteus、器件库、Pillow 或桌面窗口。

## 实测

| 输入 | 执行结果 | 自检结果 | 退出码 | 原始报告 |
| --- | --- | --- | --- | --- |
| 清单中的主固件 | 6,000,001 µs，3,004,384 条指令 | 通过。443 µs 时 `FE`，251,379 µs 时 `FD`，八位扫完于 2,008,002 µs 回到 `FF` | 0 | [Mac](mac/main/firmware.report.json) · [Windows](windows/main/firmware.report.json) |
| `--hex` 指向恒定输出固件 | 6,000,001 µs，3,000,065 条指令 | 失败。390 µs 时 `FE`，255,390 µs 截止仍未变为 `FD` | 1 | [Mac](mac/constant/firmware.report.json) · [Windows](windows/constant/firmware.report.json) |
| [乱序、带空洞的 8 字节程序](../../tests/fixtures/sparse.hex) | 10,000 µs，5,000 条指令。复位跳到 `0100h`，3 µs 时 P3 变为 `AA` 并保持 | 未要求 | 0 | [Mac](mac/sparse/firmware.report.json) · [Windows](windows/sparse/firmware.report.json) |
| 主固件只运行 100 ms | 100,000 µs，50,141 条指令 | 待验。记录到 `FE` 时还未覆盖自检窗口 | 3 | [Mac](mac/short/firmware.report.json) · [Windows](windows/short/firmware.report.json) |

四组的 ROM 回读摘要、停止 PC、时钟计数、指令数、端口读值与结论跨平台一致。两端的原始 VCD 换行符不同，统一换行后，四组受测波形及校准波形逐字节相同。每份 `vcdSha256` 对应本机原始文件。校准得到 Timer 0 标记宽 10,006 µs、P3 脉宽 10 µs，同值重复写入没有额外边沿。边沿时间较写指令结束早 1 µs。

## 复跑

从仓库根目录运行。把 `--sim` 替换为本机可执行文件路径，Windows 使用 `ucsim_51.exe`。仓库只保留脚本和证据，引擎单独构建。每次使用新目录。

```sh
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --check-startup -o out/main
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --check-startup --hex examples/e1_key/firmware/constant.hex -o out/constant
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --hex tests/fixtures/sparse.hex --duration-ms 10 -o out/sparse
python -B -S scripts/run_8051.py examples/e1_key/manifest.json --sim /path/to/ucsim_51 --check-startup --duration-ms 100 -o out/short
```

`--hex` 相对于当前目录解析，省略时读取相对清单目录的 `mcu.firmware`。默认仿真 6000 ms。`--check-startup` 检查复位后 2.5 秒内的 P3 顺序 `FF FE FD FB F7 EF DF BF 7F FF`，从 `FE` 到后续每一步的间隔须为 245–255 ms，窗口内不能多出跳变。按键全程释放。固定固件的 K2 另见 [F0 实验](../f0/README.md)，独立 JSON 按键场景见 [M4a 验收记录](../m4a/README.md)。

## 如何读报告

- [执行入口](../../scripts/run_8051.py)把 `checks.offlineExecution` 和 `checks.offlineFunction` 分开。退出码 `0` 表示本次要求的检查均通过，`1` 表示输入无效或自检失败，`2` 表示调用或文件环境异常，`3` 表示模型未覆盖或证据不足。没有请求自检时，`offlineFunction` 保持 `untested`。按键和 Proteus 原生结果也保留 `untested`。
- [原始 HEX](mac/main/source.hex)保留输入字节。[装载器](../../proteus_compose/ihex.py)按地址校验后生成[重放 HEX](mac/main/run/input.hex)。运行记录含启动前的 4 KiB 回读，空洞预期为 `FF`。[控制命令](mac/main/run/run.sim)、[VCD](mac/main/run/pins.vcd)、[提取的边沿](mac/main/run/observed.json)与[校准证据](mac/main/calibration/observed.json)均可独立核对。
- [执行条件](../../proteus_compose/firmware.py)限清单 v1、AT89C51、12 MHz、经典 12T、P1.0–3 低有效四键和 P3 低有效八灯。每机器周期为 1 µs。`step` 停在指令边界，允许截止时刻后最多 4 µs。主机 30 秒时限和 16 MiB 波形上限用于中止异常运行。检查复位、结束 PC、指令计数、CPU 与波形终点及 P1/P3 最终读值。
- [静态检查](../../proteus_compose/mcs51.py)遍历分支两侧，实际不会执行的分支也可能触发限制。当前只校准 Timer 0 模式 1。中断、串口、MOVX、MOVC、动态跳转等暂列待验。静态检查无法证明栈返回地址和全部运行时路径正确。数字端口记录也不检验实际电流或原生工程接线。

运行 `python -B -m unittest discover -s tests`，Windows [110 项通过](windows/tests.txt)，Mac 109 项通过，跳过 1 项依赖真实 Proteus 库的测试。[装载测试](../../tests/test_ihex.py)及[执行反例](../../tests/test_firmware.py)无需安装 uCsim。两端另跑 [F0](../../scripts/f0_probe.py) 均通过，Mac 与原有四份 F0 正式波形逐字节相同。
