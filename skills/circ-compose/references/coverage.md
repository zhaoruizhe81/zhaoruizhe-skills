# 控制路径覆盖

按题意列出控制条件和需要检查的输出。把目标放进独立的 `goals.json`，用同一份目标复验不同版本的电路。以下对应[四位 ALU](../examples/alu4.json)。

```json
{
  "branches": {
    "add": {"when": {"Sel": 0}, "outputs": ["Y"]},
    "and": {"when": {"Sel": 1}, "outputs": ["Y"]}
  }
}
```

从`circ-compose` 的上一级目录执行，`goals.json` 放在当前目录。第一条仿真用清单自带的 6 行向量，两个分支应各命中 3 次。

```bash
S=circ-compose
out=$(mktemp -d ./run.XXXXXXXX)
python3 "$S/scripts/circq" compose "$S/examples/alu4.json" -o "$out/alu.circ" --coverage goals.json
```

`verify` 和 `simulate` 重放时一起传 `--steps rows.json --coverage goals.json`。`simulate --circuit NAME` 的目标按指定电路的引脚解释。报告中的 `testedCircuit` 记录被测电路，`coverageGoals` 保留本次显式传入的目标。省略 `--coverage` 仍会检查输入连接和位翻转。

## 目标写法

- `branches` 和 `fixedInputs` 都可省略。分支名为非空字符串，`when` 至少指定一个输入。输入值用位宽范围内的无符号整数，按整条总线比较。多个条件在同一行全部满足才匹配。
- `outputs` 可省略，此时匹配行须至少有一项 `expect`。指定时要列出一个或多个互异输出，须在同一行断言全部指定输出。仅观察、分行拼凑断言都不计入命中。多个分支可同时命中。
- 合法固定输入可单独声明，例如 `{"fixedInputs":{"Mode":{"value":0,"reason":"板上模式跳线接地"}}}`。要求非空原因，逐行核对固定值。报告保留原始缺口和说明，避免遗漏未接线的问题。未知引脚、越界值、固定值与向量冲突等会使检查失败。

## 读 `coverage`

| 字段 | 核对方法 |
|---|---|
| `unconnectedInputs` | 本层网表中没有接收端的输入引脚。按同名 Tunnel 合并网络，单独的 Tunnel 不算接收端，双向分线器和子电路输入算接入。`inputConnectivity=unchecked` 表示存在未知端口几何，需复核。接入元件后能否影响最终输出仍要另验。 |
| `untoggledBits` | 输入名映射到未同时取过 0 和 1 的位号，最低位为 0。包括准备、观察行。单行测试会列出所有输入位。无向量时返回空对象，结合 `status=unchecked` 判断。 |
| `branchHits`、`uncoveredBranches` | 每个已声明分支的命中行数及零命中名称。无向量时所有声明均未覆盖。未声明的分支不会自动推断。命中只说明施加了条件并检查了输出，断言结果看 `simulation` 和 `firstFailure`。 |
| `fixedInputs` | 本次固定值及原因。没有向量时只保留声明。 |

## ALU 故障复现

在清单副本中把 `pick` 的 `in.sel` 从 `"Sel"` 换成 `0`。只测 `Sel=0`、`(A,B)=(5,3)` 和 `(10,12)` 时两版都通过，均报告 `untoggledBits={"Sel":[0]}`、`uncoveredBranches=["and"]`。只有故障版报告 `unconnectedInputs=["Sel"]`。覆盖缺口本身不改变退出码。

用 `A=5,B=3,Sel=1` 断言 `Y=1`，故障版实测 8。再按 `A`、`B`、`Sel` 依次从外到内递增穷举，独立计算 `Sel=0` 时的 `(A+B) & 15` 和 `Sel=1` 时的 `A & B`。正常版 512 条断言全过。故障版 `simulate` 退出 1，标准错误的 `firstFailure.step` 为 4，对应 `A=0,B=1,Sel=1`，预期 0、实测 1。两版都命中各分支 256 次，因此还要检查静态接线和实际断言结果。

```bash
python3 -B -m unittest discover -s circ-compose/tests -p test_coverage.py -v
```
