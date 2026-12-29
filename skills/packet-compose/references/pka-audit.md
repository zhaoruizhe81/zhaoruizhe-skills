# PKA 作答网络的离线预检

`pkt_compose.pka_audit.audit(activity, index, *, requirements=None)` 核对一份已定位的网络快照。`index` 从 1 开始，由调用方根据实机定位证据传入。审计只读该快照和[题面目标](pka.md#目标-json)，不从网络顺序、其他快照、比较树或评分反馈推断要求。

命令行先按[定位作答网络](pka.md#定位作答网络)取得三份输入和定位报告。`audit` 复算定位并核对活动定义，再用原题说明页检查候选件。省略 `--candidate` 可检查原稿。

```bash
pkt-compose pka audit 原稿.pka --control 对照.pka --probe 探针.pka --binding 定位.json --candidate 完成版.pka -o 预检.json
```

```python
from pkt_compose import pka, pka_audit, pka_requirements

def check_saved(original_path, saved_path, confirmed_index):
    goals = pka_requirements.analyze(pka.read_activity(original_path))
    saved = pka.read_activity(saved_path)
    return pka_audit.audit(saved, confirmed_index, requirements=goals)
```

省略 `requirements` 时从待核文件自身的说明页提取要求。核对 PT 另存件时，可像上例一样传入原题的完整分析结果，或使用 `pka requirements` 输出的完整 JSON 字典。报告分别记录待核文件和要求来源的版本及 SHA-256。调用方还需独立核验原题、回存件及快照索引的对应关系。非整数、越界索引或不完整的题面模型会触发 `ValueError`。

## 读报告

报告为 `kind=activity-audit`、`schema=1`。`status` 和 `ok` 只表示离线预检结果。任何一项有确定差异时为 `FAIL`。其余情况下，证据不足、题面仍有待确认项或没有最终目标时为 `UNKNOWN`。全部适用的离线项目通过时才是 `PASS` 和 `ok=true`。`delivery_ready` 始终为 `false`。

| 字段 | 核对方式 |
|---|---|
| `source`、`index`、`version`、`requirements` | 核对待验文件、快照序号、快照版本和原题来源。`requirements.external` 标明是否使用外部题面模型 |
| `summary` | `total`、`passed`、`failed`、`unknown` 按最终目标计数。`running` 和 `startup` 分开统计。`differences` 按阶段计数，同一目标可能有两条差异 |
| `checks` | `configuration`、`absent`、`connections` 每项目标一行。`event` 回查题面事件，`source` 给出页、任务、步骤和来源块，`declarations` 可回查地址表 |
| `running`、`startup` | 每项内分别给出 `status`、`actual` 和 `path`。`lines` 是对应配置段中从 1 开始的 `LINE` 序号。`default=true` 标识按缺省值判定。终端地址和物理接线没有 IOS 启动副本，`startup` 为 `null` |
| `differences`、`review` | 前者按设备、范围、字段及阶段给出预期、实际、来源、原因和建议，含证据不足的目标。后者保留题面提取中待确认的要求及来源 |
| `persistence` | `last_save` 和 `not_confirmed_saved` 来自题面的操作时序。`verified`、`failed`、`unknown` 由实际启动状态判定。`restore` 列出运行满足要求但启动不满足的事件编号 |
| `pending` | 每条实机检查均标为 `UNKNOWN`，按动态学习、分阶段连通性、其他查看命令、认证、重开与恢复、原生评分分组 |

例如，题面最后一次保存之后才设置端口安全上限。当前接口若已启用端口安全且省略上限，运行值按默认 `1` 判定。若启动配置仍有 `maximum 2`，该项 `running.status=PASS`、`startup.status=FAIL`。从 `differences` 可回查启动配置行及题面来源。若两份都满足，事件仍保留在题面时序的 `not_confirmed_saved` 中，同时列入 `verified`。

## 核对范围

- 设备按显示名匹配，未命中时查唯一的运行主机名。线路按范围展开，`line con 0` 与 `line console 0` 等价，分开的 VTY 0–4 与 5–15 可一起覆盖 0–15。口令项只报告设置与否和记录一致性。不同的加密表示保留 `UNKNOWN`。报告不含口令原文、密文或口令摘要。题面口令是否生效留在 `pending.authentication`。
- IOS 运行和启动配置按各自的命令顺序读取。端口安全开启后，省略上限和违规动作分别按 `1` 和 `shutdown` 处理。接口段内省略 `shutdown` 按管理启用处理。撤销速率或双工同时检查自动协商标志。静态 MAC 表项和 Sticky 地址分开核对。
- 对要求 Sticky 学习的端口，运行与启动配置分别统计当前有效地址。重复行、超过上限或唯一地址与题面最终接线对端的网卡不符时，报告 `FAIL`，并列出具体配置行。地址依据实际接线的物理口确定，排除蓝牙口。对端、地址归属或上限不明确时保留 `UNKNOWN`。仅启用学习且尚无记录时，配置本身可通过，是否真正学到地址仍需查看 `pending.learning` 和原生检查结果。
- VLAN 检查 `ENGINE/VLANS` 与 `vlan.dat` 的 `FILE_CONTENT/VLANS`。缺表时可用对应配置段中的显式 VLAN 命令。表项重复、表项数异常、表与命令冲突或缺乏依据均保留 `UNKNOWN`。接入 VLAN 由各接口的配置独立核对。
- 主机按实际网卡核对 IPv4、掩码、DHCP 模式和网关，跳过 `eBluetooth`。存在两份网关记录时要求一致。题面只写 `NIC` 且有多张候选网卡时保留 `UNKNOWN`。接线按版本解析数字索引或 `SAVE_REF_ID`，核对实际接口、电源、端口占用和线缆开关。
- `pending.connectivity` 保留条件触发、预期不通、换线时的源主机和恢复后的复测要求。`pending.learning` 记录实际存储的 Sticky 地址条数。启动配置未存地址时，`pending.restore` 会提示重启后重新学习。实际链路状态、动态表项、违规计数、认证结果、ping 和分数均需另行采证。

## 验证记录

《基本交换机配置》原题为 4.1。对照同题的 PT 8.2.0.0162 控制组和单项变动回存件，使用本题已确认的快照 1，逐项核对 23 项最终配置、3 项撤销和 1 项接线。两份回存件只有 PC2 的 IPv4 项 `e75` 变化，从空值变为 `192.0.2.233/24`。其余 26 项一致，蓝牙口未计入网卡。该对照仅证明差异定位能力。

`scripts/test_pka_audit.py` 使用现场构造的活动验证默认值、配置漂移、线路覆盖、口令隐去、网关冲突、硬件口、VLAN 持久化、接线、待测分组和外部原题。合成样例的通过结论只覆盖离线判据。

实物完成版运行核对 27/27，适用的启动核对 22/22。Fa0/18 在运行和启动配置中各有一条属于 PC1 网卡的 Sticky 学习记录，上限为 1。将其中任一配置的地址换成 PC2，或增加第二条地址，均能定位到出错的配置段。上述 22 个启动检查与 [PT 原生评分](pka-score.md)的 22 个项目各有独立依据，数量相同是本题的巧合。
