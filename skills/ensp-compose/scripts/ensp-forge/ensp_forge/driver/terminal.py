"""Built-in eNSP PC commands and replayable transcripts. No VRP console required."""
from ipaddress import ip_address, IPv4Address, IPv4Interface, IPv6Interface
import math
import re
import sys
import time


def normalize(command):
    if command in ('ipconfig', 'ipconfig /renew'):
        return command
    match = re.fullmatch(r'ping ([0-9A-Fa-f:.]+)', command)
    if not match:
        raise ValueError('只支持 ipconfig、ipconfig /renew 和 ping 单播 IP')
    ip = ip_address(match[1])
    if ip.is_unspecified or ip.is_multicast or str(ip) == '255.255.255.255':
        raise ValueError('请提供单播 IP')
    return f'ping {ip}'


def _body(command, raw, prompt='PC>'):
    lines = raw.strip().splitlines()
    if (len(lines) < 3 or lines[0] != prompt + command or lines[-1] != prompt
            or any('PC>' in line or 'STA>' in line for line in lines[1:-1])):
        raise ValueError(f'命令回显不一致、混入其他命令或缺少末尾 {prompt}')
    return [line.strip() for line in lines[1:-1] if line.strip()]


def parse_ipconfig(raw, command='ipconfig', *, prompt='PC>'):
    fields = {}
    for line in _body(command, raw, prompt):
        match = re.fullmatch(r'([^.]+)\.+:\s*(.*)', line)
        if match:
            key, value = match.groups()
            if key in fields:
                raise ValueError(f'重复字段 {key}')
            fields[key] = value
    try:
        mac = fields['Physical address'].upper()
        if not re.fullmatch(r'(?:[0-9A-F]{2}-){5}[0-9A-F]{2}', mac):
            raise ValueError('PC MAC 格式异常')
        addr = IPv4Interface(fields['IPv4 address'] + '/' + fields['Subnet mask'])
        if str(addr.netmask) != fields['Subnet mask']:
            raise ValueError('子网掩码格式异常')
        data = dict(ip=str(addr.ip), mask=str(addr.netmask), gateway=str(IPv4Address(fields['Gateway'])),
                    mac=mac, dns=fields.get('DNS server', ''), assigned=not addr.ip.is_unspecified)
        if fields.get('IPv6 address'):
            data['ipv6'] = str(IPv6Interface(fields['IPv6 address'].replace(' ', '')))
        if fields.get('Link local IPv6 address'):
            data['ipv6_link_local'] = str(IPv6Interface(fields['Link local IPv6 address'].replace(' ', '')).ip)
        if fields.get('IPv6 gateway'):
            data['ipv6_gateway'] = str(ip_address(fields['IPv6 gateway']))
        return data
    except KeyError as exc:
        raise ValueError(f'ipconfig 缺少字段 {exc}') from exc


def check_remote(target, address):
    def canonical(ip):
        return (ip.ipv4_mapped or ip) if ip.version == 6 else ip

    interface = IPv4Interface(address['ip'] + '/' + address['mask'])
    local = {interface.ip}
    if interface.network.prefixlen < 31:
        local.update((interface.network.network_address, interface.network.broadcast_address))
    for key in ('ipv6', 'ipv6_link_local'):
        if address.get(key):
            local.add(canonical(IPv6Interface(address[key]).ip))
    ip = canonical(ip_address(target))
    if ip in local or ip.is_loopback or ip.is_unspecified or ip.is_multicast or str(ip) == '255.255.255.255':
        raise ValueError('转发测试需指定本机以外的单播目标')


