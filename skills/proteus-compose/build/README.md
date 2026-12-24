# 四键八灯实测记录

Windows，Proteus 8.17.37159。解压 [e1_key.zip](e1_key.zip) 后保留工程和 HEX 在同一目录。查看[预览](220/e1_key.preview.png)或[重建步骤](../examples/e1_key/README.md)。

## 工程与编辑

- [构建差异](acceptance.json)记录 220 Ω 改为 330 Ω 时仅 R1–R8 阻值变化。重复构建 220 Ω 版未见器件和接线差异。
- [主组](verification/5d92596e5cd44ab89c0bdbcbb7ed2641/verify.report.json)和[对照组](control/verification/864f6907eba94bae9df95395a558698c/verify.report.json)的工程摘要相同，SDF 均匹配 28 个器件、46 个归一化网络，ERC 零错误，原件摘要未变。每个报告同目录保留原始帧、仿真时间、SDF 与 ERC 截图。缺 HEX 的[反例](missing/verification/a53a6e773c0b44608ccb76d3e13bd4f9/verify.report.json)在打开前报错退出。
- [编辑副本](edit/edit.json)中将 R1 从 [220 Ω](edit/before.png) 改为 470 Ω，先用 Tools → Netlist Compiler 导出 `source.SDF`，再另存并关闭。[重开属性](edit/reopen.png)与[新网表](edit/edited470.SDF)均为 470 Ω。`source.SDF` 是改值后、另存前的记录。直接保存曾出现重开回退，建议保留导网表步骤。

## 上电采样

[引脚与时间拼图](p3-samples.png)上排为主固件，下排为恒定输出对照。按 P3.0 至 P3.7 读取红高蓝低，最低位对应 P3.0。两组时间均来自仿真状态栏。

| 固件 | 仿真时间（秒） | P3 十六进制 |
| --- | --- | --- |
| `e1_key.hex` | 0、0.20、0.45、0.65 | FF → FE → FD → FB |
| `constant.hex` | 0、0.20、0.40、0.60 | FF → FE → FE → FE |

主固件 SHA-256 为 `7e5a5f8503dbabba51d8bbb5deeed69feb1f84002780c846f573327989169721`。对照固件为 `04b366a1d2d0185d78d51aa01f2ef759192576da6e19b4c1ece1455e740386d6`。

CLI 只采帧，原始报告保留 `execution: untested`。复核已确认主固件上电前三个低电平位置依次变化。完整八灯周期和四键响应未测。Windows [40 项测试](windows-test.txt)及[底层测试](vendor-test.txt)通过。
