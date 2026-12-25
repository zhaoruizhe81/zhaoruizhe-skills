# 查询和使用元件

从`circ-compose` 的上一级目录运行。两条查询只依赖 Python 标准库，读取清单校验与生成共用的 [3.9.0 端口表](../schemas/ports-3.9.0.json)。

```bash
Q=circ-compose/scripts/circq
python3 "$Q" components
python3 "$Q" describe DFlipFlop
python3 "$Q" describe ROM
```

`components` 返回 `version` 和按清单类型名索引的 `components`。`describe ROM` 返回其中的 `components.ROM`。类型名区分大小写，未知类型返回非零退出码。

- 用 `type` 填实例类型，用 `inputs` 的键填写 `in`，用 `实例名.输出端口` 引用 `outputs`。所有输入都要接线，固定电平可以填整数。`{i}` 从 0 编号。
- `parameters` 列出实例参数的默认值、范围或枚举。`requiredParameters` 列出除 `id`、`type`、`in` 外必填的字段。参数与 `in` 同级。可选的 `repeat` 及引用规则见[通用清单](generic.md)。
- `semantics` 说明有效电平、时序和端口宽度的计算规则。`lib`、`name`、`attrs`、`ports` 用于核对原生器件、固定属性和底层端口映射。例如 `DFlipFlop` 的清单输入 `d` 对应 toolkit 的 `D`，`ROM` 的 `dout` 对应 `p1`。

## 常用实例

下列每个对象都可放入 `instances`。按题意声明对应的输入引脚。这里的 `Addr`、`A` 和 `B` 分别为 2、8 和 8 位，`Distance` 为 3 位，其余引脚均为 1 位。

```json
[
  {"id":"ff", "type":"DFlipFlop", "in":{"d":"D", "clk":"Clk", "reset":"Reset", "preset":0}},
  {"id":"dec", "type":"Decoder", "selectBits":2, "in":{"sel":"Addr", "en":"Enable"}},
  {"id":"cmp", "type":"Comparator", "width":8, "mode":"twosComplement", "in":{"a":"A", "b":"B"}},
  {"id":"sh", "type":"Shifter", "width":8, "shift":"ar", "in":{"a":"A", "dist":"Distance"}},
  {"id":"rom", "type":"ROM", "addressBits":2, "width":8, "contents":[14,27,201], "in":{"addr":"Addr"}}
]
```

| 类型 | 参数与观测要点 |
|---|---|
| `DFlipFlop` | 固定 1 位。`trigger` 默认 `rising`，可选 `falling`。异步 `reset` 和 `preset` 均高有效，同时为 1 时清零。令 `Reset=0`，先在低电平准备 `D`，再给上升沿，观察 `ff.q` 和反相的 `ff.nq`。 |
| `Decoder` | `selectBits` 取 1–5，默认 1。示例有 `dec.out0` 至 `dec.out3` 四路输出。`Enable=1, Addr=2` 时仅 `dec.out2` 为 1。`Enable=0` 时全部为 0。常开时把 `en` 接整数 1。 |
| `Comparator` | `mode` 默认 `unsigned`。`A=255, B=1` 时无符号比较得到 `cmp.gt=1`，示例的补码模式得到 `cmp.lt=1`。相等时 `cmp.eq=1`。 |
| `Shifter` | `shift` 默认 `ll` 逻辑左移。另有 `lr` 逻辑右移、`ar` 算术右移、`rl` 循环左移、`rr` 循环右移。`dist` 宽度为 `max(1, ceil(log2(width)))`。示例中 `A=129, Distance=1` 得到 `sh.out=192`。 |
| `ROM` | `addressBits` 取 2–16。`contents` 从地址 0 起顺序填写 1 至 `2^addressBits` 个无符号整数，每个值必须小于 `2^width`。示例中地址 2 读出 201，地址 3 读出 0。 |

比较器、移位器和 ROM 的 `width` 均为 1–64，默认 1。`validate` 会检查实际端口、位宽、ROM 容量和单字上限。检查功能时用带独立预期的 `steps` 执行 `compose`。
