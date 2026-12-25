# 运行手册

## 环境

Mac 端从 Skill 根目录执行 `./opq`，使用 Python 3.10 及以上的标准库、OpenSSH 和 SCP。Windows 端需要能通过 SSH 批处理登录的 MSYS Bash、`sha256sum`、可通过 `python` 调用的 Windows Python 3、OPNET Modeler 14.5.A 64 位、可用的 EMA 和仿真许可，以及 VS2010 的 amd64 编译环境。换机器时先核实主机、路径和许可证，再上传实验文件。

| 环境变量 | 默认值 | 用途 |
| --- | --- | --- |
| `OPQ_HOST` | 未设置时读取 `~/.config/opnet-compose/host` | Windows SSH 别名或 `user@host`，文件只写一行主机名。仅远程命令需要配置 |
| `OPQ_WORK` | `E:/opq` | 独立任务目录的父目录。用盘符和正斜杠，路径中避免空格 |
| `OPQ_OPNET` | `E:/Tools/OPNET14.5/14.5.A` | 含 `sys` 和 `models` 的安装目录 |
| `OPQ_VC` | `E:/Tools/VS2010/VC/vcvarsall.bat` | 初始化 VS2010 的批处理文件 |
| `OPQ_KEEP` | 未设置 | 设为 `1` 时保留远端任务目录供排错。位置见本地 `remote.txt` |

`./opq doctor` 会实际调用 `op_mkema`、加载 EMA 和五份教程模型。`Explorer session` 只表示是否观察到 Explorer 进程。交互桌面、Modeler 窗口与仿真许可仍需分别验证。

每次调用用独立的 `job_*` 目录，上传和下载均核对 SHA-256。远端启动时要求至少 20 GiB 剩余空间。原生阶段通常限时 90 秒，V2 引用标准设备库时单场景仿真限时 300 秒。监测日志上限 4 MiB，归档时只包含小于 32 MiB 的单文件，本地接收的解压总量上限 128 MiB。失败时先看本地 `worker.log` 和 `logs/`。默认清理本次远端任务，连接中断时按 `remote.txt` 核实清理状态。

## 分步执行

日常交付用 `compose` 完成 L3。已有原生工程用 `snapshot` 采集一次，有快照或完整构建记录时优先执行 `check`、`render`、`replay`。具体输入和验收范围见[离线工作流](offline.md)。

按 [清单说明](manifest.md) 选取示例。下面将新建 `build/quad-01`。如果已存在，请使用新目录。

```sh
./opq validate examples/four.json
./opq doctor
./opq simulate examples/four.json --out build/quad-01
./opq results examples/four.json --out build/quad-01
./opq package examples/four.json --out build/quad-01
./opq verify examples/four.json --out build/quad-01
```

