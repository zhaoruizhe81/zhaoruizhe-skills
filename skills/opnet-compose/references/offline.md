# 快照、离线检查与复判

## 验收级别

| 级别 | 达到该级别的证据 | 命令 |
|---|---|---|
| L0 | 清单语法、名称、范围及断言有效 | `validate` |
| L1 | EMA 快照中的结构与预期一致 | `inspect` 或 `snapshot` 后执行 `check` |
| L2 | 原生内核运行完成，V1 复核向量、发包时刻与断言，V2 复核事件数、输出和场景预期 | `simulate` |
| L3 | 从候选 ZIP 提取源模型重新编译，快照一致，V1 向量逐点一致，V2 事件总数与进程输出逐行一致 | `compose` 或 `package` |
| L4 | L3 加本包的人工界面验收记录 | `verify --level L4 --gui-review review/review.json` |

`verify --level L1` 只检查构建目录的原生模型与快照。L2 以上复核本地文件和日志，已有交付包时还核对包摘要与复跑证据。要求 L3 时缺包会失败。完整 L3 缺少 L4 记录时返回 3。旧构建缺快照时只复核已有证据。真实截图和编辑器保存行为见 [GUI 复核](gui.md)。

## V1 一次采集，多次使用

下文的十张表、统计曲线和阈值断言适用于星型实验。V2 通过 `generate` 也可做到 L1，使用 `snapshots/graph.json` 和场景 `expect`。示例见 [V2 建模指南](graph.md)。

以下示例在仓库根目录运行，输出目录需为新路径。`compose` 需要 Windows 命令行环境，后面三步可断网执行。

```sh
./opq compose examples/star.json --out build/lab
./opq check build/lab/snapshots --models build/lab/models
./opq render build/lab/snapshots --out build/redraw
./opq verify examples/star.json --out build/lab --level L3
```

已有同模板工程时，`snapshot` 在 Windows 通过 EMA 读取源文件副本，不运行仿真。`--models` 指向六个模型和 `.project` 所在的共同目录。`check` 和 `render` 默认读取快照内的清单，支持 `--manifest` 指定其他预期。已有本次快照时直接执行后两步。

```sh
./opq snapshot examples/star.json --models build/lab/models --out build/captured
./opq check build/captured --manifest examples/star.json --out build/audit
./opq render build/captured --out build/drawings
```

`index.json` 保存源模型和十张 JSON 表的 SHA-256。离线检查默认核对表摘要，传入 `--models` 时也会逐个核对本地源文件。更改原生文件后重新采集。快照含进程代码片段，默认保留在工作区。

| 快照 | 读取与检查范围 |
|---|---|
| `project`、`network` | 场景顺序、子网、节点坐标、模型名、链路端点及四个收发机绑定、格式、速率 |
| `hub`、`node` | 处理器、模块坐标、通道数量、首通道速率和格式、提升标记、流名、源和目的模块及端口 |
| `hub_proc`、`node_proc` | 状态、坐标、初始及强制标记、转移条件和动作、执行语句、头块与函数块 |
| `packet`、`link` | 包字段名称、类型、编码、宽度及链路格式赋值 |
| `probes`、`sequences` | 目标网络、统计和方向、时长、种子、结果文件及实际挂在 run 上的参数列表 |

快照只覆盖本模板涉及的对象与属性。进程检查针对模板中的语句和状态转移，不推断一般 Proto-C 的语义。运行时用 EMA 读取 `.seq`，校验场景和参数，按读回值启动 `op_runsim`。自行调度模式的间隔由原生进程读取子网 `user id`。这条路径不验证 Modeler 的序列编辑器。

## 图纸和故障

`preview/network.svg` 是首场景，`network-<场景>.svg` 分场景输出。`hub.svg`、`node.svg` 显示包流和端口，`hub_proc.svg`、`node_proc.svg` 显示状态及转移，`packet.svg` 显示包格式字段。渲染保留读回节点的相对位置，模块图按两轴调整间距，连线按端点重新排布。SVG 不复刻编辑器图标、缩放或折线控制点。

`check.json` 列出级别、对象和错误字段，`diagnostics.svg` 汇总问题。结构错误返回 1，可读快照仍可生成标记图。收发机缺失包流时显示红色提示，不补画缺失的边。坐标推算的图标或标签重叠、端点直线相交列为告警。截图级排版仍由人工复核。缺文件、表摘要不符或原生读取失败时先恢复输入。

## 断言

示例见 [star.json](../examples/star.json)。`metric` 可选 `received_packets`、`events`、`ete_delay`（秒，收包样本均值）、`link_utilization`（百分数，时间平均）。链路指标必须指定 `direction`，`upstream` 表示终端发往 hub，`downstream` 表示反向。

`operator` 支持 `>`、`>=`、`<`、`<=`、`==`、`!=`。相对容差为 1e-9，绝对容差为 1e-12。指定数值 `value` 时省略 `scenario` 会检查每个场景。场景间比较用 `scenario` 和 `reference` 两个不同的场景名，右侧取相同指标与方向。`reference` 和 `value` 二选一。

```json
{
  "assertions": [
    {"metric":"ete_delay", "operator":"<", "value":0.4},
    {"metric":"link_utilization", "direction":"downstream", "scenario":"busy", "operator":">", "reference":"light"}
  ]
}
```

## 离线复判

在原清单副本 `review.json` 中替换 `assertions`，按需调整 `delivery.graphs`。保留原构建目录中的 `fingerprints.json`、`manifest.json`、模型、快照、运行日志和原始 CSV。已打包时还需 ZIP、`verification.json` 和复跑目录。

```sh
./opq replay review.json --from build/lab --out build/review
```

`replay.json` 保存原始证据摘要、统计和每条断言的实测值、比较值与结果。断言失败时仍写报告并返回 1。启用图表时重绘三张 SVG。复判不会改动原目录、更新工程或发布 ZIP。更换探针、发包方式、包长、场景或仿真参数须新建构建目录。只持有交付 ZIP 时，先用 `snapshot` 做结构复核，完整离线复判需要原构建记录。
