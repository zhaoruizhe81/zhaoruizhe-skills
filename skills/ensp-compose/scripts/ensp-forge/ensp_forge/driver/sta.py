"""Classic eNSP STA association, local transcripts and independent AC evidence."""
from ipaddress import IPv4Interface, ip_address
import math
import os
import re
import sys
import time

from . import terminal
from ..spec.model import valid_psk
from .console import ConsoleConfig, ConsoleSession
from .topology import checked_devices, read_topo
from .wireless import station_row


def _mac(value):
    digits = re.sub('[-:.]', '', value).upper()
    if not re.fullmatch('[0-9A-F]{12}', digits):
        raise ValueError('MAC 地址格式错误')
    return '-'.join(digits[i:i+2] for i in range(0, 12, 2))


def networks(rows):
    result = []
    for ssid, security, state, mac, channel, radio in rows:
        status = state.strip().casefold()
        result.append(dict(ssid=ssid, security=security, state=state, bssid=_mac(mac),
                           channel=channel, radio=radio, connected=status in ('已连接', 'connected')))
    return result


def select(items, ssid, bssid=None):
    mac = _mac(bssid) if bssid else None
    matches = [i for i, r in enumerate(items) if r['ssid'] == ssid and (not mac or r['bssid'] == mac)]
    if len(matches) != 1:
        raise ValueError(f'匹配到 {len(matches)} 个无线网络，请先 scan，再用 --bssid 指定唯一射频')
    return matches[0]


def scan(win, ctl, timeout):
    deadline = time.monotonic() + timeout
    win.refresh(ctl)
    previous = None
    while time.monotonic() < deadline:
        rows = win.rows(ctl)
        if rows and rows == previous:
            return rows
        previous = rows
        time.sleep(.2)
    return []


def connect(win, ctl, args):
    rows = scan(win, ctl, min(args.timeout, 5))
    items = networks(rows)
    index = select(items, args.ssid, args.bssid)
    target = items[index]
    if target['security'].upper() not in ('WPA2', 'WPA2-PSK'):
        raise ValueError('目前仅核实 WPA2-PSK 认证')
    active = [r for r in items if r['connected']]
    if active:
        if active != [target]:
            raise ValueError('STA 已连接其他网络或射频，请先确认并手动断开')
        return dict(ok=True, network=target, already_connected=True)
    if target['state'].strip().casefold() not in ('未连接', 'disconnected', 'not connected'):
        raise ValueError('STA 当前状态不允许发起新连接')
    key = os.environ.get('ENSP_STA_PSK', '')
    if not valid_psk(key):
        raise ValueError('请通过 ENSP_STA_PSK 提供 8–63 位可打印 ASCII 实验口令')
    win.join(ctl, index, rows[index], key)
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        active = [r for r in networks(win.rows(ctl)) if r['connected']]
        if active:
            if len(active) != 1 or any(active[0][k] != target[k] for k in ('ssid','bssid','security')):
                raise ValueError('实际关联网络与选中网络不一致')
            return dict(ok=True, network=active[0], already_connected=False)
        time.sleep(.25)
    raise TimeoutError('未观察到目标无线网络已连接，请核实认证、AP 和地址池')


def _unique(rows, label):
    if len(rows) != 1:
        raise ValueError(f'{label} 匹配到 {len(rows)} 条记录，要求唯一')
    return rows[0]


def match_ac(network, address, stations, vaps, args):
    from .wireless import check_counts
    check_counts(stations, vaps)
    # The STA table names the radio. Join it to the VAP table to check its BSSID.
    digits = _mac(address['mac']).replace('-', '').lower()
    mac = '-'.join(digits[i:i+4] for i in range(0, 12, 4))
    sta = station_row(stations, mac)
    if (not sta[1].isdigit() or sta[10] != args.ssid or sta[8] != str(args.vlan)
            or (args.ap and sta[2] != args.ap) or not re.fullmatch(r'[01]/1', sta[3])):
        raise ValueError('AC 终端表的 SSID、VLAN、AP 或射频不符')
    rows = [r for line in vaps.splitlines() if (r := line.strip().split(None, 8)) and r[0].isdigit()]
    if any(len(r) != 9 or (r[0] == sta[1]) != (r[1] == sta[2]) for r in rows):
        raise ValueError('AC VAP 表不完整或 AP 编号与名称冲突')
    vap = _unique([r for r in rows if r[:2] == sta[1:3] and '/'.join(r[2:4]) == sta[3]], 'AC VAP 表')
    _unique([r for r in rows if _mac(r[4]) == network['bssid']], 'AC BSSID')
    if (vap[5] != 'ON' or vap[8] != args.ssid or
            _mac(vap[4]) != network['bssid'] or network['ssid'] != args.ssid):
        raise ValueError('AC 侧 VAP 的状态、BSSID 或 SSID 不符')
    if network['security'].upper() not in ('WPA2', 'WPA2-PSK') or vap[6].upper() != 'WPA2-PSK':
        raise ValueError('STA 与 AC 未同时确认 WPA2-PSK 认证')
    return dict(ap=sta[2], radio_wlan=sta[3], vlan=args.vlan, ssid=sta[10],
                bssid=network['bssid'], ip=sta[9], mac=address['mac'], security=vap[6])


