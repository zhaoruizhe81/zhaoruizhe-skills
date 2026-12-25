# 分层仿真和内部观测

从工作目录执行，`Q` 指向技能的 `scripts/circq`。先 `inspect` 读各层引脚，再分别准备[逐行输入](manifest.md)。每条命令从新状态开始，保留同一命令内的输入历史。`testedCircuit` 是本次驱动的定义，`main` 始终保留原值。

```bash
python3 "$Q" simulate top.circ --circuit Cell --steps local.json
python3 "$Q" simulate top.circ --steps rows.json
python3 "$Q" trace top.circ --output Y --steps rows.json
python3 "$Q" probe top.circ --watch 'left/Q' --watch '(360,220)/(180,90):p0' --steps rows.json
```

`--circuit Cell` 独立驱动 Cell 定义。要看到顶层实际赋予不同实例的输入，驱动顶层，在 `--watch` 中写相对路径。每段使用工程里真实的元件标签或锚点 `(x,y)`，中间段必须为子电路实例。清单里的 `id` 和普通 `nets` 别名未必写进 XML。换过布局需重新取得坐标。未指明端口时默认 `p0`，例如 Register 的 Q，`p1` 到 `p4` 依次为 D、clk、clr、en。也可直接观测末段 `@(x,y)` 所在的物理端点，或给出同层 Tunnel 的标签。路径歧义或端口不存在时会报错。

`trace` 的 `--output` 取当前定义的输出引脚名。先找 `firstFailure.step` 对应的 `trace` 行。沿 `upstream.start` 查 `upstream.networks`，看 `drivers` 的 `component`、`path`、`port` 和 `inputs`。用 `sample` 在该行 `probes` 中查电平，用 `network` 继续上溯。`childOutput` 进入实例，`parentInput` 返回父层。三态门看 `ctrl`，选择器看 `sel`，寄存器结合前几行的时钟与写使能。可追加 `--watch` 观察对照实例。

这张图列出结构上的候选依赖，包含未选通分支、存储元件的数据输入和控制。标记 `passive` 的分线器表示被动连接，追踪到总线时按整段列出可能相关的分支。反馈和分线器会形成回边，按网络键去重。缺少内部预期时，采样值仅用于定位，不能单独证明器件故障。`probe`、`trace` 和 `simulate` 的输出断言失败均退出 1，报告写入标准错误。没有输出断言时为 `unchecked`。振荡或争用等原生错误会提前终止，保留报错行及前序输入。
