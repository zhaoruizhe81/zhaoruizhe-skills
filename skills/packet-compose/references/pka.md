# PKA 活动的题面、作答网络与原格式复验

`pkt-compose pka` 读取已有 Packet Tracer 活动。先核对活动里的全部网络和题面，再决定后续处理。普通 `.pkt` 的 `gate`、`import` 和 `patch` 假定单份网络，不能直接套用到活动上。

## 检查与另存

以下命令假设原稿名为 `题目.pka`，输出文件尚不存在。

```bash
pkt-compose pka inspect 题目.pka
pkt-compose pka inspect 题目.pka --tree -o out/结构.json
pkt-compose pka roundtrip 题目.pka -o out/原样.pka
pkt-compose pka verify 题目.pka out/原样.pka --exact
pkt-compose pka roundtrip 题目.pka --repack -o out/重封装.pka
pkt-compose pka verify 题目.pka out/重封装.pka
```

`pkt-compose inspect 题目.pka` 也能查看摘要。查看完整结构请用 `pka inspect --tree`。指定 `-o` 后，文件保存完整报告，终端只显示原稿标识和输出路径。命令保留原稿，遇到已有文件、符号链接或错误的输出扩展名时停止。

| 操作 | 实际检查 |
|---|---|
| `roundtrip` | 先解码并核对活动结构，再把原文件字节写入同目录临时文件。回读成功且原稿未变才发布新文件 |
| `roundtrip --repack` | 用原容器格式重新封装完整的解码内容，保留声明、空白、注释、未知字段和末尾标记。回读时核对容器格式和载荷 |
| `verify` | 独立读取两个活动。`same_format` 和 `same_xml` 必须都为真，压缩方式变化可能导致 `same_bytes=false` |
| `verify --exact` | 在核对格式和完整载荷的基础上，还要求两个文件逐字节相同 |

退出 0 表示本次检查通过，1 表示两份有效活动存在所要求核对的差异，2 表示输入损坏、结构不受支持、文件冲突或读写错误。`differences` 标出格式、原始文件或载荷差异。载荷不同时可从 `offset` 查找首个不同字节，`source` 和 `result` 给出它分别位于哪一个元素，例如 `/PACKETTRACER_ACTIVITY/PACKETTRACER[2]/VERSION[1]`。根外的内容用 `before-root`、`after-root`、`eof` 标识。

## 提取题面要求

```bash
pkt-compose pka requirements 题目.pka -o out/题面.md
pkt-compose pka requirements 题目.pka -o out/目标.json
```

Markdown 适合逐步复核。先看最终配置、接线和应撤销的项，再看临时值、保存时点与分阶段的连通性预期。末尾的步骤索引可查每一步对应的操作。省略 `-o` 时终端输出完整 JSON。指定 `-o` 时终端报告摘要、待确认项和路径。

命令只从 `ACTIVITY/INSTRUCTIONS/PAGE` 或活动根下的 `INSTRUCTIONS/PAGE` 提取要求。它处理常见的中英文任务和步骤标题、地址表、中文操作说明、带提示符的 IOS 命令和部分命令示例，跳过注释、脚本和明确隐藏的内容。设备回显只用来区分命令与输出，不从网络快照、比较树或反馈推断答案。它不执行页面脚本，不渲染样式表，也不识别图片里的文字。不同题型和自由叙述仍需对照原题。

`PASS`（退出 0）表示本次提取没有标出待确认项。缺少说明、步骤未识别、端口范围不明、指令冲突或临时接线缺少恢复说明时，结果为 `UNKNOWN`（退出 3）。已识别的部分和 `review` 都会保留，可从相关块号逐项检查。输入或输出错误退出 2。以上状态都不表示作答正确、配置已保存、测试通过或已获得分数。

### 目标 JSON

`kind` 为 `activity-requirements`，`schema` 为 `1`。该文件记录题面要求，供后续与实际网络比较，不能用作 `.pkt` 的构建规划。

