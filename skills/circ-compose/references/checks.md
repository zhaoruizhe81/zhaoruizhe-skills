# 验收与排障

`circq` 成功时标准输出为 JSON，退出码 0。执行或检查失败时诊断写到标准错误，退出码 1。命令行用法错误为 2。`compose` 要求 `-o` 指定新的 `.circ`，`--png` 也要求新路径。`verify` 仅重存临时副本，可单独输出图。输出目录需要支持硬链接。`doctor` 看各项版本状态，`patch` 预览看 `ready`，`diff` 看 `changed`，这些命令执行成功时仍可报告问题或差异。

| 能确认的事 | 看什么 | 仍需确认 |
|---|---|---|
| 工程结构 | `inspect` 的版本、主电路、库、端口和元件数 | XML 可解析并不保证能打开。元件数按定义统计，计算实际芯片数要乘实例数。 |
| 原生回读 | `native=reopened`，`structure=passed`，主电路、各层接口和元件计数一致，无位宽冲突 | 原生重存会拆线，核对端口分组用 [diff](editing.md)。 |
| 静态连接 | `connectivity=passed`，检查所有层，包含向量未断言的输出 | 被动元件或自定义器件几何未知时检查 `unknownGeometry`。`unchecked` 表示证据不足。 |
| 运行行为 | `simulation=passed`，列出 `steps` 行数、`assertions` 断言数和关键输入 | 只覆盖所测步骤。缺断言时为 `unchecked`。 |
| 覆盖情况 | `coverage.asserted` 是各输出断言次数，`unasserted` 为漏测输出，`distinctInputs` 是不同输入组合数 | 另查[未接线输入、未翻转位和未测控制分支](coverage.md)。同一输入可能对应不同历史状态。 |
| 图面质量 | `layout.byCircuit` 分层统计。`raw` 为按引脚朝向复核后的条数，`unique` 按电路、类型、位置、消息去重，`crossings` 是交叉点总数，`wireLength` 是导线长度之和。原始标签告警保存在 [`layout.toolkitLabelWarnings`](layout.md#引脚标签与原始证据) | 实际查看本次 `png` 或 `images`，核对标签、总线分支和交点。`visual` 保持 `unchecked`，另记人工检查结果。 |
| 编辑与演示 | 目标 GUI 打开副本、进入子电路、操作输入、保存并重开 | 只跑无头检查时，GUI 编辑与其他版本均列为待验。 |

## 定位故障

```bash
python3 "$Q" inspect input.circ
python3 "$Q" lint input.circ
python3 "$Q" simulate input.circ --steps rows.json
python3 "$Q" trace input.circ --output Y --steps rows.json
python3 "$Q" verify input.circ --steps rows.json --png main.png
```

`lint` 只做静态检查。`simulate` 按原顺序传播所有输入，报告的 `trace` 数组逐行记录 `in`、`actual`、`expect`、`errors`。断言不符时退出 1，完整 JSON 在标准错误，`firstFailure.step` 从 1 开始。仅观察时可以省略所有 `expect`，此时 `simulation=unchecked`。结构错误、振荡等可能在产生完整轨迹前直接终止。

旧工程可先用 `simulate --circuit` 单测定义，再按[实例路径](tracing.md)用 `trace` 从输出回查驱动，用 `probe` 对照两处实例。缺少内部预期时仅记录依赖和实测值。`validate` 对通用清单逐端口检查[组合反馈](networks.md)，已有 `.circ` 即使原生重开成功，也可能在首次传播时振荡。

- `floating-input`、`dangling-wire`、`merged-junction`、`unlabeled-tunnel` 会阻止发布。先从诊断中的电路、引脚和坐标沿上游找驱动。断线输出即使恰好读到预期 `U` 也会失败。
- `Width mismatch` 先看电路名、坐标和两侧宽度，沿 Splitter 分段、子电路端口和 Tunnel 标签查。`multiple-drivers` 检查是否直接并联了普通输出，三态门还需验证使能互斥。
- `step N … expected … got …` 从最后一次确定状态重放。对照输入有效电平和时钟边沿，先查单组，再查组选择。`U` 可能来自悬空、未初始化或主动禁驱动，`E` 要检查冲突。
- `no room for a tunnel` 或交叉过多时，把重复单元拆成子电路，减小单层扇出，尝试另一档 `spacing`。改完重新渲染和复验。四组 RAM 的默认布局仍有较多交叉，报告里宜同时放 `Memory`、`Bank` 两张图。
- 遇到旧文件冲突，换本次的新输出目录。留存命令退出码，JSON 重定向到新报告文件。命令失败时即使上次的 `.circ`、PNG 还在，也不引用它们作本次证据。

## 分层出图与归档

```bash
python3 "$Q" render memory.circ --circuit Bank -o bank.png
python3 "$Q" render memory.circ --all -o layers
python3 "$Q" export memory.circ --steps rows.json -o delivery.zip
```

`render` 默认画主电路。`--all` 为每个电路定义各画一次，按 `images` 里的路径取图。`export` 接受清单或 `.circ`，仅归档本次生成的 `result.circ`、`report.json`、`manifest.json`、有向量时的 `rows.json` 和所选 PNG。`--images all` 为默认，另可选 `main` 或 `none`。写出前回读成员名并检查 CRC。旧工程的归档清单指向包内结果，避免重放时再次改动原件。要复核包内实际接线，解压后运行 `verify result.circ --steps rows.json`。模板重建时按报告里的 `selectedLayout` 另传 `--layout`。

实验报告要区分静态原理图和运行截图。截图应能看清选中的电路、输入和对应输出。RAM 可在写入后进入相应实例，查看芯片内容，注明组号、片内地址、数据分片与读回值。
