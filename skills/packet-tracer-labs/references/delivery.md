# 批量生成与交付复核

## 从模板生成两份局域网

在仓库根目录执行下列命令。每次批量构建使用一个新目录。

```bash
pkt-compose templates examples
pkt-compose batch examples/batch/spec.json -o out/batch
pkt-compose verify out/batch/lan-47/expanded.json out/batch/lan-47/lan-47.pkt
pkt-compose verify out/batch/lan-48/expanded.json out/batch/lan-48/lan-48.pkt
```

`templates` 列出指定目录及其一级子目录里的 `plan.json` 和 `template.json`，返回模板 ID、目标版本、路径和变量名。省略目录时使用 `examples`。普通规划的变量列表为空。列出模板只检查模板格式，实例化时才会展开规划、构建工程并从磁盘回读。

[批次清单](../examples/batch/spec.json)使用同目录的[局域网模板](../examples/batch/template.json)。两份实例均有 R1、SW1、Client 和 Peer，Client 动态取址，逐项测试网关和 Peer。DHCP 池排除各网段的 `.1` 到 `.99`。

| 实例 | 网关 | Peer | 初始验收记录 |
|---|---|---|---|
| `lan-47` | `192.168.47.1` | `192.168.47.12/24` | `out/batch/lan-47/acceptance.json` |
| `lan-48` | `192.168.48.1` | `192.168.48.15/24` | `out/batch/lan-48/acceptance.json` |

批次格式为 `schema` 整数 `1`、`template` 和非空的 `instances` 数组。`template` 指向清单所在目录或子目录内的 JSON 文件，路径分隔符用 `/`，禁用绝对路径、链接和 `..`。每项 `id` 同时用作工程 ID、子目录名和文件名，覆盖模板的固定 ID。按[规划 ID 规则](compose.md#规划格式)校验并忽略大小写判重。`vars` 为变量对象，无变量时可省略。

- `"${portfast}"` 占据整个值时保留 JSON 类型，示例传入布尔值 `true`。同样可以替换整数、对象或数组，如用 `"flows": "${cases}"` 传入完整用例列表。
- `"192.168.${subnet}.${peer}/24"` 这样的文本只接受字符串和整数插值。变量名用 ASCII 字母或下划线开头，后续可加数字。名称区分大小写。
- 模板只替换值，不替换字段名。缺少变量、多余变量、表达式和未知清单字段均报错。传入的内容只替换一次，按数据处理。实例化后仍须满足[规划格式](compose.md#规划格式)。

任何实例展开或严格回读失败，整批都不会发布。成功后每个子目录保留独立的 `.pkt`、`expanded.json`、`addresses.csv`、`configs/`、`verification.json` 和 `acceptance.json`。后者记录本实例的工程哈希、展开文件哈希、待验用例及空轮次。批次成功只表示离线构建通过，各实例仍为 `UNKNOWN`、`delivery_ready=false`。每个实例另用独立实机运行目录，切勿共用回存件或截图。修改这份初始记录不会使工程获得交付资格。

## 按外部规划和实机证据交付

下面假定 `out/runs/lan-47` 已有该实例的实机证据和 PT 回存的 `saved.pkt`。批量命令不会生成这些证据。运行前请确认截图中没有需要保密的画面。

```bash
pkt-compose package out/batch/lan-47/expanded.json out/runs/lan-47 -o out/deliver/lan-47.zip
pkt-compose package out/batch/lan-47/expanded.json out/runs/lan-47 --check out/deliver/lan-47.zip
```

两条命令都从外部规划和运行目录重新复判。实机验收需返回 `PASS` 且 `delivery_ready=true`，首次与重开轮次都须完整。若实测要求断电恢复，还需通过对应的 `cycle` 轮次。每轮核对目标版本、采集时间、工程哈希、用例身份和截图。未就绪、证据缺失、用例为空或回存件与复判哈希不符时停止发布。输出文件名使用符合规划 ID 规则的 ASCII 名称加 `.zip`，已有文件和链接均保留。

| 包内路径 | 内容 |
|---|---|
| `saved.pkt` | 复判通过的 PT 回存原件，解压后按 `README.txt` 指定的版本直接打开。 |
| `README.txt` | 打开和复测步骤、配置说明及证据索引。 |
| `addresses.csv` | 从外部规划重新生成的地址表，`dhcp` 表示动态取址。 |
| `configs/*.cfg`、`configs/*.startup.cfg` | 从规划中的 IOS 运行与启动命令分别生成。只展示常用网络配置，认证命令、自由文本和未识别的命令用 `! [redacted]` 隐藏。 |
| `report.json` | 每轮 PT 版本、采集时间、工程哈希、用例 ID、源、目标及实测地址、协议、预期、判定、收发统计和截图路径。有对应证据时还列出尝试次数、租约、网关、对照用例、ACL 设备、规则序号及前后计数。 |
| `screenshots/<轮次>/` | 拓扑和各用例的 PNG 原图，按轮次和用例顺序命名。 |
| `manifest.json` | 展开规划摘要和除清单本身外各文件的 SHA-256。命令返回的 `sha256` 是整个 ZIP 的摘要，`packet_sha256` 对应回存件。 |

打包只收录表内文件，排除源规划、调试文件、原始回显、自由文本判据及其他本地资料。明文配置仅供核对。工程和截图按原字节保存，其中可能含实验凭据，请在采证前处理。原始规划与运行目录须单独留存，供 `--check` 复判。

ZIP 使用固定顺序、时间戳和权限，文件直接存储。包体上限为 96 MiB，单张截图最多 4000 万像素。复核先根据外部资料重建整包，并限制待验文件的读取长度。字节完全一致后才解析 ZIP，解到独立临时目录，逐件核对清单和哈希，再对解压出的 `saved.pkt` 执行 `verify(..., resaved=True)`。增删、改名、重压缩、置换截图或工程、连同清单一起重写都会失败。打包时在同级临时目录先走一次独立复核，通过后才原子发布新文件。

## 证据范围

[批次测试](../scripts/test_batch.py)实际构建两个变体，验证变量类型、跨实例错配、独立记录、目录冲突及失败回滚。两份批次实例均停在待验状态。[交付测试](../scripts/test_delivery.py)用临时生成的工程和 PNG 检查脱敏、回读、换包、路径越界、链接、超限归档及同名发布冲突。[复判测试](../scripts/test_live.py)另覆盖证据缺失、截图错配、空用例等故障。

2026-12-26 在 Windows 英文 PT 8.2.0.0162 上按[三条执行路径](live.md#三条执行路径)实测。新建局域网、返修局域网和[访客隔离](../examples/campus/acl-check.json)各生成一份交付包，均通过 `package --check`。新建与返修两包还在 Windows 解压，分别核对 `saved.pkt` 的 SHA-256 后用同字节副本打开。两份拓扑均为六绿，Peer 的实测地址分别是 `.12` 和 `.22`，单看拓扑无法区分。访客隔离报告记录两条可达对照和第 10 条拒绝规则的计数增量。另测 [WAN](../examples/wan/plan.json) 时有两个应用端口待验，`package` 列出缺项，退出 3，未生成 ZIP。运行记录见开发机 `out/p5/验收.md`。