| 字段 | 如何核对 |
|---|---|
| `source`、`pages` | 先查原稿 SHA-256。`pages[].node` 对应同一载荷的 `inspect --tree` 节点，`start` 和 `end` 是整页在 XML 中的字节区间 |
| `tasks`、`steps`、`blocks` | 保留题面编号和出现顺序。`p6-b34` 是第 6 页第 34 个可见内容块。块号由解析器按顺序生成，页内可能有连续表格行或多条命令 |
| `addresses`、`events` | 表格声明与实际操作分开记录。事件含 `device`、`scope`、`field`、`op`、`value`、`source` 和来源块。已识别口令用 `sensitive` 和 `source_block` 指回原题，导出前仍应检查敏感内容 |
| `final.configuration`、`final.connections`、`final.absent` | 按设备、范围、字段分别记录应保留的配置、最终接线和明确要求撤销的配置。用 `event` 查依据，`declarations` 可回到地址表 |
| `temporary`、`operations` | 从 `event` 追到使旧值失效的 `until`。单独列出的清表、清除配置、重载、暂不接线等过程操作不写入最终配置 |
| `saves`、`persistence` | `includes` 列出题面保存时已设置的项目。按设备检查最后一次保存和 `not_confirmed_saved`，区分运行目标与尚未确认写入启动配置的改动 |
| `checks`、`review` | 前者按顺序引用查看命令和连通性检查，包括按条件执行、预期不通或仅需观察的检查。后者给出待确认原因、当前块和涉及的其他块 |

例如，查 `final.configuration` 中 `port_security.maximum` 的 `event`，再从 `events` 读出 `block`、`step` 和 `page`。`temporary` 记录从 2 变为 1 的原因。两次要求属于不同步骤，后者覆盖前者。同一步正文和命令对同一端口给出不同 VLAN 时，冲突会列入 `review`，该字段不进入最终配置。

条件检查保留触发条件。`checks` 引用的 ping 事件中，`value.conditional=true` 表示按需执行。`value.condition` 的 `mac_table_empty` 和 `mac_table_unchanged` 分别表示 MAC 地址表为空和表项没有变化。`value.recheck=mac_table` 表示执行后还要复查 MAC 地址表。未识别出具体条件时请对照来源块。题面在后文明确指回本任务的某一步时，可以用 `mentions` 核对 `ipconfig /all` 所属的主机。步骤号重复或主机不唯一时保留待确认项。

## 读结构索引

- `format` 来自原容器，`root` 和 `version` 来自活动 XML。容器名 `pkt` 也能对应活动。识别 `PACKETTRACER_ACTIVITY` 与 `PACKETTRACER5_ACTIVITY` 两种根元素，要求一个活动版本和至少一份含 `NETWORK/DEVICES`、`NETWORK/LINKS` 的网络快照。
- `sections` 按原顺序列出顶层各段，每段有元素数、原始片段 SHA-256 和位置。`unknown_sections` 保留未识别顶层段的编号。下层扩展元素也会进入完整索引。
- `snapshots` 列出每份网络的位置、版本、设备数、型号分布和链路数。`index` 从 1 开始。当前 `role` 保留为 `null`，不按出现次序推断哪份网络可编辑。
- `instructions.pages` 指向各页原始范围。`chars` 统计解析后文本的字符数。`tree_counts` 分别统计比较树、初始设置树和锁定树里的 `NODE` 元素。节点数不代表分值或完成进度。
- `--tree` 增加 `nodes` 和 `markup`。每个元素都有先序 `id`、`parent`、同名兄弟序号 `occurrence`、属性名、子元素数及文本长度。根的 `id` 为 0，`parent` 为 `null`。`markup` 记录声明、简单 DOCTYPE、注释、处理指令和 CDATA 的位置。带外部标识或内部子集的 DTD 会报错。
- `start`、`end` 对应整个元素，`content_start`、`content_end` 对应标签内原文。均为解码后 XML 的字节位置，从 0 开始，右端点不包含在内。自闭合元素的内容区间为空。不能按字符下标或压缩文件位置切片。索引只对应同一份载荷，复用前核对 `xml_sha256`。

`inspect` 的 JSON 只记录结构和必要元数据，省略说明正文、属性值和设备配置。Python 端 `pkt_compose.pka.read_activity(path)` 提供完整解析树 `root`、按编号定位的 `elements` 及原始内容 `xml`。`raw(node)` 保留该元素的字节，`inner(node)` 返回其内容。用 `pkt_compose.pka_requirements.analyze(activity)` 生成题面模型，`markdown(model)` 输出阅读版。另存始终使用原始文件或原始载荷，不从 JSON 还原文档。

