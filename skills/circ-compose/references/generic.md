# 通用电路清单

需要自己指定器件、端口和连线时用 `kind: circuit`。从`circ-compose` 的上一级目录运行下面的命令。[四位 ALU](../examples/alu4.json) 在 `Sel=0` 时输出 `A+B` 的低四位，在 `Sel=1` 时输出 `A & B`。例如 `A=5, B=3` 时分别得到 8 和 1。

```bash
S=circ-compose
out=$(mktemp -d ./alu.XXXXXXXX)
python3 "$S/scripts/circq" validate "$S/examples/alu4.json"
python3 "$S/scripts/circq" compose "$S/examples/alu4.json" -o "$out/alu.circ" --png "$out/alu.png"
```

`validate` 只用 Python 标准库检查这类清单和向量，顶层 `pins` 按 `[名称, 方向, 位宽]` 列出主电路接口，`circuits` 列出各层接口、实例展开数和网络位宽。[JSON Schema](../schemas/manifest.schema.json) 供编辑器校验六类清单结构。跨字段关系、展开后的名称、端口和位宽由 `validate` 检查。`compose` 才会自动布局、原生重开、验证 [steps](manifest.md) 并按需出图。

## 声明和连线

`design.main` 指向 `design.circuits` 中的一个名称。每层必填 `inputs`、`outputs` 和 `instances`，可加 `nets`。定义顺序不影响引用。`design.spacing` 可选 `compact`、`normal` 或默认的 `roomy`。名称用 ASCII 字母开头，后接字母、数字或分隔词的单下划线。引用区分大小写，同层引脚和实例各自避免仅大小写不同的重名。

- `inputs` 把引脚名映射到 1–64 位的宽度。`outputs` 为每个输出写 `width` 和信号源 `from`，至少一个输出。
- `instances` 每项填唯一 `id`，用 `type` 选内置元件，或用 `circuit` 选子电路。`in` 把每个输入端口接到一个信号源。实例输出按 `id.端口名` 引用，允许扇出。用无符号整数直接接常量，位宽随接收端，超宽时报错。
- `nets` 把局部网络名映射到输入引脚、实例输出或另一网络，可附切片。例 `"low":"add.out[3:0]"`。普通别名不保证在画布上显示。多个三态门共用同一网络时写 `"BUS":{"drivers":["a.out","b.out"]}`，测试要求见[共享总线](networks.md)。
- `D[0]` 取最低位，`D[5:2]` 取第 5 至 2 位，包含两端。取网络的切片时，下标相对该网络。切片和拼接由原生 Splitter 实现。要明确分支位宽可放置 `Splitter` 或 `Merge`。
- `repeat` 取 1–256。按 0 至 `repeat-1` 将 `id` 和 `in` 中信号源字符串里的 `{i}` 替换为十进制序号。展开后的普通实例按实际名字引用，不求值表达式。

以下清单通过两个一位子电路把 `D` 的两位分别取反。`pack` 的 `s0` 是低位，即使在 JSON 中调换 `s0` 和 `s1` 的书写顺序也一样。

```json
{
  "design": {
    "kind":"circuit", "main":"Top",
    "circuits": {
      "Top": {
        "inputs":{"D":2}, "outputs":{"Y":{"width":2,"from":"pack.comb"}},
        "instances":[
          {"id":"bit{i}", "repeat":2, "circuit":"Bit", "in":{"A":"D[{i}]"}},
          {"id":"pack", "type":"Merge", "widths":[1,1], "in":{"s0":"bit0.Q","s1":"bit1.Q"}}
        ]
      },
      "Bit": {
        "inputs":{"A":1}, "outputs":{"Q":{"width":1,"from":"flip.out"}},
        "instances":[{"id":"flip","type":"NOT","in":{"in":"A"}}]
      }
    }
  },
  "steps":[{"in":{"D":1},"expect":{"Y":2}}]
}
```

## 3.9.0 元件端口

[版本表](../schemas/ports-3.9.0.json) 供校验和生成共用。普通数据端口按 `width` 连接，默认 1 位。所有输入都要显式连接，控制信号和进位各 1 位。

| `type` | 输入 | 输出 | 参数和语义 |
|---|---|---|---|
| `AND`、`OR`、`XOR`、`NAND`、`NOR`、`XNOR` | `in0`、`in1` 等 | `out` | `inputs` 指定 2–32 路，默认 2。多输入异或沿用目标版本的原生门属性。 |
| `NOT`、`Buffer` | `in` | `out` | 按位取反或直通。 |
| `TriState`、`TriStateNot` | `in`、`ctrl` | `out` | `ctrl=1` 时分别直通或取反，低电平时停驱。 |
| `MUX` | `in0`、`in1` 等，`sel` | `out` | `inputs` 取 2、4、8、16、32，默认 2。`sel` 位宽等于路数的二进制对数，编号从 0 开始。 |
| `Adder` | `a`、`b`、`cin` | `out`、`cout` | 低位和与进位，不用进位输入时接整数 0。 |
| `Splitter` | `comb` | `s0`、`s1` 等 | `widths` 从低到高列出至少两组正位宽，合计至多 64 位，替代 `width`。 |
| `Merge` | `s0`、`s1` 等 | `comb` | `widths` 同上，按编号从低到高拼接。 |
| `Register` | `in`、`clk`、`en`、`clr` | `out` | 上升沿使能写，异步高电平清零。 |
| `RAM` | `addr`、`din`、`oe`、`we`、`clk` | `dout` | `addressBits` 为 2–16，`width` 为数据宽度，分离总线，异步读。 |
| `DFlipFlop` | `d`、`clk`、`reset`、`preset` | `q`、`nq` | `trigger` 选择上升沿或下降沿。 |
| `Decoder` | `sel`、`en` | `out0` 等 | `selectBits` 指定选择位数。 |
| `Comparator` | `a`、`b` | `gt`、`eq`、`lt` | `mode` 选择无符号或补码比较。 |
| `Shifter` | `a`、`dist` | `out` | `shift` 选择逻辑、算术或循环移位。 |
| `ROM` | `addr` | `dout` | 用 `addressBits`、`width` 和 `contents` 指定地址、数据位宽和初值。 |

RAM 显式使用 `databus=bibus`、`asyncread=true`。`p0=addr`、`p1=dout`、`p2=din`、**`p3=oe`、`p4=we`、`p5=clk`**。禁读时原生 RAM 可能保持上次数据，需要停驱时在 `dout` 后接 `TriState`，由设计决定 `ctrl` 是否同时屏蔽写周期。

完整参数、默认值和位宽规则见[元件查询](catalog.md)。校验会拒绝递归子电路、循环网络别名和跨层组合环。寄存器数据反馈可以跨时钟周期，异步清零与 RAM 异步读仍存在即时依赖。布线空间、禁读行为和电路功能以实际生成及仿真为准。