def _gateway(console, args):
    from .acceptance import ipv4_values, display_matches

    cidr = getattr(args, 'gateway', None)
    if cidr is None:
        port = f'Vlanif{args.vlan}'
        raw = console.run('display ip interface brief')
        values = ipv4_values(raw, port)
        if (not display_matches(args.ac, 'display ip interface brief', raw) or len(values) != 1 or
                not re.fullmatch(r'[\d.]+/\d+ up up', values[0])):
            raise ValueError(f'未确认 AC 的 {port} 网关，外部网关请指定 --gateway IPv4/前缀')
        cidr = values[0].split()[0]
    gateway = IPv4Interface(cidr)
    if (not 1 <= gateway.network.prefixlen <= 30 or gateway.ip.is_loopback or gateway.ip.is_multicast
            or gateway.ip in (gateway.network.network_address, gateway.network.broadcast_address)):
        raise ValueError('需要有效的业务网关 IPv4/前缀')
    return gateway


def verify(win, info, ctl, args):
    from ..compiler.topo import _OPTION
    from .acceptance import display_matches

    target = terminal.normalize('ping ' + args.target)
    if not 1 <= args.vlan <= 4094:
        raise ValueError('VLAN 需要在 1–4094 之间')
    ac = _unique([d for d in checked_devices(args.topo) if d.name == args.ac and d.model == 'AC6005'], 'AC6005')
    dev = _unique([d for d in read_topo(args.topo) if d.name == info['name']], '拓扑 STA')
    macs = [v for k, v in _OPTION.findall(dev.settings) if k == 'simsta_mac']
    if dev.model != 'STA' or len(macs) != 1 or _mac(macs[0]) != info['mac']:
        raise ValueError('STA 名称、机型或 MAC 与拓扑不符')
    result = dict(ok=False, associated=False, addressed=False, reachable=False, ac=ac.name)
    try:
        active = _unique([r for r in networks(win.rows(ctl)) if r['connected']], '已连接网络')
        select([active], args.ssid, args.bssid)
        raw = terminal.exchange(win, info, ctl[1084], 'ipconfig', args.timeout, 'STA>')
        address = terminal.parse_ipconfig(raw, prompt='STA>')
        result.update(ipconfig=raw, address=address)
        with ConsoleSession(ConsoleConfig(port=ac.com_port, timeout=args.timeout)) as console:
            prompt = console.prompt()
            if prompt != f'<{ac.name}>':
                raise ValueError('AC 提示符与拓扑名称不符')
            stations = console.run('display station all')
            vaps = console.run('display vap all')
            if not (display_matches(ac.name, 'display station all', stations)
                    and display_matches(ac.name, 'display vap all', vaps)):
                raise ValueError('AC 查询回显不完整')
            record = match_ac(active, address, stations, vaps, args)
            result.update(associated=True, station=record)
            expected = _gateway(console, args)
            result.update(expected_gateway=str(expected), gateway_source='explicit' if getattr(args, 'gateway', None) else 'AC')
        interface = IPv4Interface(address['ip'] + '/' + address['mask'])
        gateway = ip_address(address['gateway'])
        if (not address['assigned'] or address['ip'] != record['ip'] or gateway != expected.ip
                or interface.network != expected.network or interface.ip.is_loopback or interface.ip.is_multicast
                or gateway.is_unspecified or interface.ip == gateway or
                {gateway, interface.ip} & {interface.network.network_address, interface.network.broadcast_address}):
            raise ValueError('STA 地址、掩码、网关与业务网段或 AC 记录不符')
        result['addressed'] = True
        terminal.check_remote(args.target, address)
        reply = terminal.exchange(win, info, ctl[1084], target, args.timeout, 'STA>')
        stats = terminal.parse_ping(reply, args.target, prompt='STA>')
        result.update(ping=reply, stats=stats, reachable=stats['received'] > 0)
        if [r for r in networks(win.rows(ctl)) if r['connected']] != [active]:
            raise ValueError('测试期间无线关联发生变化')
        result['ok'] = result['reachable']
    except (OSError, ValueError, RuntimeError) as exc:
        result['error'] = str(exc)
    return result


def station(args):
    if sys.platform != 'win32':
        raise ValueError('请在运行 eNSP_Client 的 Windows 交互会话中执行 STA 命令')
    from .sta_windows import Stations
    win = Stations()
    info, ctl = _unique([(i, c) for i, c in win.stations() if i['name'] == args.name and
                         (args.pid is None or i['pid'] == args.pid)], 'STA')
    if args.action == 'inspect':
        return dict(ok=True, **info)
    if not math.isfinite(args.timeout) or not 0 < args.timeout <= 300:
        raise ValueError('超时须在 0 到 300 秒之间')
    if not info['ready']:
        raise ValueError('STA 未启动、命令未结束或有未提交输入')
    if args.action == 'scan':
        rows = networks(scan(win, ctl, args.timeout))
        return dict(ok=bool(rows), networks=rows, **info)
    if args.action == 'connect':
        return dict(**info, **connect(win, ctl, args))
    if args.action == 'verify':
        return dict(**info, **verify(win, info, ctl, args))
    command = terminal.normalize('ping ' + args.target if args.action == 'ping' else
                                 'ipconfig /renew' if args.renew else 'ipconfig')
    raw = terminal.exchange(win, info, ctl[1084], command, args.timeout, 'STA>')
    if args.action == 'ping':
        parsed = terminal.parse_ping(raw, args.target, prompt='STA>')
        ok = parsed['received'] > 0
    else:
        parsed = terminal.parse_ipconfig(raw, command, prompt='STA>')
        ok = parsed['assigned'] and "Can't find DHCP server" not in raw
    return dict(ok=ok, name=args.name, command=command, output=raw, **parsed)
