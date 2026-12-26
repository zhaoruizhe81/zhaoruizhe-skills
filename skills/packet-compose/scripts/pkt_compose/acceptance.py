"""从展开规划生成验收用例，复判同一轮 PT 终端回显。这里不读文件或信任采集端的判定。"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress as ip
import re

from .plan import address_rows
from .sim_fabric import Fabric
from .sim_ios import key
from .sim_policy import Packet, _matches
from .simulation import simulate


class _Pending(Exception):
    status = 'UNKNOWN'


class _Conflict(Exception):
    status = 'FAIL'


def _family(flow):
    return flow.get('family', 6 if flow['protocol'] == 'icmp6' else 4)


def cases(plan: dict) -> list[dict]:
    """一条需求对应一条用例。目标不唯一或未支持的命令留空。"""
    if not plan.get('flows'):
        raise ValueError('验收需要非空 flows')
    devices = {d['id']: d for d in plan['devices']}
    addresses = {}
    for row in address_rows(plan):
        for field in ('ip', 'ipv6'):
            value = row.get(field)
            if value and value != 'dhcp':
                addr = ip.ip_interface(value).ip
                addresses.setdefault((row['device'], addr.version), set()).add(str(addr))

    result = []
    for flow in plan['flows']:
        src, dst = devices[flow['src']], flow['dst']
        if dst in devices:
            options = addresses.get((dst, _family(flow)), set())
            target = next(iter(options)) if len(options) == 1 else ''
        else:
            target = str(ip.ip_address(dst)) if '%' not in dst else ''
        ping = flow['protocol'] in ('icmp', 'icmp6') and src['kind'].lower() in ('pc', 'laptop', 'server', 'router')
        result.append({**flow, 'source_name': src['name'], 'source_kind': src['kind'],
                       'dhcp': src.get('ip') == 'dhcp', 'target': target,
                       'command': f'ping {target}' if target and ping else ''})
    return result


def _hostname(device):
    names = [s.split()[1] for s in device.get('ios', []) if re.fullmatch(r'(?i)\s*hostname\s+\S+\s*', s)]
    return names[-1] if names else device['name']


def _last_command(raw, command, hostname=None):
    """只截取末尾两个提示符之间的内容，绝不回退到历史里的成功记录。"""
    if not isinstance(raw, str) or not raw.strip():
        raise _Pending('缺少原始命令回显')
    lines = [s.strip() for s in raw.splitlines() if s.strip()]
    prompt = re.compile(r'(C:\\>|[A-Za-z0-9_.-]+[>#])(.*)', re.I)
    end = prompt.fullmatch(lines[-1])
    if not end or end[2]:
        raise _Pending('缺少本次命令的结束提示符')
    for index in range(len(lines) - 2, -1, -1):
        start = prompt.fullmatch(lines[index])
        if start:
            break
    else:
        raise _Pending('缺少本次命令的起始提示符')
    expected = (hostname + '#', hostname + '>') if hostname else ('C:\\>',)
    if start[1] != end[1] or start[1] not in expected:
        raise _Conflict('设备提示符与规划或结束提示符不符')
    body = [' '.join(s.lower().split()) for s in lines[index + 1:-1]]
    # PT 有时将输入单独绘在空提示符的下一行。
    entered = start[2].strip() or (body.pop(0) if body else '')
    if not entered or not body or any(re.search(r'--\s*more\s*--', s) for s in body):
        raise _Pending('命令回显为空或分页未结束')
    if ' '.join(entered.lower().split()) != command.lower():
        raise _Conflict('最后执行的命令与用例不符')
    return body


def _target(value, target):
    try:
        if str(ip.ip_address(value)) == target:
            return
    except ValueError:
        pass
    raise _Conflict('回显中的目的地址或回复来源不符')


def _pc_ping(lines, target):
    header = re.fullmatch(r'pinging (\S+) with 32 bytes of data:', lines[0])
    if not header:
        raise _Pending('缺少 PC ping 目标行')
    _target(header[1], target)
    replies = 0
    for index, line in enumerate(lines[1:], 1):
        stats = re.fullmatch(r'ping statistics for (\S+):', line)
        if stats:
            _target(stats[1], target)
            break
        if re.fullmatch(r'request timed out\.|(?:reply from \S+: )?destination (?:host|net|network) unreachable\.', line):
            continue
        reply = re.fullmatch(r'reply from (\S+): bytes=32 time[=<]\d+ms ttl=(\d{1,3})', line)
        if not reply or not 1 <= int(reply[2]) <= 255:
            raise _Pending('PC 回复格式未识别')
        _target(reply[1], target)
        replies += 1
    else:
        raise _Pending('缺少 PC ping 统计')
    tail = lines[index + 1:]
    counts = tail and re.fullmatch(r'packets: sent = (\d+), received = (\d+), lost = (\d+) \((\d+)% loss\),?', tail[0])
    if not counts:
        raise _Pending('PC 收发统计不完整')
    if len(tail) > 1 and (len(tail) != 3 or tail[1] != 'approximate round trip times in milli-seconds:' or
                         not re.fullmatch(r'minimum = \d+ms, maximum = \d+ms, average = \d+ms', tail[2])):
        raise _Conflict('PC 统计后有重复或异常内容')
    if index != 5 or counts.groups() != ('4', str(replies), str(4 - replies), str(25 * (4 - replies))):
        raise _Conflict('PC 逐包回复与发送、接收或丢失统计矛盾')
    return 4, replies


def _ios_ping(lines, target):
    if lines[0] == 'type escape sequence to abort.':
        lines = lines[1:]
    if len(lines) != 3:
        raise _Pending('IOS ping 回显不完整或含多组结果')
    header = re.fullmatch(r'sending (\d+), \d+-byte icmp(?:v6)? echos to (\S+), timeout is \d+ seconds?:', lines[0])
    rate = re.fullmatch(r'success rate is (\d+) percent \((\d+)/(\d+)\)'
                        r'(?:, round-trip min/avg/max = \d+/\d+/\d+ ms)?', lines[2])
    if not header or not rate or not re.fullmatch(r'[!.uqm?&a]+', lines[1]):
        raise _Pending('IOS 目标、逐包结果或成功率缺失')
    _target(header[2], target)
    replies = lines[1].count('!')
    if header[1] != '5' or len(lines[1]) != 5 or rate.groups() != (str(20 * replies), str(replies), '5'):
        raise _Conflict('IOS 逐包结果与发送、接收或成功率矛盾')
    return 5, replies


def _ipconfig(raw, port):
    lines = _last_command(raw, 'ipconfig')
    headers = [(i, m[1]) for i, s in enumerate(lines)
               if (m := re.fullmatch(r'(.+?) connection:\s*(?:\(default port\))?', s))]
    if headers:
        sections = [lines[i + 1:j] for (i, name), (j, _) in zip(headers, headers[1:] + [(len(lines), '')])
                    if name == port.lower()]
        if len(sections) != 1:
            raise _Pending('ipconfig 未唯一标明规划网卡')
        lines = sections[0]
    fields = {}
    for i, line in enumerate(lines):
        if line.startswith('autoconfiguration ipv4 address'):
            raise _Conflict('规划网卡使用 APIPA，未取得 DHCP 租约')
        item = re.fullmatch(r'(ipv4 address|subnet mask|default gateway)[. ]*:\s*(.*)', line)
        if not item:
            continue
        field, value = item.groups()
        if field in fields:
            raise _Conflict('ipconfig 网卡字段重复')
        if field == 'default gateway' and (not value or ':' in value):
            value = lines[i + 1] if i + 1 < len(lines) else ''
        try:
            fields[field] = ip.IPv4Address(value)
        except ValueError:
            raise _Pending('ipconfig 缺少有效 IPv4 字段') from None
    if len(fields) != 3:
        raise _Pending('ipconfig 需要同一网卡的 IPv4、掩码和网关')
    return fields['ipv4 address'], fields['subnet mask'], fields['default gateway']


@dataclass(frozen=True)
class _Pool:
    network: ip.IPv4Network
    gateway: ip.IPv4Address
    excluded: tuple = ()
    bounds: tuple = ()


def _pools(devices):
    for d in devices:
        excluded, pools, pool = [], [], None
        for raw in d.get('ios', []):
            line = ' '.join(raw.lower().split())
            if line.startswith('ip dhcp excluded-address '):
                pair = line.split()[3:]
                if len(pair) not in (1, 2):
                    raise ValueError
                lo, hi = ip.IPv4Address(pair[0]), ip.IPv4Address(pair[-1])
                if lo > hi:
                    raise ValueError
                excluded.append((lo, hi))
            elif line.startswith('ip dhcp pool '):
                pool = {}
                pools.append(pool)
            elif line.startswith(('!', 'exit', 'end', 'interface ', 'router ')):
                pool = None
            elif pool is not None and line.startswith(('network ', 'default-router ')):
                field, value = line.split(' ', 1)
                if field in pool:
                    raise ValueError
                pool[field] = value
        for pool in pools:
            yield _Pool(ip.IPv4Network(pool['network'].replace(' ', '/')),
                        ip.IPv4Address(pool['default-router']), tuple(excluded))

        server = d.get('services', {}).get('dhcp', {})
        if server.get('enabled'):
            for pool in server['pools']:
                yield _Pool(ip.IPv4Network(pool['network']), ip.IPv4Address(pool['gateway']),
                            bounds=(ip.IPv4Address(pool['start']), ip.IPv4Address(pool['end'])))
        wireless = d.get('wireless', {})
        pool = wireless.get('dhcp', {})
        if pool.get('enabled'):
            lan = ip.IPv4Interface(wireless['lan'])
            yield _Pool(lan.network, lan.ip, bounds=(ip.IPv4Address(pool['start']), ip.IPv4Address(pool['end'])))


def _lease(fabric, src, raw):
    nic = fabric.nodes[src].nic
    addr, mask, gw = _ipconfig(raw, nic.name)
    if addr.is_unspecified or addr.is_link_local or addr.is_loopback or addr.is_multicast or addr in fabric.owners:
        raise _Conflict('DHCP 地址未分配、为 APIPA 或与规划地址冲突')
    try:
        pools = list(_pools(n.data for n in fabric.nodes.values()))
    except (KeyError, ValueError):
        raise _Pending('规划的 DHCP 地址池定义不完整或未支持') from None
    if not pools:
        raise _Pending('规划缺少可核对的 DHCP 地址池')
    matches = [p for p in pools if addr in p.network and gw == p.gateway and mask == p.network.netmask]
    if not matches:
        raise _Conflict('DHCP 地址、掩码或网关与规划地址池不符')
    if len(matches) != 1:
        raise _Pending('匹配多个 DHCP 地址池')
    pool = matches[0]
    if (addr in (pool.network.network_address, pool.network.broadcast_address, gw) or
            any(a <= addr <= b for a, b in pool.excluded) or
            pool.bounds and not pool.bounds[0] <= addr <= pool.bounds[1]):
        raise _Conflict('DHCP 地址为保留地址或超出可分配范围')
    if len(pools) > 1:
        # 防止拿另一个部门的完整合法租约冒充本 VLAN 的租约。
        owners = fabric.owners.get(gw, [])
        if len(owners) != 1:
            raise _Pending('多地址池环境中网关归属不明')
        path = fabric.path(nic, owners[0], 4)[-1]
        if path.status == 'UNKNOWN':
            raise _Pending('待确认源终端与地址池网关的二层路径')
        if path.status:
            raise _Conflict('源终端与地址池网关不在同一二层网络')
    return f'{addr}/{pool.network.prefixlen}', str(gw)


def _counter(raw, device, name, rules, sequence):
    lines = _last_command(raw, 'show access-lists', _hostname(device))
    found, selected, entries = False, False, {}
    for line in lines:
        heading = re.fullmatch(r'(standard|extended) ip access list (\S+)', line)
        if heading:
            selected = heading[2] == name
            if selected:
                if found:
                    raise _Conflict('同一 ACL 在回显中重复')
                found = True
                standard = heading[1] == 'standard'
            continue
        if not selected:
            continue
        entry = re.fullmatch(r'(\d{1,10}) ((?:permit|deny) [^(]+?)(?: \((\d{1,20}) match(?:\(es\)|es)?\))?', line)
        if not entry:
            raise _Pending('ACL 条目或命中计数格式未识别')
        number = int(entry[1])
        if number in entries or rules.get(number) != (standard, entry[2]):
            raise _Conflict('实测 ACL 规则与规划不符或序号重复')
        entries[number] = entry[3]
    if list(entries) != sorted(rules) or entries.get(sequence) is None:
        raise _Pending('缺少完整的指定 ACL 或显式命中计数')
    return int(entries[sequence])


def _external(row, fabric):
    """自 ping 不证明链路或目标对其他源可用。"""
    addr = ip.ip_address(row['target'])
    return (not (addr.is_loopback or addr.is_multicast or addr.is_unspecified) and
            row.get('lease', '').partition('/')[0] != row['target'] and
            all(p.device != row['src'] for p in fabric.owners.get(addr, [])))


def _isolation(plan, fabric, row, acl, controls):
    peers = [r for r in controls if r['protocol'] == row['protocol'] and _family(r) == _family(row)]
    source = next((r for r in peers if r['src'] == row['src'] and r['target'] != row['target']), None)
    target = next((r for r in peers if r['src'] != row['src'] and r['target'] == row['target']), None)
    if not source or not target:
        raise _Pending('仅零回复不足以证明隔离，需同源和同目标的同协议成功对照')
    if row.get('expect_code', 'acl') != 'acl' or _family(row) != 4 or not isinstance(acl, dict):
        raise _Pending('缺少可复核的 IPv4 ACL 拒绝依据')
    device, name = acl.get('device'), acl.get('name')
    if not isinstance(device, str) or device not in fabric.nodes or not isinstance(name, str):
        raise _Pending('缺少规划设备 ID 或 ACL 名称')
    node, name = fabric.nodes[device], name.lower()
    origin = fabric.nodes[row['src']]
    if not origin.host:
        raise _Pending('尚未确认 IOS 发起的流量源地址')
    # 推演仅定位规划中的绑定接口和首条规则。两次真实计数与两项对照缺一不可。
    if row['dhcp']:
        src = dict(origin.data, lease=row['lease'], gateway=row['gateway'])
        plan = dict(plan, devices=[src if d['id'] == row['src'] else d for d in plan['devices']])
    source_ip = row.get('lease') or origin.data.get('ip')
    if not source_ip:
        raise _Pending('未确认 ACL 源地址')
    step = simulate(plan, {k: row[k] for k in ('src', 'dst', 'protocol')})
    if ((step['code'], step['direction'], step['device']) != ('acl', 'forward', device) or
            any(s['stage'] == 'nat' for s in step['trace'])):
        raise _Pending('规划未将该流量定位到指定设备的去程 ACL')
    side = 'in' if step['trace'][-2]['stage'] == 'receive' else 'out'
    port = node.ports[key(step['port'])]
    if port.acl.get((4, side)) != name:
        raise _Conflict('ACL 与规划绑定的接口或方向不符')
    rules = node.lists.get((4, name), {})
    packet = Packet(ip.ip_interface(source_ip).ip, ip.ip_address(row['target']), 'icmp', None, None)
    for seq, (standard, text) in sorted(rules.items()):
        try:
            matched = _matches(standard, text, packet)
        except (ValueError, IndexError):
            matched = None
        if matched is False:
            continue
        if not matched or not text.startswith('deny '):
            raise _Pending('首条匹配规则未确认为显式拒绝')
        before, after = (_counter(acl.get(k), node.data, name, rules, seq) for k in ('before', 'after'))
        if after <= before:
            raise _Pending('指定拒绝规则的计数没有增加')
        row.update(controls=[source['id'], target['id']], acl={'device': device, 'name': name,
                   'sequence': seq, 'before': before, 'after': after})
        return
    raise _Pending('缺少明确匹配的 ACL 拒绝规则')


def _observe(row, observation, fabric):
    if not row['command']:
        raise _Pending('目标地址缺失或不唯一' if not row['target'] else '该源设备或协议待人工验收')
    if not observation:
        raise _Pending('缺少本轮观测')
    for field, expected in (('source', row['source_name']), ('target', row['target']), ('command', row['command'])):
        if not observation.get(field):
            raise _Pending('观测缺少源、目标或命令')
        if observation[field] != expected:
            raise _Conflict('观测源、目标或命令与用例不符')
    router = row['source_kind'].lower() == 'router'
    host = _hostname(fabric.nodes[row['src']].data) if router else None
    lines = _last_command(observation.get('output'), row['command'], host)
    sent, received = (_ios_ping if router else _pc_ping)(lines, row['target'])
    row.update(sent=sent, received=received)
    if row['expect'] == 'allow' and received != sent:
        raise _Conflict('连通测试存在丢包')
    if row['expect'] == 'deny' and received:
        raise _Conflict('预期隔离但收到了目标回复')
    if row['dhcp']:
        row['lease'], row['gateway'] = _lease(fabric, row['src'], observation.get('ipconfig'))


def evaluate(plan: dict, observations: list[dict]) -> dict:
    """每次调用只处理一轮。按规划顺序返回，失败优先于待验。"""
    if not plan.get('flows'):
        return dict(ok=False, status='FAIL', rows=[], reason='验收需要非空 flows')
    rows = [dict(c, status='UNKNOWN', reason='', sent=None, received=None) for c in cases(plan)]
    fabric = Fabric(plan)
    wanted = {r['id'] for r in rows}
    seen, duplicates = {}, set()
    invalid = not isinstance(observations, list)
    for obs in observations if not invalid else []:
        if not isinstance(obs, dict) or not isinstance(obs.get('id'), str) or obs['id'] not in wanted:
            invalid = True
        elif obs['id'] in seen:
            duplicates.add(obs['id'])
        else:
            seen[obs['id']] = obs
    leases, clients = {}, {}
    for row in rows:
        try:
            if row['id'] in duplicates:
                raise _Conflict('同一用例出现多条观测')
            _observe(row, seen.get(row['id']), fabric)
            if row['dhcp']:
                leases.setdefault(row['src'], set()).add((row['lease'], row['gateway']))
                clients.setdefault(row['lease'].partition('/')[0], set()).add(row['src'])
            if row['expect'] == 'allow':
                row.update(status='PASS', reason='逐包回复与收发统计一致，全数到达')
        except (_Pending, _Conflict) as exc:
            row.update(status=exc.status, reason=str(exc))
    for row in rows:
        if 'lease' in row and (len(leases[row['src']]) != 1 or len(clients[row['lease'].partition('/')[0]]) != 1):
            row.update(status='FAIL', reason='本轮 DHCP 租约冲突')
    controls = [r for r in rows if r['status'] == 'PASS' and _external(r, fabric)]
    for row in rows:
        if row['expect'] == 'deny' and not row['reason']:
            try:
                _isolation(plan, fabric, row, seen[row['id']].get('acl'), controls)
                row.update(status='PASS', reason='零回复，两项对照通过，匹配的 ACL 拒绝计数增加')
            except (_Pending, _Conflict) as exc:
                row.update(status=exc.status, reason=str(exc))
    failed = invalid or any(r['status'] == 'FAIL' for r in rows)
    unknown = sum(r['status'] == 'UNKNOWN' for r in rows)
    report = dict(ok=not (failed or unknown), status='FAIL' if failed else 'UNKNOWN' if unknown else 'PASS',
                  rows=rows, unknown=unknown)
    if invalid:
        report['reason'] = '存在未声明用例或无效观测格式'
    return report
