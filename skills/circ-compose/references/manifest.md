# 清单与测试向量

清单是 UTF-8 JSON 对象。顶层必填 `design`，可选 `steps`。重复键、未知字段、布尔值冒充整数都会失败。路径相对清单解析，输出路径相对命令工作目录解析。编辑器可用 [JSON Schema](../schemas/manifest.schema.json) 检查结构。执行 `python3 "$S/scripts/circq" validate manifest.json` 进一步检查引用、引脚、位宽和测试行。`source` 会读取原件，在临时副本上检查拟合并的接口。实际布线、原生加载与仿真留给 `compose`。

```json
{
  "design": {"kind":"logic", "name":"half_adder", "inputs":["A","B"],
             "outputs":{"S":"A ^ B", "C":"A & B"}},
  "steps": [
    {"in":{"A":0,"B":0}, "expect":{"S":0,"C":0}},
    {"in":{"A":0,"B":1}, "expect":{"S":1,"C":0}},
    {"in":{"A":1,"B":0}, "expect":{"S":1,"C":0}},
    {"in":{"A":1,"B":1}, "expect":{"S":0,"C":1}}
  ]
}
```

## `design` 字段

| `kind` | 其余必填字段 | 接口与语义 |
|---|---|---|
| `logic` | `name`, `inputs`, `outputs` | 一位输入名数组，输出名到布尔表达式的映射。按 `~`、`&`、`^`、`\|` 的优先级计算，支持括号。`AB` 是一个变量，写与运算用 `A & B`。 |
| `adder` | `width` | 1–32 位逐位进位。输入 `A B Cin`，输出 `S Cout`。`Cin`、`Cout` 各 1 位。 |
| `counter` | `width` | 1–32 位。输入 `clk en clr`，输出 `Q`。上升沿同步清零优先，其次使能加一，否则保持。 |
| `ram` | `addressBits`, `chipWidth`, `banks`, `lanes` | 输入 `A Din WE OE clk`，输出 `Dout`。位宽范围与行为见 [存储器](memory.md)。 |
| `circuit` | `main`, `circuits` | 定义各层接口、元件实例、网络别名、切片和层次。详见 [通用电路清单](generic.md)。 |
| `source` | `file` | 现有 `.circ` 的路径。可选 `bus` 合并指定电路的一组输出，格式见 [定制电路](custom.md)。 |

除 `source` 外均接受 `spacing`，可选 `compact`、`normal`、`roomy`。RAM 默认 `compact`，其余默认 `roomy`。电路和端口用 ASCII 字母开头，后续用字母、数字或单个下划线分隔词。引脚命名不能仅靠大小写区分，引用时大小写须一致。`logic` 输入名避开 `true/false/and/or/xor/not` 的所有大小写组合，表达式中仍能用常量和运算符。

## 按连接表建电路

[alu4.json](../examples/alu4.json) 中，`add.out` 和 `both.out` 分别命名为 `sum`、`mask`，接入 `pick.in0`、`pick.in1`。`Sel=0` 时取和的低四位，`Sel=1` 时取按位与。每个 `instances` 项指定 `id`、`type` 或子电路 `circuit`、输入映射 `in`。`outputs` 声明每个输出的 `width` 和信号来源 `from`。端口名以 [3.9.0 端口表](../schemas/ports-3.9.0.json) 为准。`A[3:1]` 取第 3 到第 1 位，两端都包含。重复实例用 `repeat` 和从 0 开始的 `{i}`。

## `steps` 的时间语义

- 每行 `in` 必须给出主电路全部输入，取值为位宽内的无符号十进制整数。没有隐含输入、时钟或行间复位。一次运行共享状态，每行一起设置输入并传播到稳定。
- `expect` 可只检查部分输出，准备行可省略。提供 `steps` 时至少有一条断言。整数按无符号值比较，整条总线未知时可用等宽的 `"UUUUUUUU"`。`U` 表示未知，独立出现时不足以证明三态门关闭。`E` 和振荡直接失败。
- `--steps` 接收独立数组文件，覆盖 `compose`、`export` 的清单向量。`simulate`、`probe`、`trace` 允许所有行都省略 `expect`，此时只观察输出。它们的 `--circuit` 选择[独立仿真的电路定义](tracing.md)，向量按该层引脚填写。`verify`、`compose` 的 `--circuit` 仅指定 PNG 的电路，仍按主电路验收。

```bash
python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["steps"]))' manifest.json > rows.json
python3 "$S/scripts/circq" verify result.circ --steps rows.json
```

给进位加法器算 `total=A+B+Cin`，低 `width` 位为 `S`，高位为 `Cout`。计数器要覆盖清零、暂停、连续上升沿与回卷。小型组合电路可穷举，存储器选边界和有区分度的数据，避免把输入空间全部展开。
