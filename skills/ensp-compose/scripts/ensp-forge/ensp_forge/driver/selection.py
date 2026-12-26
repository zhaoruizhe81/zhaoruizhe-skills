"""规划影响范围与同工程的验收续跑。"""

from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json

from ..compiler.topo import device_dir
from ..compiler.config import NAT_ACL_BASE, needs_nat_acl
from .acceptance import (Check, CheckResult, _eval, deny_result, derive_checks, display_snapshot,
                         prompt_matches, route_key, station_tables)
from .topology import read_topo


def identity(plan, topo, host=None, saved=None, *, endpoints=False):
    """Without a host, bind the report only to portable plan and project contents."""
    path = Path(topo)
    digest = sha256(json.dumps([2, host, asdict(plan), bool(saved)], sort_keys=True).encode())
    if endpoints:
        digest.update(b'accept --endpoints\0')
    digest.update(path.read_bytes())
    for root in [path.parent] + ([Path(saved)] if saved else []):
        for entry in read_topo(path):
            if not entry.dev_id:
                continue
            folder = device_dir(root, entry.dev_id)
            for name in ('vrpcfg.zip', 'flash.efz', 'PC.xml'):
                file = folder / name
                if file.is_symlink():
                    raise ValueError('启动文件不能是符号链接')
                if file.is_file():
                    digest.update(f'{entry.dev_id}/{name}'.encode())
                    digest.update(sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def _bindings(d):
    """只提取可从运行配置独立验证的开关、进程、表和接口绑定。"""
    if d.dhcp_enable:
        yield '', 'dhcp enable'
    for svi in d.svis:
        if svi.dhcp:
            yield f'Vlanif{svi.vlan}', 'dhcp select interface'
    for sub in d.subinterfaces:
        if sub.dhcp:
            yield f'{sub.port}.{sub.vlan}', 'dhcp select interface'
    if d.ospf:
        yield '', f'ospf {d.ospf.process}'
    for route in d.routes:
        yield '', route_key(route)
    for acl in d.acls:
        yield '', f'acl number {acl.number}'
    if needs_nat_acl(d):
        yield '', f'acl number {NAT_ACL_BASE}'
    for acl in d.ipv6_acls:
        yield '', f'acl ipv6 number {acl.number}'
    for binding in d.acl_applies:
        yield binding.interface, f'traffic-filter {binding.direction} acl {binding.acl}'
    for binding in d.ipv6_acl_applies:
        yield binding.interface, f'traffic-filter {binding.direction} ipv6 acl {binding.acl}'
    for nat in d.nat:
        yield nat.interface, f'nat outbound {nat.acl or NAT_ACL_BASE}'


def _removals(before, after):
    for name in sorted(before.keys() & after.keys()):
        old, new = before[name], after[name]
        if not new.spec.console or new.spec.category == 'ap':
            continue
        if old.telnet and not new.telnet and not new.disable_switch_telnet:
            yield Check(f'{name} Telnet 服务已关闭', name, 'display telnet server status',
                        'telnet_off', 'TELNET IPV4 server :Disable')
        for port, command in sorted(set(_bindings(old)) - set(_bindings(new))):
            target = f'{port or "全局"} {command}'
            yield Check(f'{name} 已撤销 {target}', name, 'display current-configuration',
                        'removed', target)


def changed(old, plan, checks, *, endpoints=None):
    """配置检查限本机，协议状态和端到端探测扩散至新旧连通分量。"""
    before = {d.name: d for d in old.devices}
    after = {d.name: d for d in plan.devices}
    removed = list(_removals(before, after))
    added = []
    for name, device in after.items():
        previous_routes = {route_key(r) for r in before[name].routes} if name in before else set()
        for cmd in sorted({route_key(r) for r in device.routes} - previous_routes):
            added.append(Check(f'{name} 已配置 {cmd}', name, 'display current-configuration',
                               'route_added', f'全局 {cmd}'))
    scope = set()
    direct = set()
    topology = set()
    routing = set()
    dynamic = {'ping', 'flow', 'control', 'station', 'ospf', 'dhcp', 'dhcp_interface', 'ap', 'vap', 'ipv4', 'ipv6', 'pc_ip'}
    if (plan.name, plan.sites, plan.vlans) != (old.name, old.sites, old.vlans):
        return checks + removed + added
    for name in before.keys() | after.keys():
        if name not in before or name not in after:
            topology.add(name)
            continue
        a, b = asdict(before[name]), asdict(after[name])
        fields = {k for k in a if a[k] != b[k]} - {'pos'}
        if not fields:
            continue
        if fields == {'telnet'}:
            direct.update((name, k) for k in ('telnet', 'telnet_off', 'sysname'))
            continue
        if fields <= {'routes', 'ospf'}:
            routing.add(name)
            direct.update((name, k) for k in ('ospf', 'sysname'))
        else:
            topology.add(name)
            scope.add(name)
    def edges(p):
        return {(l.a, l.a_port, l.b, l.b_port, l.media) for l in p.links}
    links = edges(old) | edges(plan)
    for a, _, b, _, _ in edges(old) ^ edges(plan):
        topology.update((a, b))
        scope.update((a, b))
    for affected in (routing, topology):
        while True:
            size = len(affected)
            for a, _, b, _, _ in links:
                if a in affected or b in affected:
                    affected.update((a, b))
            if len(affected) == size:
                break
    remote = topology | routing
    # Deleted PCs have no MAC in the new topology. Recheck endpoint flows in that case.
    old_pcs = {d.name for d in old.devices if d.model == 'PC'}
    comparable = old_pcs and old_pcs == {d.name for d in plan.devices if d.model == 'PC'}
    previous = derive_checks(old, endpoints=endpoints if comparable else None)
    selected = [c for c in checks if c not in previous or c.device in scope or
                 (c.device, c.kind) in direct or (c.device in topology and c.kind in dynamic) or
                 (c.device in routing and c.kind in ('ping','flow','control','ospf')) or
                (remote and c.kind in ('station', 'ap', 'vap'))]
    paired = {c.name.removesuffix(' 对照可达') for c in selected if c.kind in ('flow', 'control')}
    selected = [c for c in checks if c in selected or c.name.removesuffix(' 对照可达') in paired]
    check_addresses = any(c.pc for c in selected)
    return [c for c in checks if c in selected or (c.kind == 'pc_ip' and check_addresses)] + removed + added


def resume(checks, previous, fingerprint):
    # Older reports used project_id for the host-bound fingerprint.
    if not isinstance(previous, dict) or previous.get('resume_id', previous.get('project_id')) != fingerprint:
        raise ValueError('续验的规划、工程文件、主机或报告版本不一致，请重新验收')
    records = previous.get('cases')
    if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
        raise ValueError('续验报告缺少 cases')
    # 新规划本身无法推导已删除的命令，不能把这些失败项当作无需重试。
    explicit_off = {c.device for c in checks if c.kind == 'telnet_off'}
    if previous.get('removal_total') or previous.get('route_added_total') or any(r.get('kind') in ('removed', 'route_added') or
            (r.get('kind') == 'telnet_off' and r.get('device') not in explicit_off) for r in records):
        raise ValueError('报告含配置撤销检查或新增路由，请用 --changed 指定原对照规划重新验收')
    kept = {}
    tables = defaultdict(list)
    for i, c in enumerate(checks):
        if not c.manual and c.command.startswith('display '):
            tables[c.device, c.command].append(i)
        rows = [r for r in records if (r.get('device'), r.get('title'), r.get('command'),
                r.get('kind'), r.get('expect')) == (c.device, c.name, c.command, c.kind, c.expect)]
        if c.pc or c.manual or len(rows) != 1 or rows[0].get('status') != 'PASS' or rows[0].get('manual'):
            continue
        out = rows[0].get('output')
        if not isinstance(out, str) or not prompt_matches(c.device, out):
            continue
        ok = _eval(c, out)[0]
        if c.kind == 'flow' and c.expect == 'deny':
            ok = deny_result(c, out, True)[0]
        if c.kind == 'sysname' and 'vrpcfg.cfg SHA256=' in out:
            ok = False  # 还需要在线确认启动路径和运行配置
        if ok:
            kept[i] = CheckResult(c, True, out, reused=True)
    # 同一张表只能取自一个快照，尤其是首条断言还负责核对整张 ACL 的顺序。
    for (device, command), group in tables.items():
        outputs = {display_snapshot(command, row['output']) for row in records
                   if row.get('device') == device and row.get('command') == command
                   and isinstance(row.get('output'), str)}
        if len(outputs) != 1 or any(i not in kept for i in group):
            for i in group:
                kept.pop(i, None)
    # AP identity, active radios and association must describe the same observation.
    wireless = defaultdict(list)
    for i, c in enumerate(checks):
        if c.kind in ('ap', 'vap', 'station'):
            wireless[c.device].append(i)
    for group in wireless.values():
        try:
            station_tables({checks[i].command: kept[i].detail for i in group})
        except (KeyError, ValueError):
            for i in group:
                kept.pop(i, None)
    for i, c in enumerate(checks):
        if c.kind != 'flow' or c.expect != 'deny':
            continue
        group = [j for j, other in enumerate(checks) if other.kind == 'control' and
                 other.name == c.name + ' 对照可达' and other.device == c.control]
        if len(group) != 1 or i not in kept or group[0] not in kept:
            for j in [i, *group]:
                kept.pop(j, None)
    return [c for i, c in enumerate(checks) if i not in kept], list(kept.values())
