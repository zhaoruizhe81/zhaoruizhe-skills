# PKA 作答网络的预演与另存

先通过 [PKA 活动索引与题面](pka.md) 核对原稿，再用独立的 PT 操作确认哪一个快照承载当前作答。索引从 1 开始。快照顺序、设备名和空白配置都不足以确定角色。即使两份快照完全相同，也要分别核对索引。原稿和 PT 回存件的身份不同，需要分别生成规划。

## 从题面生成规划

已取得 `pka locate` 的定位报告后，给 `plan`、`patch` 和 `persist` 传入同一组原稿、未改的 PT 回存件、单项变更的 PT 回存件和定位报告。命令会用这组证据复算快照索引。这里假设定位报告为 `定位.json`。

```bash
pkt-compose pka plan 原稿.pka --control 对照.pka --probe 探针.pka --binding 定位.json -o 规划.json
pkt-compose pka patch 原稿.pka 规划.json --control 对照.pka --probe 探针.pka --binding 定位.json --dry-run
pkt-compose pka patch 原稿.pka 规划.json --control 对照.pka --probe 探针.pka --binding 定位.json -o 编辑件.pka
```

`pkt_compose.pka_edit.plan(activity, index)` 读取 `pka.read_activity` 返回的活动和已确认的索引。下面的函数将预演和另存分开，用 `approved_index` 传入外部核验结果。

```python
import json
from pkt_compose import pka, pka_edit

def preview(source, approved_index):
    activity = pka.read_activity(source)
    spec = pka_edit.plan(activity, approved_index)
    return json.dumps(spec, ensure_ascii=False, indent=2)

def save_copy(source, approved_index, plan_json, destination):
    spec = json.loads(plan_json)
    return pka_edit.apply(source, approved_index, spec, destination)
```

| 规划字段 | 核对内容 |
|---|---|
| `source`、`snapshot` | 原文件和 XML 身份、选定快照的索引、标签、版本及原始片段 SHA-256 |
| `final` | 题面解析器归并出的最终配置、明确撤销的项目和最终接线 |
| `provenance` | 按事件编号查页、任务、步骤、来源块及操作类型。`declarations` 可追到地址表 |
| `temporary`、`saves`、`persistence` | 临时值失效的时点、题面明确要求的保存及其后未确认保存的改动 |
| `vlan_resets` | 同一设备先删除 `vlan.dat` 再重载的两条事件依据 |
| `changes` | 会发生修改的设备、XML 编辑次数和该设备对应的题面配置事件。编辑次数按 XML 片段统计 |
| `runtime`、`review` | 前者列出待实测的 Sticky 学习，后者列出阻止写出的歧义或未支持目标 |

`plan` 返回可直接往返 JSON 的原始规划。`apply(source, index, plan)` 省略输出路径时只预演，可传活动实例或文件路径。正式另存时 `source` 传原稿路径，`output` 传未占用的 `.pka` 路径。`apply` 按当前原稿和索引重新生成完整规划，任何目标、来源、类型或身份不一致都会报错。另存时使用重算结果，外部 JSON 中的命令没有执行入口。

## 修改范围与保存

- 只在指定快照的 `NETWORK/DEVICES` 内修改目标设备。按原稿的设备标识和端口核对现有接线，保留整段 `LINKS`。临时换线与清表等过程操作不在离线编辑中执行。
- PC 需有唯一可识别的有线 IPv4 网卡。写入题面指定的静态地址和掩码，关闭该网卡的 DHCP。仅在题面指定网关时更新设备网关和相应的端口网关。保留 DNS 等无关字段。
- 交换机按槽位核对物理口。合并主机名、管理接口、默认网关、接入 VLAN、端口安全及线路配置。原稿把 VTY 分成多段时逐段核对覆盖范围。按撤销项移除指定的静态 MAC、固定速率和双工命令，恢复原有物理自动协商开关。
- 默认 `persist=True` 将最终运行配置完整同步到启动配置，缺少该段时补建。题面最后一次保存后的设置也会同步，规划仍保留原题的保存边界。更新运行 VLAN 表和原有 `vlan.dat` 内的表及计数。只有题面明确删除 VLAN 数据库并随后重载，才清除未再声明的非默认 VLAN。未见原生 `vlan.dat` 时保留显式 IOS 声明，文件系统恢复情况需实测。
- `persist=False` 保留原有 `STARTUPCONFIG` 和 `vlan.dat`，只编辑运行侧和题面要求的终端字段。这种副本适合对照启动恢复情况。
- 认证命令仅在编译时按可见说明页的来源块取值。规划与回报不含口令、对应摘要或整段 IOS。活动文件仍含原题和原生设备配置，应按含实验凭据的文件保管。

