# F0 验收记录 · 8051 离线按键实验

**采用 uCsim 0.9.12 作为下一阶段的外部执行引擎。** Mac 使用上游源码，Windows UCRT 构建需要一行 VCD 文件兼容补丁。两端各冷启动三次，正式记录见 [Mac 报告](mac/f0.report.json)和 [Windows 报告](windows/f0.report.json)。每端九组 `observed.json` 和四份 `pins.vcd` 在统一换行后跨平台一致。总报告仅平台、架构、Python 版本、引擎路径及二进制摘要不同。

本次执行的是两份固定的 [Keil HEX](../../examples/e1_key/firmware) 和[独立校准程序](../../scripts/f0_calibration.py)，采用 51 CMOS、12 MHz、12T 数字模型。没有启动 Proteus。与[原生上电画面](../README.md#上电采样)只比较主组和对照组各四个采样点，均吻合。F0 只测 K2，后续四键和组合输入的离线结果见 [M4a 验收记录](../m4a/README.md)。

## 实测结果

| 试验 | 观察与判定 |
| --- | --- |
| [无按键](mac/idle/observed.json) | 正向扫过八位，2.008002 s 熄灯，至 6 s 保持 `FF` |
| [按下与释放 K2](mac/k2/observed.json) | 计划 3 s 按、3.1 s 松，实际各晚 1 µs、2 µs。P1 从 `FF` 到 `FD` 再回 `FF`，锁存值始终为 `FF` |
| [K2 原始波形](mac/k2/pins.vcd) | 从引脚拉低算起 11.691 ms 后出现 `7F`，随后 `BF DF EF F7 FB FD FE 7F`。松开后继续反向流水，步间隔 250.926–250.954 ms，整圈 2007.532 ms，满足首响应 ≤ 30 ms 和步间隔 250 ± 5 ms |
| [恒定输出反例](mac/constant/observed.json) | 同一自检判定在 255.390 ms 截止时应见 `FD`，实际仍为 `FE`，持续到 6 s。反例按预期失败，F0 实验通过 |
| [脉冲和 Timer 0](mac/calibration/observed.json) | [写断点](mac/write-audit/observed.json)记录 5、10、15 µs 三次写入，VCD 记录 4、14 µs 两个边沿。相对指令结束早 1 µs，10 µs 脉宽完整，同值写入无额外跳变。Timer 0 计数 10000 次，含轮询与指令开销的标记宽度为 10006 µs |

**采样方式会影响程序。** 在校准程序中，外部拉低 P1.0 后普通读取应为 `FE`。直接记录 P1 寄存器和给 P1 设置读断点均使首读变成 `FF`。正式轨迹只记录 `port1_value`、`port3_value`，用 `info hw port[1]` 分别检查外部驱动、引脚和锁存器。另起进程在 `MOV A,P1` 下一条指令 `0013h` 取指时检查累加器，按下后连续两次读到 `FD`，松开后读到 `FF`。这些断点不参与主波形调度。

## 复跑

在仓库根目录运行。`--sim` 指向已构建的可执行文件，`-o` 指向新目录。Python 只用标准库。脚本校验两份 HEX 的 SHA-256，固件变动后须重新核对指令地址和基准。

```sh
python3 -B -S scripts/f0_probe.py --sim /path/to/ucsim_51 -o out/f0-mac
python3 -B -S -m unittest discover -s tests -p 'test_f0*.py'
```

```powershell
python -B -S scripts/f0_probe.py --sim 'C:\Tools\ucsim\ucsim_51.exe' -o out/f0-windows
```

[实验脚本](../../scripts/f0_probe.py)每次启动九个独立实验进程，保存 `input.hex`、`run.sim`、`console.log` 和 `observed.json`。`f0.report.json` 记录引擎参数、摘要和汇总结论。退出码 `0` 表示正反例均符合预期，`1` 表示实测结果违反断言，`3` 表示环境、固件基准或证据不足。无引擎也能运行上面的九项单元测试。Mac 全量回归 `python3 -B -m unittest discover -s tests` 共 84 项，83 项通过，跳过 1 项真实器件库测试。Windows 本轮只运行了九项 F0 单元测试，全部通过。

## 构建外部引擎

两端使用同一份 [uCsim 0.9.12 源码包](https://codeload.github.com/danieldrotos/ucsim/tar.gz/refs/tags/ucsim_0.9.12)，SHA-256 为 `6ad2fea9a43dc1238832b71e4876d0ca61b1c33d39e0042dd198f822fd58c078`。引擎单独构建，仓库不含模拟器二进制。以下命令在解压后的源码根目录执行。

Mac 使用 GNU Make，产物为 `src/sims/s51.src/ucsim_51`。

```sh
./configure --disable-serio --disable-dlso CXXFLAGS='-O1 -g0'
gmake -j2 PKGS=s51.src APPS=
```

Windows 使用 WinLibs UCRT g++ 与 MSYS2 Bash、make、bison、m4、flex。原版以 `we` 打开 VCD 文件，日志显示 `Invalid argument`，尽管子进程返回 0，脚本仍将其判为[待验，退出码 3](windows-stock/f0.report.json)。在单独的源码副本中应用[补丁](../../scripts/ucsim-0.9.12-windows-vcd.patch)，仅将输出文件模式换为 `w`，CPU 和定时器逻辑保持原样。产物为 `src/sims/s51.src/ucsim_51.exe`。

```sh
git apply /path/to/proteus-compose/scripts/ucsim-0.9.12-windows-vcd.patch
./configure --disable-serio --disable-dlso --disable-feapp CXXFLAGS='-O1 -g0'
make -j4 PKGS=s51.src APPS=
```
