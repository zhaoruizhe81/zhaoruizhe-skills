# 布局比较与复查

## 通用电路和已有工程

从`circ-compose` 的上一级目录执行。`compose` 和 `export` 用 `--layout auto` 比较布局。已有 `.circ` 用 `layout` 在副本上重排，必填 `--steps`。下面用归档里的同一组向量复验四位 ALU。

```bash
S=circ-compose
Q="$S/scripts/circq"
D=$(mktemp -d)
python3 -B "$Q" export "$S/examples/alu4.json" --layout auto -o "$D/alu.zip"
unzip -q "$D/alu.zip" result.circ rows.json -d "$D"
python3 -B "$Q" layout "$D/result.circ" --steps "$D/rows.json" -o "$D/second.circ"
python3 -B "$Q" verify "$D/second.circ" --steps "$D/rows.json"
python3 -B -m unittest discover -s "$S/tests" -p test_relayout.py -v
```

| 候选 | 排列和走线 |
|---|---|
| `layered` | 保留 builder 生成的原图或传入工程的原布局，作为比较基线。 |
| `flow` | 从输入端按逻辑深度分列，根据前级端口的高度对齐下一级，给元件和标签留出间隔。 |
| `rows` | 从输出端向前推算各列，同列的同类实例尽量相邻，采用统一行距，方便沿行查看重复单元。 |

单独复查某个候选时，`layout` 用 `--strategy rows`，`compose` 和 `export` 用 `--layout rows`。`circuit` 和 `source` 需要自备带预期值的向量。查看 `selectedLayout` 和 `candidates`，失败候选的原因在 `rejected`。`layoutComparison.accepted` 为 1 时，只有一套布局通过检查。

`layout.general_strategies()` 列出通用候选。`layout.apply_general(path, name)` 只处理暂存副本。`flow` 和 `rows` 逐层放置原有元件，再根据每个实例的引脚重建正交连线。写回前将副本序列化并重新解析，按电路、元件序号、端口名、方向和位宽比对各网络。对同名隧道既检查合并后的网络，也单独检查每条引线。未知端口、自定义外观或布线失败会淘汰相应候选。节点顺序只用于布局，功能仍要靠独立向量验证。比较器会在 Logisim 中重存、重开并重放每个候选。

使用 [ALU4](../examples/alu4.json) 的 6 条断言实测，`layered`、`flow` 和 `rows` 的总线长分别为 1660、1340、2040，交叉分别为 1、1、4，选中 `flow`。对归档里的结果再次执行 `layout`，原图已与 `flow` 同分，保留 `layered`。三个候选的 `Y` 都在输出引脚右侧，标签重叠计数均为 0。

`diff` 按坐标识别元件，适合比较同一布局的两次原生重存。跨布局时元件坐标会改变。直接比较 builder 草稿和首次重存的 ALU4 时，Logisim 还会省略多路器的 `enable=false`，toolkit 可能额外列出一个孤立的 `en` 端口。应核对差异中的实际端点，并重放两档 `Sel`。

### 引脚标签与原始证据

Logisim-evolution 3.9.0 的 `Pin.pinLabelLoc` 把标签放在 `facing` 的反方向。省略 `facing` 时引脚朝东，标签在西侧。`PinAttributes` 不保存 `labelloc`，即使草稿写了该属性，原生绘制仍由朝向决定。固定版本 toolkit 的 `geometry.label_box` 在缺少 `labelloc` 时一律按西侧估计。`circq` 在诊断与重排时仅为 `#Wiring` 的 `Pin` 临时设置实际方向，完成后恢复原属性。`Clock` 等其他元件保持原规则。文字宽高仍由 toolkit 估算，长标签、自定义字体和窄间距需看原生 PNG。

`layout.toolkitLabelWarnings` 和各候选的 `metrics.toolkitLabelWarnings` 保留校正前的全部 `label-overlap` 消息，包含电路、坐标和对象。`warnings`、`layout.raw`、`unique`、`byCircuit` 和评分采用重新检测的结果。原始证据与复核结果可能指向不同的线。比如 [XOR](../examples/xor.json) 的输出 `Y` 只有左侧入线，复核后无告警。`test_wire_through_actual_output_label_still_scores` 中，右侧竖线穿过 `Yout`，告警坐标从左侧入线的 `(100,100)` 变为竖线起点 `(230,50)`，评分仍计一次遮挡。

## 四组双路 RAM

在`circ-compose` 的上一级目录执行。以下命令用同一份自动生成的向量比较四个候选，原生重开选中的工程，再按电路分别出图。每次用新目录，保留前一轮结果。

