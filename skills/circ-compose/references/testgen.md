# 自动生成测试向量

从`circ-compose` 的上一级目录执行。`testgen` 检查清单，根据 `design` 计算期望值，输出可直接交给 `verify --steps` 的 JSON 数组。清单里原有的 `steps` 不参与期望值计算。生成向量只用 Python，重放需要 [固定版本的仿真环境](setup.md)。

```bash
S=circ-compose
Q="$S/scripts/circq"
out=$(mktemp -d ./run.XXXXXXXX)
python3 "$Q" testgen "$S/examples/adder.json" -o "$out/rows.json"
python3 "$Q" compose "$S/examples/adder.json" -o "$out/adder.circ"
python3 "$Q" verify "$out/adder.circ" --steps "$out/rows.json"
```

看最后一条命令的退出码和报告。四位加法器应得到 `native=reopened`、`simulation=passed`、`steps=512`、`assertions=1024`。单独生成 JSON 只能证明有可重放的向量。`verify` 每次从新仿真状态开始，文件内各行共享状态，时序测试要按原顺序整段重放。

## 生成规则和上限

| 设计 | 输入和期望值 | 覆盖限制 |
|---|---|---|
| `logic` | 按输入声明顺序从全 0 到全 1，首个输入为最高位。独立解析表达式，逐行检查所有输出。 | 最多 10 个输入、65,536 条输出断言。超限报错，单独做语法校验不受此限制。 |
| `adder` | `A+B+Cin` 除以 `2^width`，商为 `Cout`，余数为 `S`。 | 1–4 位穷举。5–32 位对每一位构造进位、连续低位全 1 的进位传播以及全 0、全 1 边界，每组均测 `Cin=0/1`。 |
| `counter` | 首次同步清零后检查计数、暂停、`en=clr=1` 的清零优先和连续计数。每拍先置低电平检查原值，再上升沿检查新值。初始准备行省略断言。 | 1–8 位连续计满一圈。9–32 位连续计数止于 256，未覆盖回卷。四位示例共 42 行、41 条断言，末两行 `15 → 0`。 |
| `ram` | 在每组测地址隔离、数据位、写时禁读与撤销 `OE`。 | 地址按位抽样，数据位在各组的偏移 0 测试。八片 [RAM 示例](../examples/ram.json) 共 340 行、340 条断言。 |

`logic` 的运算优先级从高到低为 `~`、`&`、`^`、`|`，支持括号、`0/1`、`true/false` 和 `not/and/xor/or`。`AB` 代表一个变量，建议用显式的 `A & B` 表示与运算。未声明的输入和错误语法会指出对应输出名。通用电路 `circuit` 和旧工程 `source` 需按设计要求另写 [测试向量](manifest.md)。

## RAM 如何发现地址混叠

每组探测偏移 0、每次仅一位为 1 的偏移及组内末地址。先写完全部探测地址，再逐一回读。这样某根地址线固定为 0 时，后写的数据会覆盖原值，早先的地址回读失败。若要区分的地址数超过一个字能表示的数量，就把探测序号按字宽拆成多轮，逐轮取反后写入。即使每字只有 1 位，任意两个探测地址也至少有一轮数据不同。

逐数据位测试在每组轮流写入仅一位为 1 和仅一位为 0 的字，每次写后立即回读，读时 `Din` 设为预期值的逐位反码。写周期包括 `WE=OE=1`，此时以及读后撤销 `OE` 时，`Dout` 应为等宽的全 `U`。还要结合正常读回和 [三态门连接](memory.md) 判断禁驱动行为。

## 聚焦回归

```bash
python3 -B -m unittest discover -s circ-compose/tests -p test_testgen.py -v
```

回归在临时目录里为四类设计各运行 `testgen`、`compose` 和 `verify --steps`。另用单测检查大位宽上限、穷举输入的唯一性、清零和回卷的实际序列，以及逐根固定地址线时的数据冲突。
