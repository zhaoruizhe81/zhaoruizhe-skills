# V2 属性读写

## 从安装库核实字段

```sh
./opq catalog --out build/lib --detail simple_source 100BaseT ethernet_wkstn ethernet16_switch
./opq attrs simple_source --catalog build/lib
./opq attr simple_source 'Start Time' --catalog build/lib
./opq attr 100BaseT 'Propagation Speed' --catalog build/lib
./opq schema 100BaseT --catalog build/lib
```

只有 `catalog` 需要 Windows。旧索引若缺少 `definitions`，用新目录重新采集。`attrs` 按行列出字段、类型和定义来源。`attr` 给出一个字段的属性，`schema` 返回整条父模型链、字段表和支持的实例内置字段。字段名按原始拼写匹配。`owner` 指向定义所在模型，`properties` 包含 EMA 公开的单位、范围、符号表及默认值。`default_symbol` 保留原符号，`resolved_default` 仅在找到对应映射时出现。接口未提供属性定义时沿父链查找。

区分三个值。模型定义给出默认值，派生型号可能已赋值，仿真序列还能覆盖提升参数。确认本次运行取值要看工程快照、`.seq` 的 `arguments` 和进程运行输出。只有文件索引、只有字段名称、缺少复合字段定义或没有对应写入方式时，保留查询结果，先核实模型。更多依据见[离线手册](manual.md)。

## 声明与赋值

```sh
./opq plan examples/attributes.json --out build/attr-plan
./opq compose build/attr-plan/manifest.json --out build/attr-run
./opq check build/attr-run/snapshots --models build/attr-run/models
```

[示例](../examples/attributes.json) 在 `processes[].parameters` 中声明 `Count` 默认值 4，在 `modules[].attributes` 中用 `{"value":6,"promote":true}` 提升，两个场景的 `arguments` 分别指定 `"*.*.core.Count":"8"` 和 `"*.*.core.Count":"12"`。进程实际读取并打印 `Count` 和 `Gain`。每个场景都要填写全部提升项。提升适用于模块上的非内置整数、浮点和字符串参数。快照中已提升的模块值为 `null`，检查提升标记和序列实参。

| 对象 | 可写范围 |
|---|---|
| 子网 | `user id`、`priority`、`threshold`、`map`、`icon name`、`attribute promotion` |
| 节点 | `user id`、`priority`、`altitude`、`threshold`、`condition`、`icon name` |
| 链路 | `user id`、`delay`、`ber`、`cost`、`condition`。延迟以秒计且非负，误码率为 0–1 |
| 处理器和队列 | `priority`、`super priority`、`icon name`，以及进程声明或已绑定的属性 |

名称、模型、端点、通道和位置等由拓扑字段控制。`parameters` 与每个对象的 `attributes` 各最多 64 项。JSON 值按整数、浮点、布尔、字符串和复合数组推断，也可用 `{"type":"double","value":1}` 指定。字符串限 512 个可打印 ASCII 字符。复合数组每层 1–64 行，每行 1–32 个字段，同级各行字段名与类型一致，最多嵌套五层。进程声明保存行数及首行字段定义，模块实例保存每行的值。`datafile`、`list`、`toggle_double` 和 `color` 暂无通用写入支持。

`{"ref":"node:n1"}` 按清单解析为 `top.lan.n1` 等名字。也可引用 `subnet:id`、`process:id`、`node_model:id`、`packet:format` 和 `link_model:link`。引用目标必须存在，属性接收字符串。EMA 内部对象编号不跨文件使用。

## 单位、分布与符号

以下片段用于 `simple_source` 的 `attributes`。

```json
{
  "Start Time": {"value": 3000, "unit": "ms"},
  "Stop Time": 17,
  "Packet Size": {"distribution": {"name": "constant", "args": [64]}, "unit": "bytes"},
  "Packet Format": {"ref": "packet:format"}
}
```

换算后开始时间为 3 秒，包长为 512 位。时间支持 `s`、`sec`、`secs`、`seconds`、`ms`、`us`，大小支持 `bits`、`bytes`、`kbit`。目标单位来自已知字段或安装库。分布使用 `constant`、`exponential`、`uniform`、`normal`，前两种传一个数，后两种传两个数。分布最终写为字符串，具体进程须支持对应分布。`symbol` 用安装库中的映射，绑定时检查枚举限制和数值边界，包括排除端点。符号可能表示特殊值，例如 `Infinity` 对应 `-1`。

## 只覆盖一个库实例

在 [ethernet.json](../examples/ethernet.json) 副本的第一条链路中加入 `"attributes":{"Propagation Speed":{"symbol":"Speed of Light"}}`，第二条保持原样。将副本作为 `experiment.json` 使用。

```sh
./opq plan experiment.json --catalog build/lib --out build/bound
./opq compose build/bound/manifest.json --out build/derived
```

绑定时按名称、类型和父链查证。节点和链路的非内置属性须在当前派生型号中已有赋值。工具读取原型号副本，另存带工程前缀的 `.nd.d` 或 `.lk.d`，只让指定实例引用它。`snapshots/graph.json` 中 `derived` 记录父型号和覆盖值，`network` 记录实例最终型号。派生文件跟随工程交付，基础库仍需安装。`bound`、`parent` 和 `library` 由绑定生成。修改库属性或切换安装版本时，回到原清单重新绑定，以便再次按实际元数据校验。