```bash
S=circ-compose
D=$(mktemp -d)
python3 -B "$S/scripts/circq" testgen "$S/examples/ram.json" -o "$D/rows.json"
PYTHONHASHSEED=1 python3 -B "$S/scripts/circq" export "$S/examples/ram.json" --layout auto --steps "$D/rows.json" -o "$D/ram.zip"
python3 -B "$S/scripts/circq" compose "$S/examples/ram.json" --layout auto --steps "$D/rows.json" -o "$D/ram.circ"
python3 -B "$S/scripts/circq" render "$D/ram.circ" --all -o "$D/images"
python3 -B -m unittest discover -s "$S/tests" -p test_layout.py -v
```

`--layout layered` 保留 builder 的原始分层布局。下表其余三种策略只用于 `kind=ram`、`banks=4`、`lanes=2` 的清单。四种策略均保留 `Memory → Bank` 层次。按需把 `auto` 换成单个策略名，在新路径上复查该候选。直接传入 `.circ` 时使用通用候选。

### 原生重存后的实测

使用 [固定依赖](setup.md) 和 [八片 RAM](../examples/ram.json)。四个候选各通过 340 条自动生成的断言，另用示例自带的 23 步、11 条断言复核。两个独立进程分别设置 `PYTHONHASHSEED=1`、`31415`，重放 `export --layout auto --steps`，两次选中 `hierarchical`。

| 策略 | 排列方式 | Memory 交叉 | Bank 交叉 | 线距原始 / 去重 | 标签重叠 | 穿元件 |
|---|---|---:|---:|---:|---:|---:|
| `layered` | builder 按逻辑深度分层 | 86 | 17 | 30 / 25 | 0 | 0 |
| `array` | 两列两行，每列共用一组输入干线 | 67 | 12 | 0 / 0 | 0 | 0 |
| `datapath` | 单列四行，从顶部向下分配片选 | 66 | 12 | 0 / 0 | 0 | 0 |
| `hierarchical` | 译码器居中，每组就近连接门控与三态输出 | 42 | 12 | 0 / 0 | 0 | 0 |

基线中，`Memory` 线距为 25 / 21，`Bank` 为 5 / 4。toolkit 原始标签告警在两层各有两条。原生图中 `Memory` 的 `clk` 和 `Bank` 的 `WE` 位于引脚上方，`Dout` 和 `Q` 位于引脚右侧，按实际方向复核后四条告警均消失。基线 `score` 为 `[0, 0, 103, 27, 32]`，CLI 另附总线长。`layout.raw` 按代码计复核后未去重的告警条数，`unique` 以电路、代码、坐标和消息完全相同为重复。`byCircuit` 按电路使用相同口径，缺失的代码按零条处理。去重只反映告警文本差异，同一坐标处的多条相邻线仍要看图。

`wireLength` 累加图中各段导线长度，单位为 Logisim 坐标单位。按表中顺序，工程总线长分别为 16710、23880、20080、16070。层次布局中，Memory 从 13460 降至 12710，Bank 从 3250 增至 3360。

`raw.crossings` 是交叉汇总消息条数，实际交叉数看 `crossings`。常规 `warnings` 只在单层超过 20 处时报告交叉。布局测量用 `max_crossings=0` 复计，因此能看到 Bank 的 12 处。每个电路定义只统计一次，重复实例不倍乘。

## 验收与限制

`layout.apply` 处理 `models.build` 生成的暂存副本，复用原元件和 toolkit 的实际端口位置。按生成顺序配对芯片、片选和门，写回前逐网比对元件索引及端口名。此步骤依赖模板的元件顺序，不用于任意来源或原生重排过的 `.circ`。`auto` 仅在通过相同检查的候选间比较，`score` 依次考虑错误数、遮挡与穿元件数、交叉数、去重告警总数和原始告警总数，按字典序取小。CLI 在前述项目相同时优先选择导线总长度较短的布局。

复查本次原生 PNG 时，`Memory` 基线的控制线在左侧多次折返，末级门与所属 Bank 错位。层次布局让四组 `Bank → Controlled Buffer → DOUT` 按行对齐，`Dout` 接首行隧道。主干仍与支路交叉，黑点标记实际连接。`Bank` 中两片 RAM 上下对齐，左侧分流数据，右侧合并到 Q，常量 1 位于两片之间。分线器位号较小，缩印时应放大复核。这里验收的是原生渲染结果，目标机器 GUI 仍需独立检查。
