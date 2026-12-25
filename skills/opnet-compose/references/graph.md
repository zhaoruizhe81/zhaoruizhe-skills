# V2 通用建模指南

V2 用一份 JSON 描述固定节点、双向点对点链路、可选子网和仿真场景。需要星型实验的 ETE Delay 和利用率曲线时，选用 [V1 模板](manifest.md)。

## 从能运行的例子开始

在 Skill 根目录执行，输出目录使用新路径。`plan` 在本地完成，`generate` 和 `compose` 分别从清单独立生成原生工程。只需要交付包时可跳过 `generate`。

```sh
./opq plan examples/mesh.json --out build/mesh-plan
./opq generate build/mesh-plan/manifest.json --out build/mesh-models
./opq compose build/mesh-plan/manifest.json --out build/mesh-run
./opq verify build/mesh-run/manifest.json --out build/mesh-run --level L3
```

`plan.json` 展开编译器预期的结构、坐标、端口和场景。`snapshots/graph.json` 来自 Windows EMA 对磁盘模型的独立回读。`preview/` 中的图来自该快照，`check.json` 记录结构核对结果。两种 JSON 都可辅助定位模型差异，后续命令以 `manifest.json` 为输入。

| 示例 | 可复用的部分 | 实机检查点 |
|---|---|---|
| [mesh](../examples/mesh.json) | 四节点环加一条对角线，预留端口 | 五条链路十个方向各收一包 |
| [branches](../examples/branches.json) | 双子网树形拓扑、两个场景 | 跨网链路两端绑定到子网，收发机用完整路径，每场景收八包 |
| [timer](../examples/timer.json) | 状态变量、强制状态、自中断、条件分支 | 依次输出 `CLOCK_STEP=1` 到 `CLOCK_STEP=5` |
| [queue](../examples/queue.json) | 源、队列、观察进程、统计线和提升参数 | 两个场景分别入队和交付 7、16 包，每包触发两次统计中断 |
| [ethernet](../examples/ethernet.json) | 安装库工作站、交换机和 100BaseT | 两条链路均为 100 Mbit/s，完成协议初始化。未配置应用业务 |
| [attributes](../examples/attributes.json) | 进程声明、复合数组、对象名引用和参数提升 | 模块快照逐行检查嵌套值，运行输出的 `Count` 分别为 8 和 12 |

## 采集和使用安装库

```sh
./opq catalog --out build/lib
./opq search ethernet --type node --catalog build/lib --limit 10
./opq device ethernet16_switch --catalog build/lib
./opq plan examples/ethernet.json --catalog build/lib --out build/eth-plan
./opq compose build/eth-plan/manifest.json --out build/eth-run
```

`catalog` 扫描 Windows 安装目录的 `models/`。`--index-only` 仅收集文件信息。默认额外读取示例使用的若干型号。用 `--detail` 指定 1–40 个节点、链路、进程或包格式，可按库内相对路径消除采集时的歧义。部分详情失败时检查 `catalog.json` 中的 `failures` 和 `logs/`，已采集的索引仍会保留。

```sh
./opq catalog --out build/lib-detail --detail ethernet16_switch ethernet_wkstn 100BaseT simple_source
./opq device std/ethernet/ethernet_wkstn.nd.d --catalog build/lib-detail
```

`search` 检索路径和已采集的元数据。`device` 显示精确名称或相对路径对应的条目。`detail` 从派生型号排到基础型号，最后一项列出基础模型的端口等信息。统计名取自模型的描述对象，统计线还需要对应模块支持的内部名称。文件被收录仅代表该文件存在，使用前仍需检查依赖与许可证。

`--catalog` 按名称和类型唯一匹配，核对显式链路型号，把基础模型的接收机和发射机名称数组写入清单的 `library`。端口编号按数组顺序分配。后续使用该清单无需再传索引。ZIP 不附带标准库，复跑机器仍需安装相应型号。切换库版本后重新采集和绑定。

## 网络和布局

下面是一个可以直接运行的最小双向网络。

```json
{
  "version": 2, "project": "pair_lab", "prefix": "pair",
  "nodes": [{"id": "left"}, {"id": "right"}],
  "links": [{"from": "left", "to": "right"}],
  "scenarios": [{"id": "test", "seed": 9, "duration_s": 10}]
}
```

