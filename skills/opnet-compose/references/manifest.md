# 清单和示例

使用 UTF-8 JSON。根对象和子对象都按字段表校验，重复键、未知字段和缺少必填字段都会报错。只有 `statistics.compare_load` 可省略。

| 字段 | 约束及含义 |
| --- | --- |
| `version`、`template` | 数字 `1` 和字符串 `packet-switching-star` |
| `project`、`prefix` | 工程名、六个模型的公共前缀。用英文字母开头，最多 24 个英文字母、数字或下划线。避开 Windows 设备名。前缀另避开 `pksw`、`pksw2` |
| `nodes` | 2–16 个终端，另有 1 个中心节点。终端编号从 0 开始 |
| `packet_bits` | 每包 32–65536 bit，包含 32 bit 的 `dest_address` |
| `interval_source` | `promoted` 或 `subnet_user_id`，均使用确定性间隔 |
| `scenarios` | 按工程顺序列出 1–8 个场景。每项有 `name`、`iat_s`、`duration_s` 和 `seed` |
| `name` | 同工程名规则，场景之间忽略大小写判重 |
| `duration_s`、`iat_s` | 时长 20–86400 秒，间隔至少 1 秒且小于时长。单场景 `nodes × duration_s / iat_s` 上限 75000 |
| `seed` | 1–2147483646。所有数值字段均使用整数 |
| `statistics.link_node` | 要采集双向利用率的终端编号。全局 ETE Delay 始终采集 |
| `statistics.compare_load` | 两个场景名，依次为轻载和重载。时长与种子相同，轻载间隔更长。检查重载的收包数和终端到中心的时间平均利用率均增加 |
| `assertions` | 可选，最多 100 条。对收包数、事件数、平均时延、双向时间平均利用率做阈值或场景比较，见[断言](offline.md#断言) |
| `delivery` | `csv`、`graphs`、`compiled` 为布尔值，控制 ZIP 是否包含向量导出、结构图与三张统计 SVG、编译产物。始终包含原生结果、场景说明、运行日志、清单、统计摘要与断言结果 |

每条链路速率 9600 bit/s。终端均匀选择 0 到 N−1 作为目的地址，包含本机地址。所有包都经 hub 转发。模板自动分配端口，无需手工填入连线。高负载可能排队或使利用率饱和。收包数不等于发包数，仿真结束时仍在传输的包没有时延样本。对样本太少或饱和的实验，先确认题目期望再决定是否设置 `compare_load`。

## 从自然语言生成清单

“八个终端围绕中心，包长 1024 bit，间隔 80 秒和 8 秒，跑 1000 秒，种子 21，看 2 号链路，允许进程自行发包。”对应 [star.json](../examples/star.json)。`subnet_user_id` 把间隔写入各场景 `top.pksw2` 的 `user id`，终端进程在一个间隔后发送首包。

“四个终端，用标准信源提升间隔参数，包长 512 bit，比较 40 秒和 4 秒。”对应 [four.json](../examples/four.json)。例中另外选择 600 秒、种子 17、1 号终端。`promoted` 模式通过 `simple_source` 在第 10 秒开始发包，节点模型的缺省间隔取首场景值。各场景 `.seq` 使用 `*.*.src.Packet Interarrival Time` 覆盖，CLI 以同一值调用内核。单独打开 `.nt.m` 不能确认该场景的覆盖值。

## 修改场景

以 [three.json](../examples/three.json) 为例，六个终端，探针指向 `node_5`，场景 `a/b/c` 间隔为 60/20/5 秒。若要求把中间负载改成 15 秒，在清单副本中只改 `scenarios[1].iat_s`。`compare_load` 仍核对 `a` 与 `c`。需要比较 `a` 与 `b` 时同步改为 `["a", "b"]`。用新输出路径重建，保留原始结果。

## 检查已有工程

对本模板交付包，完整解压至工作区。传入 ZIP 内的 `experiment.json` 和含六个模型的目录。`inspect` 只上传所需源文件副本，不使用旧编译缓存，不运行仿真。

```sh
./opq inspect unpack/quad_demo/experiment.json --models unpack/quad_demo --out build/check-01
```

核对 `logs/inspect.log` 中每一个 `OPQ wiring` 和 `OPQ network`。它按清单验证模型结构、探针和运行参数，不验证任意第三方进程的源代码语义。没有匹配清单或结构差异很大的工程需单独分析。