`compose` 合并 `simulate` 和 `package`。`simulate` 已调用 `op_runsim` 和 `op_cvov`，随后 `results` 和 `verify` 都能离线复查原始证据。只有执行 `package` 或 `compose` 才有 ZIP 与无缓存复跑记录。`verify` 在存在 ZIP 时还会比对包摘要、复跑文件指纹和完整向量。清单、模型、日志或结果变化后，另建目录重跑。`inspect` 只读取指定工程的源文件副本，示例见 [检查已有工程](manifest.md#检查已有工程)。

| 退出码 | 处理 |
| --- | --- |
| `0` | 当前命令的检查通过。界面验收范围见 [Modeler 复核](gui.md) |
| `1` | 查看清单字段、EMA 阶段、仿真向量或验收记录中的具体错误 |
| `2` | 核对 CLI 参数、文件路径、连接、安装、许可、编译或资源限制 |
| `3` | 已通过 L3，明确要求 `--require-gui` 或 `--level L4` 但未提供人工复核记录 |

## V1 原生文件与证据

V2 的标准库、生成命令、源文件和复跑依据见 [通用建模](graph.md)。

1. 生成时从 `models/tutorial_ref/modeler` 读取 `pksw_format_ref`、`pksw_link_ref`、`pksw_hub_proc_ref`、`pksw2_nd_proc_ref` 和 `pksw2_net_ref-baseline.pb.m`。用 EMA 新建节点与通道，完整匹配包流名，先登记工程场景再写网络。原生模型的改动通过 EMA 完成。
2. 读回和仿真仅搜索当前 `.project`、其同级模型目录以及 `models/std/` 下的 `base`、`traf_gen`、`utilities/oms`、`include`、`links`。读回端口、包格式、链路绑定、探针和仿真参数。`logs/inspect.log` 应有终端与每对中心收发机的连线记录、每个场景一行参数和 `OPQ OK inspect`。
3. `logs/run-<场景>.log` 记录内核输出，`results/<场景>.csv` 来自同名网络的 `.ov`。统计时排除 `Vector end`，时延取收包样本算术平均，链路利用率按相邻时刻的持续时间加权。逐包用接收时刻减时延核对发包时间，最小时延需匹配两跳串行传输。任一方向没有流量都会报错。
4. ZIP 内六个模型与 `<project>.project` 同级，后者包含 `.prj` 和各场景的 `.nt.m`、`.pb.m`、`.seq`、`.ov`。编译选项开启时，进程 `.pr.c` 和 `.pr.obj` 跟随模型，网络 DLL、EXP、LIB 跟随场景。`结果/` 保留日志、摘要、断言和选定的 CSV、SVG。`delivery.graphs` 开启时另有 `结构/`，存放快照生成的 SVG。
5. 校验 ZIP 的 CRC、成员名与中文编码，再抽取六个模型、工程和各场景的网络、探针、序列到新任务。复跑跳过所有旧编译产物和结果。统计摘要和三组向量逐点相同才发布，`verification.json` 记录 SHA-256 和 `clean_replay` 路径。保留整个构建目录供离线复核。

## 排错

14.5.A 的 EMA 写入阶段在实测中仍输出以下 `Recoverable Error`。`scripts/diagnostics.py` 仅在对应阶段匹配这些消息，记录次数并继续独立读回。其他错误或同一消息出现在读回、仿真阶段均会中止。写入警告可能涉及未核验的编辑器属性，交付前按要求复核界面。

| 日志 | 诊断片段 | 复核重点 |
| --- | --- | --- |
| `project.log` | `Access of attributes in null model and null object` | `.prj` 中场景数量、名称与顺序 |
| `net.log` | `There are missing model files` | 文件齐全性、每个端口、实例引用和无缓存复跑 |
| `sequences.log` | `tmm propagation models` | `.seq` 对应网络、探针、时长、种子及提升参数 |

`Unable to load specified distribution` 时确认 `std/base` 内的 `constant.pd.s` 可读。只有 `Execution.*` 时先查 `-probe` 及 `.pb.m` 指向的网络。`packet stream count` 时核对 hub 的 2N 条包流。`packet formats` 时同时查收发通道、链路的 `OBJ_LNK_ATTR_ASSGN` 与网络实例。原生进程异常退出时保留 `worker.log`、相应阶段日志和输入清单，使用新任务单独复现，不沿用失败目录的缓存。

采集器等待输出管道关闭和启动进程退出，二者共用阶段时限。`output timeout` 表示到期仍有输出管道未关闭，`log limit` 表示输出超过 4 MiB。`empty simulation log` 表示 `logs/run-<场景>.log` 为空或只有空白、响铃。即使退出码为 0 且已生成 `.ov`，缺少 `Simulation Completed` 也会使验收失败。保留失败目录，在新目录重跑同一清单，分别核查首次运行和 `verification.json` 的 `clean_replay` 所指目录中的场景日志。若打包未完成，首次复跑目录通常为 `replay/`。

## 回归

```sh
python3 -m unittest discover -s tests -v
OPQ_INTEGRATION=1 python3 -m unittest discover -s tests -v
```

第一行运行本地测试，跳过 4 项实机测试。第二行连接 Windows，重新采集模型库和三册安装手册，构建并复跑 3 个 V1 工程和 8 个 V2 工程。V1 在隔离副本中断开中心包流、写入错误包格式，要求仿真前发现错误且快照可离线标记。V2 核对跨子网端口、统计线折点、队列出入、计时器、以太网链路、嵌套参数、单位换算和派生型号。两版还覆盖快照、损坏检测与离线复判。许可证故障使用诊断文本测试。验收包在 `build/acceptance-*/` 和 `build/graphs-*/`，截图另行检查。