- `id`、`project` 和 `prefix` 以英文字母开头，最长 24 位，仅使用字母、数字和下划线，避开 Windows 保留名。自建模型名自动加上 `<prefix>_`。
- `subnets` 可定义 1–16 个同级子网，缺省为 `lan`。`nodes` 有 1–64 个节点，`subnet` 缺省取首个子网。节点与子网共享名称空间。每个子网至少有一个节点。
- `links` 可有 0–128 条。禁止自环和同一对节点间的重复连线。`from_port` 和 `to_port` 从 0 开始，所有显式端口优先保留，其他端口按清单顺序取最小空号。跨子网时 `site` 指向子网，收发机名称为 `子网.节点.模块`。
- 省略节点 `model` 时按连接数生成 1–32 对收发机及配套测试进程。仿真开始时每个输出端口发一包，收到后销毁并记录。该模式用于逐链路连通性验证，不包含多跳路由。未指定链路型号时使用自建链路，`rate` 默认 9600 bit/s，范围 1–1000000000。`packet_bits` 默认 512，范围 32–65536。仿真时长应覆盖传输时间。
- `layout` 默认为 `auto`，比较 `layered`、`ring`、`radial` 和 `grid`，也可直接指定其中一种。`at: [x, y]` 固定节点或子网位置。`layout.top` 和各子网评分考虑重叠、穿过其他节点、线段交叉和总长度，越低越好。布局采用启发式搜索，复杂图可能保留交叉。网络使用直线连接。SVG 为可读性会拉开标签间距，原生坐标以快照为准。

## 节点与进程

`node_models` 和 `processes` 各可声明最多 32 项。节点通过 `model` 引用自定义节点的 `id`，处理器或队列通过 `process` 引用进程的 `id`。外来清单中的 Proto-C 会在 Windows 编译执行，先审阅代码和来源。

| 字段 | 约束与用法 |
|---|---|
| `modules` | 每个节点模型 1–96 个。`type` 取 `processor`、`queue`、`rx` 或 `tx`。`at` 指定模块坐标。处理器的 `begin` 和 `end` 分别订阅起止中断。队列有一个子队列，`capacity` 默认 128 包，范围 1–1000000 |
| `streams` | 最多 256 条，每条为 `["src:0", "fifo:0"]`。输入和输出各自从 0 连续编号，收发机只用端口 0。每个接收机必须发出一条包流，每个发射机必须接入一条，数量配对 |
| `statwires` | 最多 64 条，每条含 `from`、`statistic`、`to`、`index`。队列示例用 `[0].queue size (packets)` 观察首个子队列。目标是处理器或队列，输入统计索引 0–255 |
| `parameters` | 在进程上声明参数与默认值，支持标量和嵌套复合数组 |
| `attributes` | 在处理器、队列、子网、节点和链路上赋值。模块参数可用 `{"value":"constant (5)","promote":true}` 提升，每个场景须在 `arguments` 中填写全部 `*.*.模块名.属性名`。类型、单位及库型号覆盖见[属性指南](attributes.md) |
| `states` | 1–32 个状态，恰有一个 `initial: true`，可指定 `forced`、`at`、`enter` 和 `exit`。所有状态须可达且有出边 |
| `transitions` | 1–128 条，`from`、`to` 引用状态，`condition` 和 `action` 为可选单行代码。多分支使用不同条件，兜底边用 `default`。检查可识别的无条件强制状态循环 |
| `variables` | 每项含 `id` 和 `type`。支持 `int`、`double`、`Objid`、`Packet *`、`Stathandle`、`Boolean`、`char *`、`Distribution *` |

进程可用 `header`、`functions` 和 `termination` 定义头块、函数块和终止代码。使用 ASCII Proto-C。清单校验能检查引用关系、状态可达性和部分循环，程序逻辑仍需仿真验证。[队列示例](../examples/queue.json) 在每包入队后安排 0.25 秒的自中断，不模拟单服务台的随机服务过程。

## 场景与证据

`scenarios` 接受 1–8 个场景，每个包含 `id`、`seed`（1–2147483646）、`duration_s`（整数 1–86400）。`expect` 在进程输出中按区分大小写的子串匹配，至少出现一次即通过。输出会滤掉空行、响铃和 `|` 开头的内核横幅。使用带标识的 `printf` 输出观测点，避免用过短的片段误匹配。

`generate` 到 L1，`simulate` 到 L2，`compose` 到 L3。纯自动网络额外检查收包总数等于两倍链路数，且接收模块和端口组合没有重复。自定义模型需按任务设定 `expect`。L3 从候选 ZIP 提取源模型，在新目录重编译并比较原生快照、事件总数和有序进程输出。`identical_events` 不代表逐个内核事件的完整跟踪。V2 保存 `.ov`，尚未配置通用探针或曲线。

只调整 `expect` 时，在原 `manifest.json` 副本中修改期望并离线复判。更改拓扑、代码、参数或种子时重新构建。

```sh
./opq check build/mesh-run/snapshots --models build/mesh-run/models
./opq render build/mesh-run/snapshots --out build/mesh-redraw
./opq replay review.json --from build/mesh-run --out build/mesh-review
```
