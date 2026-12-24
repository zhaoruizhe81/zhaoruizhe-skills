# 四键八灯离线验收

Mac 和 Windows 各在新目录运行三轮。每轮 10 个正常场景通过，3 份错误固件按预期失败，3 种证据缺口判为待验。共 96 次冷启动，逐次复判 96 次，结论全部一致。两端的输入摘要、标准化轨迹、各项判定与首次偏差一致，原始 VCD 统一换行后逐组相同。两端的总表见 [Mac](mac/summary.json) 和 [Windows](windows/summary.json)。

## 复判与重跑

在仓库根目录用 Python 3.10+ 运行。第一条用已有记录复判，不调用 uCsim。第二条重新运行全组，需将 `--sim` 后的路径换为本机 [uCsim 0.9.12](../f0/README.md) 可执行文件，Windows UCRT 版需要该文档中的 VCD 补丁。两条命令均写新目录。

```sh
python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --electrical build/offline/220/e1_key.electrical.json --replay build/m4a/mac/1/k2 -o out/k2-review
python -B -S scripts/accept_simulate.py --sim /path/to/ucsim_51 --electrical build/offline/220/e1_key.electrical.json -o out/all-scenarios
```

单独重跑可参考[示例](../../examples/e1_key/README.md#simulate)与[场景定义](../../references/offline-8051.md#contract)。重新采集时，每个用例目录保存输入、`command.json`、原始 [VCD](mac/1/k2/run/pins.vcd)、命令日志、[事件轨迹](mac/1/k2/trace.jsonl)、[报告](mac/1/k2/simulate.report.json)和[复判结果](mac/1/k2/replay/simulate.report.json)。复判依据规范化轨迹重新计算断言，原运行的校准和引擎日志留在原目录。

## 实测时序

模型为 AT89C51，12 MHz、12T，按键和灯均低电平有效。以下单键场景在仿真第 3 秒按下，100 ms 后释放。首响应以引脚实际生效时刻为起点。单步容差为 250 ± 5 ms，首响应限时 30 ms。

| 按键 | P3 行为 | 首响应 | 完整周期 |
| --- | --- | ---: | ---: |
| [K1](mac/1/k1/simulate.report.json) | 正向流水，八步回到 FE | 11.686 ms | 2007.524 ms |
| [K2](mac/1/k2/simulate.report.json) | 反向流水，八步回到 7F | 11.691 ms | 2007.532 ms |
| [K3](mac/1/k3/simulate.report.json) | AA、55 交替 | 11.690 ms | 501.858、501.846 ms |
| [K4](mac/1/k4/simulate.report.json) | 00、FF 全闪 | 11.695 ms | 501.860、501.848 ms |

[静置](mac/1/idle/simulate.report.json)时自检结束后持续熄灯。[切换](mac/1/switch/simulate.report.json)时 K2 长按一秒，反向流水持续运行。组合按键覆盖[转为单键](mac/1/combo/simulate.report.json)与[同时释放](mac/1/release/simulate.report.json)。[2 ms 短脉冲](mac/1/pulse/simulate.report.json)只被 CPU 读到一次，未触发流水。[抖动](mac/1/bounce/trace.jsonl)时六次读值为 `FE FF FE FF FE FE`，末两次稳定后才启动。

## 故障检出

| 固件 | 首次偏差（从复位算起） | 判据 |
| --- | ---: | --- |
| [恒定输出](mac/1/constant/simulate.report.json) | 255.390 ms | 等待 FD 超时，仍为 FE |
| [K2 方向错误](mac/1/wrong_dir/simulate.report.json) | 3011.692 ms | 预期 7F，实测 FE，差异位为 0 和 7 |
| [定时减半](mac/1/half_time/simulate.report.json) | 126.379 ms | 提前从 FE 变为 FD，最早允许 245.443 ms |

方向与定时反例由 [Keil 构建脚本](../../scripts/build_negative.py)生成，见[编译记录](compile.json)。[验收脚本](../../scripts/accept_simulate.py)另做三次故障注入。[输入失效](mac/1/disconnected/simulate.report.json)屏蔽了外部拉低指令。[截断](mac/1/truncated/simulate.report.json)和[未知电平](mac/1/unknown/simulate.report.json)只改动判定器收到的轨迹，原生 VCD 仍完整。这三个测试均保留已通过的静置断言，其余受影响项为 `untested`。

## 适用范围

`python -B -m unittest discover -s tests` 在 Windows 上 154 项全部通过。Mac 上 153 项通过，跳过一项需要 Proteus 器件库的测试。离线场景只验证上述模型与数字端口。CPU 读取探针按规范化固件摘要启用，仅覆盖示例主程序。更换 HEX 后仍可检查引脚，`requireReads` 缺证据时返回待验。此轮未在 Proteus 窗口触发按键，也未测量实际电流。八灯全亮仍需复核 [P3 负载风险](../../references/offline-erc-svg.md#example)。