缺少题面、来源不明、存在未识别目标、设备或接口有歧义、现有接线不符等情况会返回 `UNKNOWN` 并保持 `output=null`。`patch` 不自动换线，不复现中间故障，也不写入动态学习记录、连通性结果或评分。

## 保存 PT 实际学到的 Sticky 地址

在 PT 打开编辑件的独立副本，恢复题面要求的最终接线，由预期终端向管理接口发送流量。核对端口安全状态、地址学习和连通性，保存一份新的活动。以下示例把这份 PT 回存件称为 `学习后.pka`。

```bash
pkt-compose pka persist 原稿.pka 编辑件.pka 学习后.pka --control 对照.pka --probe 探针.pka --binding 定位.json --dry-run
pkt-compose pka persist 原稿.pka 编辑件.pka 学习后.pka --control 对照.pka --probe 探针.pka --binding 定位.json -o 已持久化.pka
```

Python 入口是 `pkt_compose.pka_persist.persist(source, index, edited, learned, output=None, *, native_index=None)`。四个文件参数传路径。`index` 用于原稿和编辑件，`native_index` 用于 PT 回存件，省略时沿用 `index`。两者都从 1 开始，须由调用方确认。省略 `output` 只预演。输入冲突、证据缺失和目标已存在均会报错，不发布副本。

本流程支持一条已学习但尚未写入启动配置的 Sticky 记录。核对顺序如下。

1. 重算原稿的默认持久化规划，要求 `edited` 的容器格式及完整 XML 与重算结果相同。运行侧专用副本及手工改动过的编辑件不满足此条件。
2. 比对原稿和 PT 回存件的可见说明页。从各自指定的作答网络核对有线设备、网卡身份、接线、VLAN 表和配置目标。允许 PT 升级时重建设备引用、增加蓝牙模块和配电设备。回存件原有启动配置逐行核对。
3. 目标接口的运行配置须有唯一一条学习记录，地址必须属于最终接线对端的唯一网卡。缺失、错端口、错网卡、重复行、配置冲突或多个候选目标都会中止。没有实际学习行时，工具不会从 PC 地址推算一行。
4. 仅将核实过的原生命令分别插在 `edited` 运行与启动配置的 Sticky 启用行后面。独立解码暂存件并核对这两行的位置、内容、网卡和原题目标。移除新增的两行后，整个载荷必须与 `edited` 逐字节相同。发布前再次核对三份输入文件。

回报列明输入身份、快照索引、目标设备、接口、对端和改动的配置段，省略网卡地址、认证内容及 IOS 原文。`native_auth_changed=true` 表示 PT 运行侧的特权口令存储表示有变化，工具保留编辑件原有认证配置，`authentication=UNKNOWN` 需实机核对。离线核验能确认回存内容与接线和题面一致，实际学习过程仍由同轮 PT 操作记录证明。`verified=true` 仅表示本次文件回读通过，另存后仍需在 PT 独立重开、核对连通性和原生结果。

## 回读与证据

`publish_file` 在目标同目录暂存，独立回读并比对容器格式、完整载荷、作答设备区前后所有字节和原稿。重算后仍需修改时停止发布。再次编辑同一成品需从成品重新生成规划，零差异时直接保留原文件字节。预览的 `verified=false` 表示没有磁盘回读。

`scripts/test_pka_edit.py` 使用合成双快照覆盖旧式数字引用和新式 `SAVE_REF_ID`、同内容不同索引、计划变更、接线错误、原稿并发修改、暂存件损坏和幂等另存。两种实物的离线检查分别使用 4.1 原稿及 PT 8.2.0.0162 的未改配置回存件。前者保留一个末尾 NUL，后者保持无 NUL。离线 `PASS` 只说明本轮规划或另存检查通过。登录、实际的 Sticky 学习、连通性、保存重开及原生评分由后续实机流程单独验收。

`scripts/test_pka_persist.py` 覆盖异版、不同快照索引、错误来源、空地址、冲突记录、错接线、配置漂移与发布竞争。在本轮 4.1 编辑件和 PT 8.2.0.0162 真实回存件上，回存件的运行与启动配置分别有 1 和 0 条目标学习记录。持久化副本两处各有 1 条，移除这两行后与 4.1 编辑件的完整 XML 一致。
