# 旧工程与定制电路

`inspect` 只解析 XML。先看 `source`、`main`、`external` 和每个电路的 `pins`、`components`。引脚按 `[标签, 方向, 位宽]` 列出。留存原件和已有测试。仅含内置库的 3.9.0 工程可直接 `verify`。外部库、旧版 Logisim 2.7.1 或其他 evolution 版本先用目标环境打开副本并确认依赖，避免承诺跨版本兼容。

## 对现有文件做有限修改

`source` 会复制原件到暂存区。省略 `bus` 时仅做原生重存与校验。以下清单只适用于 `Memory` 中已有四路独立输出、上游已经用三态门互斥控制的工程。

```json
{
  "design": {
    "kind":"source", "file":"split.circ",
    "bus":{"circuit":"Memory","prefix":"Dout","count":4,"label":"DOUT","width":8}
  }
}
```

`count` 为 2–256，`width` 为 1–64。脚本查找从 0 开始、编号连续且唯一的同宽输出，顺序任意。合并后从编号 0 的位置向右延长 80 个坐标单位。若该段碰线或遇到元件锚点，优先重新布局。`source.bus` 和独立脚本都会阻止改动仍有调用者的子电路接口。

涉及子电路或引脚重命名时，按 [diff 与 patch](editing.md) 预览。用 `python3 "$Q" patch top.circ patch.json` 查看 `parents`，核对每个调用点及变化后的信号语义。预览可成功返回 `ready=false`，此时查看 `issues` 补齐映射。`ready=true` 后加 `-o revised.circ --steps rows.json` 生成副本，用 `python3 "$Q" diff top.circ revised.circ` 核对差异。

需要反向延长时可用低层工具，偏移为非零的 10 的倍数。这个步骤只检查 XML 和新增连线，接着用 `verify` 验证。独立脚本的 `--in-place` 会覆盖输入，与 `--out` 互斥，保留原件时使用 `--out`。

```bash
python3 "$S/scripts/merge_pins.py" split.circ --circuit Memory --count 4 --width 8 --offset -80 --out merged.circ
python3 "$S/scripts/circq" verify merged.circ --steps rows.json --png merged.png
```

## 自定义拓扑

先看 [通用模型](generic.md) 能否表达题目指定的结构。题目需要额外器件、生成器或测试顶层时，在项目目录写独立 Python 脚本。按 [环境配置](setup.md) 设置 `PYTHONPATH`、`LOGISIM_JAR` 与 JDK，以下示例使用默认缓存。

```bash
export PYTHONPATH="$HOME/.cache/circ-compose/logisim-toolkit${PYTHONPATH:+:$PYTHONPATH}"
export LOGISIM_JAR="$HOME/.cache/circ-compose/logisim-evolution-3.9.0-all.jar"
export LOGISIM_JAVA=$(python3 "$S/scripts/circq" doctor | python3 -c 'import json,sys; print(json.load(sys.stdin)["java"])')
```

用 builder 让工具布局布线。这个 4 位选择器可以作为项目脚本的起点。

```python
from logisim.builder import Circuit, Project

top = Circuit('SelectWord', spacing='roomy')
a, b = top.input('A', 4), top.input('B', 4)
sel = top.input('Sel')
top.output('Y', top.mux(sel, a, b, width=4))
Project(top).save('draft.circ')
```

项目清单与 `draft.circ` 放在一起，按 `compose` 的流程输出新文件。

```json
{
  "design":{"kind":"source","file":"draft.circ"},
  "steps":[
    {"in":{"A":5,"B":10,"Sel":0},"expect":{"Y":5}},
    {"in":{"A":5,"B":10,"Sel":1},"expect":{"Y":10}}
  ]
}
```

层次设计先建 `Project(cell, top, main=top.name)`，再用 `top.instance(cell, ...)`，按子电路引脚名传入信号。已有工程可用 `Project(top, base=io.load(path), main=top.name)` 加入测试顶层。需要改现有结构时在副本上改，保留原电路名与接口，复核未涉及的子电路和原测试。

查固定版本的 `logisim/generate.py` 可复用 `decoder`、`alu`、`register_file`、`fsm_from_dict` 和 `fsm_circuit`。这些是 Python 构建接口，未注册为清单 `kind`。先核对实际端口和功能，再决定是否符合题目。
