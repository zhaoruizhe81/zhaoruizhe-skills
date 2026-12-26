"""验收断言：配置灌完之后，用设备自己的命令行证明网是通的。

能自动验的：跨 VLAN 路由、站点互通、出口可达、OSPF 邻居、接口 up。
不能自动验的：ACL 拦截效果 —— 需要终端从源网段发包，而 eNSP 的 PC
没有 console 口（com_port=0），只能手工点开验证。

同机 SVI 间的 ping 只能验证网关地址，跨 VLAN 转发仍需终端验证。

eNSP 精简版 VRP 的 `ping` 要求**选项全部放在目标地址前面**：
`ping -c 3 -a <源> <目标>`；写成 `ping <目标> -c 3` 会报
`Too many parameters`，`-a` 与 `-c` 同样不能放在目标后面。
"""

from __future__ import annotations

import re
from time import perf_counter
from collections import Counter, defaultdict
from ipaddress import IPv4Address, IPv4Interface, IPv4Network, IPv6Interface
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from ..compiler.config import NAT_ACL_BASE, _svi_cidr, _v6_gateway, nat_acl_rules, needs_nat_acl
from ..lib.models import get_spec
from .console import ERROR_MARKERS, MORE_PATTERN, PROMPT_ANY, ConsoleConfig, ConsoleError, ConsoleSession, saved_name_matches
from .topology import TopoEntry, reachable_devices


@dataclass
class Check:
    name: str
    device: str
    command: str
    kind: str = "ping"
    expect: str = ""
    manual: bool = False
    ap_names: tuple[str, ...] = ()
    required: tuple[str, ...] = ()
    control: str = ''
    radios: tuple[tuple[str, str], ...] = ()


@dataclass
class CheckResult:
    check: Check
    ok: bool
    detail: str = ""
    pending: bool = False
    reused: bool = False

    @property
    def status(self) -> str:
        if self.check.manual or self.pending:
            return "MANUAL"
        return "PASS" if self.ok else "FAIL"