def parse_ping(raw, target, *, prompt='PC>'):
    target = ip_address(target)
    lines = _body(f'ping {target}', raw, prompt)
    if not lines:
        raise ValueError('ping 缺少回显')
    header = re.fullmatch(r'Ping (\S+): (\d+) data bytes, Press Ctrl_C to break', lines[0])
    if not header or ip_address(header[1]) != target:
        raise ValueError('ping 目标与命令不一致')
    seqs, timeouts = set(), 0
    for line in lines[1:6]:
        if line == 'Request timeout!':
            timeouts += 1
            continue
        m = re.fullmatch(r'From (\S+): bytes=(\d+) seq=(\d+) (?:ttl|hop limit)=\d+ time[=<]\d+ ms', line)
        if (not m or ip_address(m[1]) != target or m[2] != header[2]
                or not 1 <= int(m[3]) <= 5 or int(m[3]) in seqs):
            raise ValueError('应答来源、字节数、序号或超时记录异常')
        seqs.add(int(m[3]))
    stats = re.fullmatch(r'--- (\S+) ping statistics ---\n(\d+) packet\(s\) transmitted\n'
                         r'(\d+) packet\(s\) received\n(\d+(?:\.\d+)?)% packet loss'
                         r'(?:\nround-trip min/avg/max = [\d./]+ ms)?', '\n'.join(lines[6:]))
    if (not stats or ip_address(stats[1]) != target or int(stats[2]) != 5
            or int(stats[3]) != len(seqs) or float(stats[4]) != timeouts * 20):
        raise ValueError('ping 统计缺失或与逐包结果不一致')
    return dict(target=str(target), sent=5, received=len(seqs), loss_percent=timeouts*20,
                outcome='lost' if not seqs else 'partial' if timeouts else 'complete')


def transport():
    if sys.platform != 'win32':
        raise ValueError('请在运行 eNSP_Client 的 Windows 交互会话中执行 PC 命令')
    from .pc_windows import Windows
    return Windows()


def locate(win, name, pid=None):
    entries = [(info, hwnd) for info, hwnd in win.pcs() if info['name'] == name and
               (pid is None or info['pid'] == pid)]
    if len(entries) != 1:
        raise ValueError(f'{name} 匹配到 {len(entries)} 个 eNSP PC，请核对名称和进程')
    return entries[0]


def execute(win, name, command, *, pid=None, timeout=30, mac=None, mode=None):
    info, hwnd = locate(win, name, pid)
    return exchange(win, info, hwnd, command, timeout, 'PC>', mac, mode)


def exchange(win, info, hwnd, command, timeout, prompt, mac=None, mode=None):
    name = info['name']
    command = normalize(command)
    if not math.isfinite(timeout) or not 0 < timeout <= 300:
        raise ValueError('超时须在 0 到 300 秒之间')
    if (mac and mac != info['mac'].upper()) or (mode and mode != info['mode']):
        raise ValueError(f'{name} 网卡 MAC 或地址模式与工程不符')
    if command == 'ipconfig /renew' and info['mode'] != 'dhcp':
        raise ValueError('只允许 DHCP 模式的终端续租')
    before = win.text(hwnd)
    if not before.endswith(prompt):
        raise ValueError(f'{name} 终端正忙、有未提交输入或未就绪')
    deadline = time.monotonic() + timeout
    win.type_line(hwnd, command, info['pid'])
    while time.monotonic() < deadline:
        after = win.text(hwnd)
        if not after.startswith(before) or win.pid(hwnd) != info['pid']:
            raise ValueError('终端控件或历史缓冲区发生变化，停止读取')
        delta = after[len(before):]
        if delta.endswith(prompt):
            raw = prompt + delta
            _body(command, raw, prompt)
            if command.startswith('ipconfig') and parse_ipconfig(raw, command, prompt=prompt)['mac'] != info['mac'].upper():
                raise ValueError('ipconfig 网卡与终端设置页不一致')
            return raw
        time.sleep(.1)
    raise TimeoutError(f'{name} 未在 {timeout:g} 秒内返回 {prompt}，请等待当前命令结束')


def terminal(args):
    win = transport()
    if args.action == 'list':
        pcs = [item for item, _ in win.pcs() if args.pid is None or item['pid'] == args.pid]
        return dict(ok=bool(pcs), pcs=sorted(pcs, key=lambda item: item['name']))
    if args.action == 'inspect':
        info, _ = locate(win, args.name, args.pid)
        return dict(ok=True, **info)
    command = normalize('ping ' + args.target if args.action == 'ping' else
                        'ipconfig /renew' if args.renew else 'ipconfig')
    raw = execute(win, args.name, command, pid=args.pid, timeout=args.timeout)
    report = dict(name=args.name, command=command, output=raw, ok=False)
    try:
        if args.action == 'ping':
            report.update(parse_ping(raw, args.target))
            report['ok'] = report['received'] > 0
        else:
            report.update(parse_ipconfig(raw, command))
            report['ok'] = report['assigned'] and "Can't find DHCP server" not in raw
    except ValueError as exc:
        report['error'] = str(exc)
    return report
