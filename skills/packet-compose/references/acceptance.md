# 单轮命令回显复判

`pkt_compose.acceptance` 接收 `plan.expand` 的结果。采集端负责核对工程、设备窗口、轮次、时间、截图和文件哈希，再把**同一轮**的原始文本交给 `evaluate`。首次打开、保存重开和断电恢复分别调用。这里不读证据文件，也不声明交付就绪。

```python
from pkt_compose import acceptance, plan

expanded = plan.expand(plan.read_json('examples/basic-lan/plan.json'))
tasks = acceptance.cases(expanded)
assert acceptance.evaluate(expanded, [])['status'] == 'UNKNOWN'
```

`cases` 保留 `flows` 的顺序和全部字段，增加 `source_name`（显示名）、`source_kind`、`dhcp`、`target`（确定的 IP）和 `command`。目标为设备时按地址族取唯一静态地址，歧义或动态地址留空，不猜租约。PC、Laptop、Server 和路由器的 ICMP 使用 `ping <IP>`。尚未支持的协议或源设备保留用例，命令留空。空 `flows` 使 `cases` 抛 `ValueError`，直接复判返回 `FAIL`。

## 采集输入

`observations` 每个用例一项，可乱序。下例的 `ping_text`、`peer_text` 和 `lease_text` 均为原始字符串。忽略采集端附带的判定和收发数。DHCP 源的每条观测都要附本轮 `ipconfig`，同一轮同一源的多条记录可共用同一份原文。

```python
observations = [dict(id='gateway-ping', source='Client', target='192.168.47.1',
                     command='ping 192.168.47.1', output=ping_text, ipconfig=lease_text),
                dict(id='peer-ping', source='Client', target='192.168.47.12',
                     command='ping 192.168.47.12', output=peer_text, ipconfig=lease_text)]
report = acceptance.evaluate(expanded, observations)
```

每份原文都要包含起始提示符、完整命令、响应及同名结束提示符。例如 `C:\>ping 192.168.47.1` 至 `C:\>`，或 `Router5#ping 10.0.0.2` 至 `Router5#`。IOS 提示符核对规划中的 `hostname`。若原文带历史，只读最后一条命令，分页、截断或新命令未结束均待验。单凭文本难以识别整份旧回显的重放，采集端仍要记录本轮输入前后的窗口内容变化。

## 判定范围

- `allow` 要求英文 PT 终端逐包证据与统计一致。PC 类设备核对目标、四条响应、收发丢包数和丢失率，须 4/4。IOS 校验发送目标、逐包符号和成功率，须 5/5。部分成功或零收均失败，保留实际 `sent`、`received`。缺少可靠收发统计时两项为 `null`。
- `ipconfig` 只取规划网卡，允许 IPv4 网关位于 IPv6 网关下一行。按运行配置的 IOS 地址池、排除区间、掩码和默认网关校验，也识别启用的 Server 与 WRT 明确地址范围。拒绝 APIPA、网络地址、广播地址、静态冲突和同轮租约冲突。多池时还要能确定源端到池网关的二层路径。通过后行内给出 `lease`（CIDR）和 `gateway`。这只证明取址符合规划，未验证 DHCP 服务器身份。
- `deny` 收到目标回复即失败。仅零收保持 `UNKNOWN`。支持 IPv4 终端去程显式 ACL 拒绝，需同轮同协议、同地址族的两条 `allow` 通过，一条同源到其他目标，一条其他源到同一目标。回环和自测不充当对照。另在拒绝观测上附下列 `acl` 字段。未支持的服务、无线关联故障、隐式拒绝、经 NAT 后的策略及其他原因均待验。

```python
blocked['acl'] = dict(device='R1', name='ISO-20', before=before_text, after=after_text)
```

`device` 为规划设备 ID。专门在该次拒绝探测前后各取一份 `R1#show access-lists` 至 `R1#` 的原始文本，期间避免其他流量命中同一规则。按规划和本轮租约定位去程接口、方向及首条匹配规则。两份回显均须包含与规划对应的完整 IPv4 ACL、序号及该条 `deny` 的明确计数，例如 `10 deny ip 10.47.0.64 0.0.0.31 10.47.0.96 0.0.0.15 (12 match(es))`。只认这条规则的正增量。未显示初值时不推定为零。成功行的 `controls` 和 `acl` 给出对照 ID、设备、列表、序号及前后计数。

`evaluate` 返回 `ok`、`status`、逐项 `rows`。每行含用例字段、`status`、`reason`、`sent`、`received`，不回传原文、配置或额外元数据。缺观测、未支持或证据不足为 `UNKNOWN`。重复或未声明 ID、来源和目标错配、统计矛盾或实测与预期相反为 `FAIL`。有失败优先报失败，全部 `PASS` 才有 `ok=true`。调用入口可按项目惯例映射 `PASS` / `FAIL` / `UNKNOWN` 到退出码 `0` / `1` / `3`，输入错误为 `2`。

从仓库根目录执行 `python3 -B scripts/test_acceptance.py` 验证转录夹具，成功退出 `0`，断言失败退出 `1`。夹具参照开发机 `out/compose/evidence/` 中的首次、重开、无线、IPv6、PPP 和 ACL 记录。

## 实机隔离样例

[访客隔离](../examples/campus/acl-check.json)用独立 ICMP 需求覆盖同源、同目标和策略命中。Windows 英文 PT 8.2.0.0162 首次和回存重开后均观测到 GuestProbe 到 StaffProbe 4/4、StaffProbe 到 Web 4/4、GuestProbe 到 Web 0/4。最后一项来自网关的不可达消息不算目标回复。正式探测前先预热一次，让 PT 显示计数。两轮的 `ISO-20` 第 10 行都从 4 增至 8。预热原文另存，不计入正式统计。此结果只覆盖这里的 ICMP 要求，原园区样例的 HTTP 要求需另外验证。

```bash
pkt-compose build examples/campus/acl-check.json -o out/acl-lab
pkt-compose run examples/campus/acl-check.json out/acl-lab/acl-check.pkt -o out/acl-run
pkt-compose accept examples/campus/acl-check.json out/acl-run
```