@dataclass
class AcceptanceReport:
    results: list[CheckResult] = field(default_factory=list)
    uncovered: list[str] = field(default_factory=list)
    timings: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return sum(r.status == "PASS" for r in self.results)

    @property
    def auto_total(self) -> int:
        return sum(r.status != 'MANUAL' for r in self.results)

    @property
    def all_ok(self) -> bool:
        return self.auto_total > 0 and self.passed == self.auto_total and not any(r.pending for r in self.results)

    def text(self) -> str:
        summary = f"自动 {self.passed}/{self.auto_total} 通过" if self.auto_total else "无自动用例，验收失败"
        lines = [f"验收结果：{summary}，手工待验 {len(self.results) - self.auto_total} 条"]
        lines.extend(f'  未覆盖  {item}' for item in self.uncovered)
        for r in self.results:
            lines.append(f"  {r.status}  {r.check.name}")
            lines.append(f"        {r.check.device}> {r.check.command}")
            if r.status != 'PASS' and r.detail:
                for ln in r.detail.splitlines()[-4:]:
                    lines.append(f"        | {ln}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """验收记录。全量运行配置只保留撤销检查所需的行。"""
        return {
            **self.metadata,
            'timings': self.timings,
            "passed": self.passed,
            "total": len(self.results),
            "auto_total": self.auto_total,
            "manual": len(self.results) - self.auto_total,
            "all_ok": self.all_ok,
            'uncovered': self.uncovered,
            "cases": [{
                "id": i + 1,
                "status": r.status,
                "manual": r.status == 'MANUAL',
                'kind': r.check.kind,
                'reused': r.reused,
                "device": r.check.device,
                "title": r.check.name,
                "command": r.check.command,
                "expect": r.check.expect,
                "output": r.detail.strip(),
            } for i, r in enumerate(self.results)],
        }


def _svi_ip(p, svi) -> str | None:
    """SVI 可能只声明了 VLAN，地址由站点网段 + 网关主机号推导。
    和 compiler 用同一套规则，否则验收用例会指向空地址。"""
    try:
        return (svi.ip or _svi_cidr(p, svi.site, svi.vlan)).split("/")[0]
    except (KeyError, ValueError):
        return None


def _server_ip(p) -> str | None:
    """外网服务器地址：Server 既可能写 ports（老写法）也可能写 terminal。"""
    for d in p.devices:
        if d.model != "Server":
            continue
        if d.terminal and d.terminal.ip:
            return d.terminal.ip.split("/")[0]
        if d.ports and d.ports[0].ip:
            return d.ports[0].ip.split("/")[0]
    return None


def _iface(name):
    return re.sub(r'^ge(?=\d)', 'gigabitethernet', ''.join(name.lower().split()))


def _ospf_peers(p):
    # 每根线按线上标签连接两端。无标签帧在各端映射到本地 access VLAN / PVID。
    devices = {d.name: d for d in p.devices}
    graph = defaultdict(set)

    def endpoint(name, port):
        d = devices[name]
        port = _iface(port)
        pt = next((x for x in d.ports if _iface(x.port) == port), None)
        if pt and pt.type == 'unused':
            return {}
        if pt and pt.type == 'routed':
            return {None: (name, port)}
        subs = {s.vlan: (name, f'{port}.{s.vlan}') for s in d.subinterfaces if _iface(s.port) == port}
        if subs or (not pt and get_spec(d.model).category != 'switch'):
            return subs
        if not pt or pt.type == 'access':
            return {None: (name, f'vlanif{pt.vlan if pt else 1}')}
        native = pt.pvid or 1
        return {None if v == native else v: (name, f'vlanif{v}') for v in [1, *pt.allow]}

    for link in p.links:
        if link.a not in devices or link.b not in devices:
            continue
        left, right = endpoint(link.a, link.a_port), endpoint(link.b, link.b_port)
        for tag in left.keys() & right.keys():
            graph[left[tag]].add(right[tag])
            graph[right[tag]].add(left[tag])

    members = defaultdict(list)
    for d in p.devices:
        if not d.ospf:
            continue
        interfaces = [(pt.port, pt.ip) for pt in d.ports if pt.type == 'routed']
        interfaces.extend((f'Vlanif{s.vlan}', s.ip or _svi_cidr(p, s.site, s.vlan)) for s in d.svis)
        interfaces.extend((f'{s.port}.{s.vlan}', s.ip or _svi_cidr(p, s.site, s.vlan)) for s in d.subinterfaces if not s.ipv6_only)
        for interface, cidr in interfaces:
            ip = IPv4Interface(cidr)
            for area in d.ospf.areas:
                if any(ip.ip in IPv4Network(net, strict=False) for net in area.networks):
                    aid = str(IPv4Address(int(area.area) if str(area.area).isdigit() else area.area))
                    members[d.name, _iface(interface)].append((aid, ip.network, d.ospf.router_id))

    peers = defaultdict(list)
    for start, local in members.items():
        seen, pending = {start}, [start]
        while pending:
            for node in graph[pending.pop()] - seen:
                seen.add(node)
                pending.append(node)
        for area, net, _ in local:
            ids = sorted(rid or '?' for node in seen if node[0] != start[0]
                         for a, n, rid in members.get(node, ()) if (a, n) == (area, net))
            if ids:
                peers[start[0]].append(f'{area} {start[1]} {" ".join(ids)}')
    return peers


def uncovered_items(p):
    return [f'{d.name} {item}' for d in p.devices for item in (
        [f'静态路由 {r.dest} 经 {r.next_hop or r.interface}' for r in d.routes] +
        [f'二层端口 {pt.port} {pt.type}' for pt in d.ports if pt.type in ('access', 'trunk', 'hybrid')])]


def derive_checks(p) -> list[Check]:
    """从规划里推出可自动执行的用例。

    判断依据全部来自结构特征（有没有 SVI、有没有子接口、有没有 NAT），
    不看 role —— role 是给人看的自由文本，不可靠。
    """
    checks: list[Check] = []

    # 1. 每个站点内部：网关设备 ping 本站点其它 VLAN 的网关
    for site in p.sites:
        gw_dev = next((d for d in p.devices
                       if d.site == site.code and len(d.svis) >= 2), None)
        if not gw_dev:
            continue
        gws = [(s.vlan, _svi_ip(p, s)) for s in gw_dev.svis]
        gws = [(v, ip) for v, ip in gws if ip]
        for i, (v1, ip1) in enumerate(gws):
            for v2, ip2 in gws[i + 1:]:
                checks.append(Check(
                    f"{site.code} 跨 VLAN {v1}→{v2}（仅本机网关地址）",
                    gw_dev.name, f"ping -c 5 -a {ip1} {ip2}",
                ))

    # 2. 站点互联：SVI 最多的那台（通常是总部核心）ping 各分店子接口
    core = max((d for d in p.devices if d.svis),
               key=lambda d: len(d.svis), default=None)
    if core:
        src = _svi_ip(p, core.svis[0])
        for site in p.sites:
            if not src or site.code == core.site:
                continue
            br = next((d for d in p.devices
                       if d.site == site.code and d.subinterfaces), None)
            if not br:
                continue
            dst = _svi_ip(p, br.subinterfaces[0])
            if not dst:
                continue
            checks.append(Check(f"{core.site}→{site.code} 站点互通",
                                core.name, f"ping -c 5 -a {src} {dst}"))

    # 3. 出口 NAT：有 NAT 的设备 ping 外网服务器；再用设备自己的 display 核对
    #    NAT 绑定与 ACL 规则和规划一致（数据面证据要靠 PC 截图 + 抓包）
    server = _server_ip(p)
    for d in (x for x in p.devices if x.nat):
        if server:
            checks.append(Check(f"{d.name} 出口可达外网服务器", d.name,
                                f"ping -c 5 {server}"))
        for n in d.nat:
            acl_no = n.acl or NAT_ACL_BASE
            checks.append(Check(f"{d.name} NAT 绑定 {n.interface}（ACL {acl_no} easy-ip）",
                                d.name, "display nat outbound", kind="nat",
                                expect=f"{n.interface} {acl_no} easyip"))
        # 显式 ACL 由下方统一核对。默认 ACL 是编译器根据业务网段生成的。
        if needs_nat_acl(d):
            for rule in nat_acl_rules(p):
                checks.append(Check(f"{d.name} NAT ACL {NAT_ACL_BASE} 含「{rule}」",
                                    d.name, f"display acl {NAT_ACL_BASE}", "acl_rule", rule))

    # 3b. 设备级累计计数，不能证明某个终端已取址。
    for d in p.devices:
        if d.dhcp_enable and (any(s.dhcp for s in d.svis) or any(s.dhcp for s in d.subinterfaces)):
            checks.append(Check(f"{d.name} DHCP 已发送 Offer 和 ACK", d.name,
                                "display dhcp server statistics",
                                kind="dhcp", expect="Offer > 0, ACK > 0"))

    # 3c. ACL 规则落地
    for d in p.devices:
        for a in d.acls:
            for rule in a.rules:
                checks.append(Check(f"{d.name} ACL {a.number} 含「{rule}」", d.name,
                                    f"display acl {a.number}",
                                    kind="acl_rule", expect=rule))
        for a in d.acl_applies:
            checks.append(Check(f"{d.name} ACL {a.acl} 已应用 {a.interface} {a.direction}",
                                d.name,
                                f"display current-configuration interface {a.interface}",
                                kind="acl_apply",
                                expect=f"traffic-filter {a.direction} acl {a.acl}"))
        if d.ipv6_acls or d.ipv6_acl_applies:
            from ..compiler.ipv6_acl import ipv6_acl_checks
            checks.extend(ipv6_acl_checks(d, Check))

    # 3d. 只检查规划明确要求的 Telnet 状态。
    for d in p.devices:
        if d.telnet:
            checks.append(Check(f"{d.name} Telnet 服务已启用", d.name,
                                "display telnet server status",
                                kind="telnet", expect="TELNET IPV4 server :Enable"))
        elif d.disable_switch_telnet:
            checks.append(Check(f'{d.name} IPv4 和 IPv6 Telnet 服务已关闭', d.name,
                                'display telnet server status', 'telnet_off', 'IPv4+IPv6 Disable'))

    # 3e. WLAN：AP 在线 + VAP 广播 SSID
    for d in p.devices:
        if d.wlan:
            names = d.wlan.aps if d.wlan.aps is not None else [
                x.name for x in p.devices if x.site == d.site and get_spec(x.model).category == "ap"]
            checks.append(Check(f"{d.name} AP 全部 nor", d.name,
                                "display ap all", "ap", "nor", ap_names=tuple(names)))
            # AP6050 在 AC6005 的 radio all 下应同时出现 RfID 0、1。
            radios = tuple((name, radio) for name in names if p.device(name).model == 'AP6050'
                           for radio in ('0', '1'))
            checks.append(Check(f"{d.name} VAP 已广播 SSID {d.wlan.ssid}", d.name,
                                "display vap all", "vap", d.wlan.ssid, ap_names=tuple(names), radios=radios))
            from ..lib.settings import stable_mac
            for sta in p.devices:
                if sta.model != 'STA' or sta.site != d.site:
                    continue
                local = tuple(n for n in names if p.device(n).site == sta.site)
                mac = stable_mac(sta.name).replace('-', '').lower()
                vlan = d.wlan.vlan
                cidr = _svi_cidr(p, sta.site, vlan)
                checks.append(Check(f'{sta.name} 无线关联、地址与反向 ping', d.name,
                                    'display station all', 'station',
                                    f'{mac[:4]}-{mac[4:8]}-{mac[8:]} {vlan} {cidr} {d.wlan.ssid}',
                                    ap_names=local))

    # 3f. IPv6 地址已配在三层接口上
    for d in p.devices:
        if not d.ipv6:
            continue
        interfaces = [(f'Vlanif{s.vlan}', s) for s in d.svis]
        interfaces.extend((f'{s.port}.{s.vlan}', s) for s in d.subinterfaces)
        addresses = []
        for interface, s in interfaces:
            addr = s.ipv6 or _v6_gateway(p, s.site, s.vlan)
            if addr:
                addresses.append(f'{_iface(interface)} {addr}')
                checks.append(Check(f'{d.name} IPv6 前缀 {interface}', d.name,
                                    f'display current-configuration interface {interface}',
                                    'ipv6_prefix', addr))
        if addresses:
            checks.append(Check(f"{d.name} IPv6 双栈地址", d.name,
                                "display ipv6 interface brief",
                                kind="ipv6", expect="\n".join(addresses)))

    from ..spec.lint import _interfaces
    for d in p.devices:
        if d.spec.console and d.spec.category != 'ap':
            for port, ip in _interfaces(p, d).items():
                checks.append(Check(f'{d.name} {port} IPv4 {ip}', d.name,
                                    'display ip interface brief', 'ipv4', f'{port} {ip}'))
    for index, flow in enumerate(p.flows):
        title = f'flows[{index}] {flow.source} → {flow.destination} IPv{flow.family} {flow.protocol} {flow.expect}'
        cmd = 'ping ' + ('ipv6 ' if flow.family == 6 else '') + f'-c 5 {flow.destination}'
        def automatic(name):
            spec = p.device(name).spec
            return spec.console and spec.category != 'ap'
        manual = flow.protocol != 'icmp' or not automatic(flow.source)
        if flow.protocol != 'icmp':
            cmd = f'人工验证 {flow.protocol} {flow.destination}'
            if flow.source_port or flow.destination_port:
                cmd += f' 源端口 {flow.source_port or "任意"} 目的端口 {flow.destination_port or "任意"}'
        if flow.expect == 'deny' and not manual and flow.control and automatic(flow.control):
            checks.append(Check(title + ' 对照可达', flow.control, cmd, 'control', 'allow'))
        checks.append(Check(title, flow.source, cmd, 'flow', flow.expect, manual, control=flow.control))

    # 3g. 配置已保存（打开工程即生效的前提）
    for d in p.devices:
        spec = get_spec(d.model)
        if spec.console and spec.category not in ("ap", "terminal"):
            checks.append(Check(f"{d.name} 已保存配置中的设备名", d.name,
                                "display saved-configuration | include sysname",
                                kind="sysname", expect=f"sysname {d.name}"))
            if d.wlan:
                checks[-1].required = (f'ssid {d.wlan.ssid}', f'service-vlan vlan-id {d.wlan.vlan}',
                                       f'ap-group name {d.wlan.ap_group}')
                checks[-1].ap_names = tuple(d.wlan.aps or ())

    # 4. OSPF 邻居
    peers = _ospf_peers(p)
    for d in p.devices:
        if d.ospf:
            header = f'OSPF Process {d.ospf.process} with Router ID {d.ospf.router_id or "?"}'
            checks.append(Check(f"OSPF 邻居 {d.name}", d.name,
                                "display ospf peer brief", kind="ospf",
                                expect='\n'.join([header, *peers[d.name]])))

    # 5. ACL 只能手工验 —— 终端在 eNSP 里没有 console 口
    for d in p.devices:
        for a in d.acl_applies:
            checks.append(Check(f"ACL {a.acl} 拦截效果（{a.interface} {a.direction}）",
                                d.name, "（需在终端上从源网段 ping 目标网段）", manual=True))

    # 6. 终端侧截图：作业要求 ping 覆盖同 VLAN / 跨 VLAN / 到出口，
    #    这些必须从 PC 发起，eNSP 的 PC 没有 console，只能手工点开
    checks.append(Check("终端侧 ping 截图（同 VLAN / 跨 VLAN / 到外网）",
                        "任意 PC", f"ping 同网段主机 / 其它 VLAN 网关 / {server or '外网服务器'}",
                        manual=True))
    groups = defaultdict(list)
    for c in checks:
        if c.kind in ('acl_rule', 'ipv6_acl_rule'):
            groups[c.device, c.command].append(c)
    for group in groups.values():
        required = tuple(c.expect for c in group)
        for c in (group if group[0].kind == 'ipv6_acl_rule' else group[:1]):
            c.required = required
    return checks


def _ping_ok(out: str) -> bool:
    # 首包常因 ARP 丢失。收包计数优先，只有缺失计数时才接受独立的零丢包统计。
    received = re.findall(r"(?im)^\s*(\d+)\s+packet(?:\(s\)|s?)\s+received\s*$", out)
    loss = re.findall(r"(?im)^\s*(\d+(?:\.\d+)?)%\s+packet loss\s*$", out)
    if len(loss) > 1 or (loss and float(loss[0]) >= 100):
        return False
    if received:
        return len(received) == 1 and int(received[0]) > 0
    return len(loss) == 1 and bool(re.fullmatch(r"0(?:\.0+)?", loss[0]))


def _interface_lines(check: Check, lines: list[str]):
    interface = _iface(check.command.lower().partition(" interface ")[2])
    active = False
    for line in lines:
        if line.startswith("interface "):
            active = _iface(line.removeprefix("interface ")) == interface
        elif line in ("#", "quit", "return"):
            active = False
        elif active:
            yield line


def _ospf_ok(expect, lines):
    header, *groups = expect.lower().splitlines()
    headers = [line for line in lines if line.startswith('ospf process ')]
    if not groups or len(headers) != 1:
        return False
    prefix, wanted_id = header.rsplit(' ', 1)
    if not headers[0].startswith(prefix + ' '):
        return False
    local = headers[0][len(prefix)+1:]
    def valid_id(value):
        try:
            return not IPv4Address(value).is_unspecified
        except ValueError:
            return False
    if not valid_id(local) or wanted_id not in ('?', local):
        return False
    rows = {}
    for line in lines:
        row = re.fullmatch(r'([\d.]+) (\S+) ([\d.]+) (\S+)', line)
        if row:
            key = row[1], _iface(row[2]), row[3]
            if key in rows or row[3] == local or not valid_id(row[3]):
                return False
            rows[key] = row[4]
    for group in groups:
        area, interface, *ids = group.split()
        peers = {rid: state for (a, iface, rid), state in rows.items() if (a, iface) == (area, interface)}
        if len(peers) != len(ids) or any(rid != '?' and rid not in peers for rid in ids):
            return False
        states = list(peers.values())
        # 广播网中 DROTHER 之间可为 2-Way，但应与 DR 和 BDR 建立全邻接。
        if states.count('full') < min(2, len(ids)) or set(states) - {'full', '2-way'}:
            return False
    return len(rows) == sum(len(g.split()) - 2 for g in groups)


def _ipv6_ok(expect, lines):
    # VRP brief 通常将地址另列一行且省略前缀，前缀另查接口配置。
    wanted = {name: IPv6Interface(addr) for name, addr in
              (line.split() for line in expect.splitlines())}
    found = set()
    active = None
    for line in lines:
        row = re.fullmatch(r'(\S+) (\*?down|up) (down|up)(?: (.*))?', line)
        if row:
            active = _iface(row[1])
            if active in wanted and (row[2], row[3]) != ('up', 'up'):
                return False
            line = row[4] or ''
        elif not line.startswith('[ipv6 address]'):
            active = None
        if active not in wanted:
            continue
        for token in line.removeprefix('[ipv6 address]').split():
            try:
                addr = IPv6Interface(token)
            except ValueError:
                continue
            if addr.ip == wanted[active].ip:
                if '/' in token and addr != wanted[active]:
                    return False
                found.add(active)
    return found == wanted.keys()


def _wireless_ok(check: Check, out: str) -> bool:
    # AC6005 的 AP 和 VAP 表首列都是数字 ID。忽略标题、状态图例和汇总。
    online = set()
    active = Counter()
    ap_ids = {}
    for line in out.splitlines():
        row = line.split(maxsplit=8)
        if not row or not row[0].isdigit():
            continue
        if check.kind == "ap":
            # ID MAC Name Group IP Type State STA Uptime
            if len(row) < 7 or row[6].lower() != "nor":
                return False
            online.add(row[2])
        # AP-ID Name RfID WID BSSID Status Auth-type STA SSID
        elif len(row) == 9 and row[1] in check.ap_names and row[3] == '1':
            if row[5].upper() != 'ON' or row[8].strip() != check.expect:
                return False
            if ap_ids.setdefault(row[1], row[0]) != row[0]:
                return False
            active[row[1], row[2]] += 1
    if check.kind == 'vap':
        return (bool(active) and active == Counter(check.radios) and ap_ids.keys() == set(check.ap_names)
                and len(set(ap_ids.values())) == len(ap_ids))
    return bool(online) and online.issuperset(check.ap_names)


def _removal_evidence(out):
    """整份运行配置可能含凭据。只为撤销断言保留必要行与完整性标记。"""
    if any(marker in out for marker in ERROR_MARKERS) or MORE_PATTERN.search(out):
        return '运行配置回显报错或分页未完成'
    lines = []
    for raw in re.sub(r'\x1b\[\d*[dD]', ' ', out).splitlines():
        line = ' '.join(raw.split())
        if re.fullmatch(r'#|return|sysname \S+|interface [\w./ -]+|<[^<> ]+>', line, re.I):
            lines.append(line)
        elif m := re.match(r'(dhcp enable|dhcp select \w+|ospf \d+|nat outbound \d+|'
                           r'acl (?:ipv6 )?number \d+|traffic-filter (?:inbound|outbound) '
                           r'(?:ipv6 acl|acl ipv6|acl) \d+)(?: |$)', line, re.I):
            lines.append(m[1])
        elif re.match(r'^(?:interface|traffic-filter|dhcp select|nat outbound|acl|ospf)(?: |$)', line, re.I):
            return '运行配置含未识别的绑定或视图，需现场核对'
    return '\n'.join(lines)


def _removed(check, out):
    lines = out.splitlines()
    if [line for line in lines if line.startswith('sysname ')] != [f'sysname {check.device}']:
        return False
    while lines and lines[-1] == f'<{check.device}>':
        lines.pop()
    if lines[-2:] != ['#', 'return'] or lines.count('return') != 1 or any(s.startswith('<') for s in lines):
        return False
    port, command = check.expect.lower().split(' ', 1)
    scope = '全局'
    for line in lines:
        line = line.lower().replace(' acl ipv6 ', ' ipv6 acl ')
        if line == '#':
            scope = '全局'
        elif line.startswith('interface '):
            scope = _iface(line[10:])
        elif line == command and (port == '全局' or scope == _iface(port)):
            return False
    return True


def ipv4_values(out, port):
    return [' '.join(row[1:4]).lower() for line in out.splitlines() if len(row := line.split()) >= 2 and _iface(row[0]) == _iface(port)]


def _acl_conflict(check, out):
    number = check.command.split()[-1]
    actual = []
    clean = re.sub(r'\x1b\[\d*[dD]', ' ', out.lower())
    headers = re.findall(r'(?m)^\s*(?:basic|advanced) acl (\d+)\b(?:,\s*(\d+) rules?)?', clean)
    if len(headers) != 1 or headers[0][0] != number:
        return 'ACL 表头缺失或编号不符'
    for raw in clean.splitlines():
        line = ' '.join(raw.split())
        if line.startswith('rule '):
            actual.append(re.sub(r' \(\d+ match(?:es)?\)$', '', line))
    expected = [' '.join(r.lower().split()) for r in check.required]
    if all(r.split()[1].isdigit() for r in expected):
        expected.sort(key=lambda r: int(r.split()[1]))
    from itertools import zip_longest
    for i, (want, got) in enumerate(zip_longest(expected, actual), 1):
        if want and got and not want.split()[1].isdigit():
            got = re.sub(r'^rule \d+ ', 'rule ', got)
        if want != got:
            return f'ACL {number} 第 {i} 条冲突，期望 {want or "无"}，实测 {got or "缺失"}'
    if headers[0][1] and int(headers[0][1]) != len(actual):
        return f'ACL {number} 回显条数不完整'
    return ''


def _matches(check: Check, out: str) -> bool:
    kind, expect = check.kind, check.expect
    if check.manual or not out.strip() or any(marker in out for marker in ERROR_MARKERS):
        return False
    if kind == 'flow' and expect == 'deny':
        return False  # 需等同轮的对照探测返回后才能判定
    if kind in ('ping', 'control', 'flow'):
        return _ping_ok(out)
    if kind == 'ipv4':
        port, ip = expect.split()
        values = ipv4_values(out, port)
        return len(values) == 1 and bool(re.fullmatch(re.escape(ip) + r' up(?:\([ls]\))? up(?:\([ls]\))?', values[0]))
    if not expect:
        return False
    if kind == "contains":
        return expect in out
    if kind == "contains_ci":
        return expect.lower() in out.lower()
    if kind == "absent":
        return expect not in out
    if kind == "gt0":
        m = re.search(expect, out)
        return bool(m and int(m.group(1)) > 0)
    if kind == "sysname":
        names = re.findall(r'(?im)^[ \t]*(?:display saved-configuration \| include sysname[ \t]+)?sysname[ \t]+(\S+)', out)
        prompts = re.findall(r'(?m)^<([^<>\r\n]+)>', out)
        return (saved_name_matches(out, expect) and names == [check.device]
                and all(name == check.device for name in prompts))
    if kind in ("ap", "vap"):
        return _wireless_ok(check, out)
    lines = [" ".join(line.lower().split()) for line in out.splitlines()]
    if kind == 'dhcp':
        for field in ('offer', 'ack'):
            counts = [m[1] for line in lines if (m := re.fullmatch(fr'dhcp {field} *: *(\d+)', line))]
            if len(counts) != 1 or int(counts[0]) == 0:
                return False
        return True
    if kind == 'ipv6':
        return _ipv6_ok(expect, lines)
    if kind == 'ipv6_prefix':
        for line in _interface_lines(check, lines):
            match = re.fullmatch(r'ipv6 address ([a-f\d:]+)[/ ](\d+)', line)
            if match:
                try:
                    addr = IPv6Interface(f'{match[1]}/{match[2]}')
                except ValueError:
                    return False
                if addr == IPv6Interface(expect):
                    return True
        return False
    if kind == 'removed':
        return _removed(check, out)
    if kind in ('telnet', 'telnet_off'):
        states = [m[1] for line in lines if (m := re.fullmatch(r'telnet (?:ipv4 )?server *: *(.*)', line))]
        if kind == 'telnet_off':
            v6 = [m[1] for line in lines if (m := re.fullmatch(r'telnet ipv6 server *: *(.*)', line))]
            disabled = (['disable'], ['disabled'])
            return states in disabled and (v6 in disabled or (not v6 and expect != 'IPv4+IPv6 Disable'))
        ports = [m[1] for line in lines if (m := re.fullmatch(r'telnet (?:ipv4 )?server port *: *(.*)', line))]
        return len(states) == 1 and states[0] in ('enable', 'enabled') and ports in ([], ['23'])
    if kind == "ospf":
        return _ospf_ok(expect, lines)
    if kind == "nat":
        interface, acl, mode = expect.lower().rsplit(maxsplit=2)
        interface = interface.replace(" ", "")
        for line in lines:
            row = line.split()
            if row[:2] == [interface, acl] and len(row) >= 3 and row[-1].replace("-", "") == mode:
                return True
        return False
    if kind == 'ipv6_acl_rule':
        from ..compiler.ipv6_acl import ipv6_acl_rule_ok
        return ipv6_acl_rule_ok(check.command, expect, lines, check.required)
    if kind == "acl_apply":
        return expect.lower() in _interface_lines(check, lines)
    if kind == "acl_rule":
        if check.required:
            return not _acl_conflict(check, out)
        number = check.command.split()[-1]
        rule = " ".join(expect.lower().split())
        headers = [m[1] for line in lines if (m := re.match(r"(?:basic|advanced) acl (\d+)\b", line))]
        if headers != [number]:
            return False
        active = False
        for line in lines:
            header = re.match(r"(?:basic|advanced) acl (\d+)\b", line)
            if header:
                active = header[1] == number
            elif active:
                # VRP 分页回退光标留下 ESC[nD 与填充空格，控制序列不是规则内容。
                plain = " ".join(re.sub(r"\x1b\[\d*[dD]", " ", line).split())
                if re.sub(r" \(\d+ match(?:es)?\)$", "", plain) == rule:
                    return True
    return False


def _eval(check: Check, out: str) -> tuple[bool, str]:
    if check.kind == 'removed':
        out = _removal_evidence(out)
    ok = _matches(check, out)
    if not ok and check.kind == 'ipv4':
        port, ip = check.expect.split()
        out += f'\n{check.device} {port} 期望 {ip}，实测 {ipv4_values(out, port) or "未采集"}'
    if not ok and check.kind == 'acl_rule' and check.required:
        out += '\n' + _acl_conflict(check, out)
    if check.kind == 'vap' and (unknown := set(check.ap_names) - {name for name, _ in check.radios}):
        out += '\n尚未确认这些 AP 的射频清单，需现场核对 ' + ', '.join(sorted(unknown))
    return ok, out


def deny_result(reply, control):
    if _ping_ok(reply) or re.search(r'(?im)^\s*reply from\b', reply):
        return False, False, '预期阻断，实际收到应答'
    if (re.findall(r'(?im)^\s*(\d+) packet\(s\) transmitted\s*$', reply) == ['5']
            and re.findall(r'(?im)^\s*(\d+) packet\(s\) received\s*$', reply) == ['0']
            and re.findall(r'(?im)^\s*([\d.]+)% packet loss\s*$', reply) in (['100.00'], ['100'], ['100.0'])
            and not any(marker in reply for marker in ERROR_MARKERS)):
        if control:
            return True, False, ''
        return False, True, '缺少同轮对照可达证据，阻断待验'
    if re.search(r'(?i)timeout|timed out|超时|100(?:\.0+)?% packet loss', reply):
        return False, True, '缺少完整收发统计，阻断待验'
    return False, False, '未获得有效的阻断测试结果'


def run_checks(
    topo_path: str,
    checks: list[Check],
    *,
    host: str = "127.0.0.1",
    timeout: float = 25.0,
    jobs: int = 4,
    saved_project: str | None = None,
) -> AcceptanceReport:
    entries = reachable_devices(topo_path)
    by_name = {e.name: e for e in entries}
    names = Counter(e.name for e in entries)
    ports = Counter(e.com_port for e in entries)
    report = AcceptanceReport()

    # 同一台设备的用例必须在同一个 telnet 会话里顺序跑：eNSP 的 console
    # 对同一设备的多条连接是广播模式，并发连接会互相读到对方命令的回显
    # （ping 的统计尾巴被下一条 display 当成自己的输出）
    grouped: dict[str, list[Check]] = {}
    for c in checks:
        if c.manual:
            report.results.append(CheckResult(c, False, "手工待验"))
        elif c.device not in by_name:
            report.results.append(CheckResult(c, False, "拓扑缺少设备或无可用控制台端口"))
        elif names[c.device] != 1 or ports[by_name[c.device].com_port] != 1:
            report.results.append(CheckResult(c, False, "拓扑设备名或控制台端口重复"))
        else:
            grouped.setdefault(c.device, []).append(c)

    def run_group(device: str, items: list[Check]) -> list[CheckResult]:
        e: TopoEntry = by_name[device]
        results: list[CheckResult] = []
        display_cache: dict[str, str] = {}
        lost = 0
        started = perf_counter()
        try:
            with ConsoleSession(ConsoleConfig(host=host, port=e.com_port,
                                              timeout=timeout)) as s:
                def query(cmd):
                    begin = perf_counter()
                    try:
                        s.ensure_user_view()
                        s.send_line(cmd)
                        return s.read_until(PROMPT_ANY, timeout=timeout + 30)
                    finally:
                        report.timings.append(dict(device=device, command=cmd, seconds=perf_counter()-begin))

                for c in items:
                    if lost >= 2:
                        results.append(CheckResult(c, False, '连续两次控制台通信失败，未执行后续检查'))
                        continue
                    try:
                        out = display_cache.get(c.command)
                        if out is None:
                            out = query(c.command)
                            lost = 0
                            # 同一张表可对应多条断言，只复用原始回显。
                            if (re.match(r'\s*display\s+', c.command, re.I) and out.strip()
                                    and not any(marker in out for marker in ERROR_MARKERS)):
                                display_cache[c.command] = out
                        if c.kind == 'station':
                            from .wireless import station_ip
                            ip = station_ip(c, out)
                            reply = query(f'ping -c 5 {ip}')
                            ok, _ = _eval(Check(c.name, device, 'ping'), reply)
                            detail = out + '\n' + reply
                        elif c.kind == 'sysname' and e.model == 'AC6005' and saved_project:
                            from .wireless import verify_archive
                            detail = verify_archive(saved_project, e, c, query('display startup'),
                                                    query('display current-configuration | include sysname'),
                                                    query('display current-configuration | include description'))
                            ok = True
                        else:
                            ok, detail = _eval(c, out)
                        results.append(CheckResult(c, ok, detail))
                    except Exception as exc:
                        if isinstance(exc, (ConsoleError, OSError)):
                            lost += 1
                        reason = '未获得完整运行配置' if c.kind == 'removed' else str(exc)
                        results.append(CheckResult(c, False, f"{type(exc).__name__}: {reason}"))
        except Exception as exc:
            return [CheckResult(c, False, f"{type(exc).__name__}: {exc}") for c in items]
        finally:
            report.timings.append(dict(device=device, seconds=perf_counter()-started))
        return results

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = [pool.submit(run_group, dev, items) for dev, items in grouped.items()]
        for fut in as_completed(futures):
            report.results.extend(fut.result())

    controls = {r.check.name for r in report.results if r.check.kind == 'control' and r.ok}
    for r in report.results:
        if r.check.kind != 'flow' or r.check.manual or r.check.expect != 'deny':
            continue
        r.ok, r.pending, note = deny_result(r.detail, r.check.name + ' 对照可达' in controls)
        if note:
            r.detail += '\n' + note
    report.results.sort(key=lambda r: (r.check.manual, r.check.device, r.check.name))
    return report
