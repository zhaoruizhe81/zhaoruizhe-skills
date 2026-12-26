"""Tie PC control identity, live ipconfig and ICMP evidence to one plan."""
from ipaddress import ip_address, IPv4Interface, IPv6Interface
import json
from time import perf_counter

from . import terminal
from ..lib.settings import mac_issues
from ..simulation.fabric import Fabric


def profiles(plan, devices):
    for name, key, issue in mac_issues(devices):
        raise ValueError(f'{name} {key} {issue}')
    fabric = Fabric(plan)
    result = {}
    for d in plan.devices:
        if d.model != 'PC':
            continue
        dev = devices.get(d.name, {})
        mac = dev.get('settings', {}).get('simpc_mac', '').upper().replace(':', '-')
        if dev.get('model') != 'PC':
            raise ValueError(f'{d.name} 拓扑缺少 PC 或有效的 simpc_mac')
        t = d.terminal
        dhcp = t is None or t.dhcp
        spec = dict(mac=mac, mode='dhcp' if dhcp else 'static')
        if dhcp:
            lease = fabric.leases.get(d.name, {})
            if lease.get('status') == 'allocated':
                key = lease['server'], lease['interface']
                spec.update(network=str(IPv4Interface(lease['address']).network), gateway=lease['gateway'],
                            excluded=[*fabric.pools[key], *lease['conflicts']])
        else:
            spec.update(address=str(IPv4Interface(t.ip)), gateway=str(fabric.gateways.get((d.name, 4), '0.0.0.0')))
        if t and t.ipv6 and not t.dhcpv6:
            spec['ipv6'] = str(IPv6Interface(t.ipv6))
            if t.ipv6_gateway:
                spec['ipv6_gateway'] = str(ip_address(t.ipv6_gateway))
        result[d.name] = spec
    if not result:
        raise ValueError('--endpoints 要求规划中至少有一台内置 PC')
    return result


def address_ok(check, raw):
    spec = json.loads(check.expect)
    data = terminal.parse_ipconfig(raw)
    live = IPv4Interface(data['ip'] + '/' + data['mask'])
    if not data['assigned'] or any(data.get(k) != spec[k] for k in ('mac','gateway','ipv6','ipv6_gateway') if k in spec):
        return False
    if spec['mode'] == 'static':
        return str(live) == spec['address']
    # Compare the pool, never the simulated choice of a particular lease.
    if str(live.network) != spec.get('network') or live.ip in (
            live.network.network_address, live.network.broadcast_address, ip_address(spec['gateway'])):
        return False
    for span in spec['excluded']:
        ips = span.split()
        if ip_address(ips[0]) <= live.ip <= ip_address(ips[-1]):
            return False
    return True


def evaluate(check, raw, address=None):
    try:
        if check.kind == 'pc_ip':
            return address_ok(check, raw)
        if not address:
            return False
        terminal.check_remote(check.command.split()[-1], address)
        data = terminal.parse_ping(raw, check.command.split()[-1])
        return data['received'] > 0 and check.expect == 'allow'
    except ValueError:
        return False


def blocked(check, raw, control):
    try:
        data = terminal.parse_ping(raw, check.command.split()[-1])
    except ValueError:
        return False, True, '未取得目标一致的完整 PC 统计，阻断待验'
    if data['received']:
        return False, False, '预期阻断，实际收到应答'
    if not control:
        return False, True, '缺少同轮对照可达证据，阻断待验'
    return True, False, ''


def verified_addresses(samples):
    """Decide ownership only after observing all NICs, including the last one."""
    owners, verified = {}, {}
    for check, raw in samples:
        try:
            data = terminal.parse_ipconfig(raw)
        except ValueError:
            continue
        spec = json.loads(check.expect)
        if data['mac'] != spec['mac']:
            continue
        for addr in (ip_address(data['ip']), IPv6Interface(data.get('ipv6', '::')).ip):
            addr = getattr(addr, 'ipv4_mapped', None) or addr
            if not addr.is_unspecified and not (addr.version == 6 and addr.is_link_local):
                owners.setdefault(addr, set()).add(check.device)
        if address_ok(check, raw):
            verified[check.device] = dict(data, mode=spec['mode'])
    conflicts = {}
    for addr, names in owners.items():
        if len(names) > 1:
            for name in names:
                conflicts[name] = f'地址 {addr} 被 {", ".join(sorted(names))} 同时使用'
                verified.pop(name, None)
    return verified, conflicts


def collect(items, report):
    from .acceptance import CheckResult
    if not items:
        return
    try:
        win = terminal.transport()
    except (ValueError, OSError) as exc:
        report.results.extend(CheckResult(c, False, str(exc)) for c in items)
        return
    # Run serially. All hidden dialogs share the eNSP GUI thread.
    def execute(check, address=None):
        name = check.device
        start = perf_counter()
        try:
            if address:
                terminal.check_remote(check.command.split()[-1], address)
            spec = address or json.loads(check.expect)
            return terminal.execute(win, name, check.command, mac=spec['mac'], mode=spec['mode'])
        except (ValueError, OSError) as exc:
            return str(exc)
        finally:
            report.timings.append(dict(device=name, command=check.command, seconds=perf_counter()-start))

    samples = [(c, execute(c)) for c in items if c.kind == 'pc_ip']
    verified, conflicts = verified_addresses(samples)
    for c, raw in samples:
        report.results.append(CheckResult(c, c.device in verified, raw, note=conflicts.get(c.device, '')))
    for c in items:
        if c.kind == 'pc_ip':
            continue
        address = verified.get(c.device)
        if not address:
            report.results.append(CheckResult(c, False, '源 PC 地址未通过核对，未发送 ping'))
            continue
        raw = execute(c, address)
        report.results.append(CheckResult(c, evaluate(c, raw, address), raw))
