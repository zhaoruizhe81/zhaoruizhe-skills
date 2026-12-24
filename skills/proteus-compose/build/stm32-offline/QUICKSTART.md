# STM32F103 离线验证包

解压到独立目录，从包含 `prq.py` 的目录执行。使用 Python 3.10+。每次指定新输出目录，以下命令不启动 Proteus。

## 复判一组串口、I²C 和 SPI 记录

```sh
python -S prq.py simulate examples/stm32/lab/bus.manifest.json --scenario examples/stm32/lab/bus.json --replay build/stm32-offline/windows/1/bus -o out/bus-review
```

打开 `out/bus-review/simulate.report.json`，检查 `exitCode` 为 0 且 `evaluation.results` 六项通过。串口应答最后一个字节为十六进制 `5A`，I²C 读回 `BE EF`，SPI 读回 `36 C3`。固件写入 RAM 的三个值也会逐一核对。

## 复判整套记录

```sh
python -S scripts/accept_arm.py --review build/stm32-offline/windows -o out/review
```

应看到 `17 positive, 33 negative, replay checked`。正例包含三轮采集。反例要求特定断言失败并指出首次偏差。故障注入用例另检查程序写入的错误状态。原始输入、轨迹和报告保存在 `build/stm32-offline/windows`。

## 重新执行 ARM 程序

```sh
python -m pip install unicorn==2.1.4
python prq.py simulate examples/stm32/pll.manifest.json --scenario examples/stm32/scenarios/pll.json -o out/new-pll
python scripts/accept_arm.py -o out/new-all
```

本包提供 STM32F103C8T6 与 Blue Pill 的离线运行代码、固件、声明和 Windows 留存轨迹。按需查阅 `examples/stm32/lab/`、`examples/stm32/hal/`、`examples/stm32/scenarios/` 和 `references/stm32-offline.md`。换用自己的 HEX、ELF、AXF 时，以 `--firmware` 指定程序并按实际操作修改场景。此包聚焦 `simulate`，其余命令、原生工程验证、Mac 原始记录和完整文档见开发目录。

时钟与外设是软件模型，每条指令按一个 HCLK 推进，事件按微秒记录。电气特性、机械响应及 Proteus 原生运行需要独立证据。