## 定位作答网络

准备三份文件，保留最初收到的 `题目.pka`。在目标 PT 中打开它的**单独副本**，不做配置，先保存并复制出 `对照.pka`。在同一会话中只改一台题面可操作 PC 的网卡 IPv4，待 PT 填入掩码后再保存并复制出 `探针.pka`。记录实际使用的终端名、测试地址和 PT 版本。地址选活动里未使用的值。本例使用 PC2 和 `192.0.2.233`，该地址只用于定位，正式编辑重新从原题出发。

```bash
pkt-compose pka locate 题目.pka 对照.pka 探针.pka --device PC2 --address 192.0.2.233 -o 定位.json
pkt-compose pka plan 题目.pka --control 对照.pka --probe 探针.pka --binding 定位.json -o 规划.json
pkt-compose pka patch 题目.pka 规划.json --control 对照.pka --probe 探针.pka --binding 定位.json --dry-run
pkt-compose pka patch 题目.pka 规划.json --control 对照.pka --probe 探针.pka --binding 定位.json -o 编辑件.pka
pkt-compose pka audit 题目.pka --control 对照.pka --probe 探针.pka --binding 定位.json --candidate 编辑件.pka -o 预检.json
```

`locate` 先核对可见题面和网络数量，再按终端名、MAC、地址和掩码查找唯一变更。遇到原题中终端状态相同的网络，还要比对图注文字和坐标。PT 迁移前后须能唯一对应并保持索引一致。对照中若还有端口、接线或其他设备配置变化，先排除干扰再定位。8.2.0 打开 Desktop 会在同一台 PC 上留下空的编程目录设置，已单独识别这种变化。证据不足时 `UNKNOWN` 退出 3。后续命令都从三份活动重算定位，不接受仅手填的索引或更换了输入文件的报告。

## 修改与复核

1. `pka requirements` 提供题面分析。只有 `pka plan` 生成的原稿绑定规划可用于 `pka patch`。先看 `review`、`changes`、`runtime`，再决定是否另存。默认把最终 IOS 配置写到运行和启动两处。`--running-only` 用于对照持久化差异。支持范围见[作答编辑](pka-edit.md)。
2. `pka audit` 可以省略 `--candidate` 诊断原稿。核对编辑稿时使用原题的目标模型。`differences` 分设备和阶段记录偏差，`pending` 列出离线无法证明的过程。见[离线预检](pka-audit.md)。
3. 需要 Sticky 学习时，按题面用实机产生流量并另存。`pka persist` 在核准设备、端口和来源后，把该条已学记录写入原格式的两段配置。按[持久化步骤](pka-edit.md#保存-pt-实际学到的-sticky-地址)操作，再次执行 `pka audit`。
4. [原生评分](pka-score.md)用 PT 自己的 `Check Results` 和新进程重开证据。先评分，再做额外通信。普通 `.pkt` 的 `gate` 或离线预检不产生原生分值。

## 验证范围

《基本交换机配置.pka》使用 `legacy` 容器和 4.1 活动根。它给出 11 个顶层区段、7,340 个元素、156 种标签、3 份网络和 6 页说明。每份网络有 1 台 2960-24TT、2 台 PC-PT 和 1 条链路。比较、初始设置、锁定三棵树分别有 692、681、205 个 `NODE`。原载荷末尾有一个 NUL，解析时只在内存视图中移除，封装和复核都保留它。

这份实物的原样副本和重封装副本都与原件逐字节相同。现代根结构覆盖本地构造样本和本题由 PT 8.2.0.0162 回存的活动。

这份题面共 5 个任务、45 步。提取结果列出 23 项最终配置、1 项接线、3 项撤销、5 个临时值和 2 个保存时点。Fa0/18 最终接 PC1，PC2 只在测试端口安全时接入。速率、双工和静态 MAC 均有撤销依据。最后一次题面保存后还有 6 项运行设置，编辑时一并写入启动配置。

本题经 PT 对照确认作答网络编号为 1。成品只修改该网络的设备区，其他区域逐字节不变。预检运行 27/27、启动 22/22。PT 8.2.0.0162 首次打开与独立复开均为 22/22、完成度 100%，分值栏显示 0/0。其他活动须重新定位、审核题面并实测。
