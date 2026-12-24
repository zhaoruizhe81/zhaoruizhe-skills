# 通用化第一阶段验收

[三个工程 ZIP](examples-v2.zip) 含三份 `.pdsprj` 和两份对应 HEX。解压后保持各子目录内文件相邻。清单、命令与复判方法见[使用指南](../../references/manifest-v2.md)。

## Windows Proteus 8.17

三例均通过生成后的严格回读。`verify` 打开副本后导出 SDF，原生网表与预期端点集合逐网一致，原生 ERC 均为 0，验收前后原件摘要一致。表中计数取自原生 SDF 的器件和归一化网络。

| 工程与图纸 | 器件 / 网络 | 原生报告 | 离线复核 |
| --- | --- | --- | --- |
| [计数器](out/counter/counter.pdsprj) · [SVG](out/counter/counter.svg) | 4 / 9 | [SDF 与 ERC](out/native/counter/5aac97490c3f4cb795dff079b18d7144/verify.report.json) | [两项引脚方向待验](out/counter/counter.erc.json) |
| [混合接线](out/mixed/mixed.pdsprj) · [SVG](out/mixed/mixed.svg) | 30 / 47 | [SDF 与 ERC](out/native/mixed/d71dcd6278fd45e486f100064daa3c26/verify.report.json) | [P3 负载告警，整片负载待验](out/mixed/mixed.erc.json) |
| [换脚](out/remap/remap.pdsprj) · [SVG](out/remap/remap.svg) | 8 / 39 | [SDF 与 ERC](out/native/remap/fe54441c78214403b7c8567cdc67ade6/verify.report.json) | [通过](out/remap/remap.erc.json) |

计数器 SDF 可见 `CLK1`、`2Hz` 和 `U1.CLK`。混合电路原有 47 个对象的器件、单元和属性不变，按旧端点比较的 46 组网络保持一致。新增 D1 与 R13 相隔 11 格，R13 旋转 90°。沿用的四键八灯支路仍有[负载估算风险](../offline/README.md)。本轮未测实际电流、计数序列、数码管显示或 Proteus 桌面按键操作。

## 换脚与兼容性

uCsim 0.9.12 加载 [mirror.hex](../../examples/remap/mirror.hex)。在 5,000 µs 拉低 P2.3，P1.5 在 5,002 µs 跟随。15,000 µs 释放后，P1.5 在 15,002 µs 恢复。两个场景各自在 Mac 和 Windows 得到相同的绑定与逐字节相同的 `trace.jsonl`。

| 场景 | 断言 | Mac | Windows |
| --- | --- | --- | --- |
| 按键、物理脚号与同网别名 | 5 / 5 | [报告](mac/press/simulate.report.json) · [轨迹](mac/press/trace.jsonl) | [报告](windows/press/simulate.report.json) · [轨迹](windows/press/trace.jsonl) |
| 同时驱动 P2、P3 并释放 | 3 / 3 | [报告](mac/pins/simulate.report.json) | [报告](windows/pins/simulate.report.json) |

Mac 上[复判 Windows 按键轨迹](replay-v2/simulate.report.json)通过。[v1 的 16 个场景](v1/summary.json)均符合预期，包含应失败和应待验的对照用例。[历史 K2 轨迹](replay-v1/simulate.report.json)复判通过。四键八灯 v1 SVG 与历史版本逐字节一致。

`python -B -m unittest discover -s tests` 共 199 项。Windows 全部通过，Mac 通过 198 项，跳过 1 项依赖本地 Proteus 器件库的测试。
