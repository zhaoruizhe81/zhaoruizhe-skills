"""编译 Server-PT 服务、WRT 地址和终端静态 IPv6。回读只依赖 ENGINE。"""
from __future__ import annotations

import ipaddress as ip
import re
import xml.etree.ElementTree as ET

from pkt_edit import escape, one
from . import catalog, ios, wireless


_HOME = ".//FILE[NAME='http:']/FILES/FILE[NAME='index.html']/FILE_CONTENT/TEXT"
_BINDINGS = 'DHCP_SERVERS/ASSOCIATED_PORTS'
_DATA = {'http': 'page', 'dns': 'records', 'dhcp': 'pools', 'ftp': 'accounts'}
_ZERO = '0.0.0.0'


def _text(value, path):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f'{path}: 需要单行非空文本')
    return value


def _pool_range(pool, path, net, reserved):
    if net.prefixlen > 30:
        raise ValueError(f'{path}: DHCP 地址池网段过小')
    start, end = (ios.usable(ios.address(pool[k], f'{path}.{k}'), net, f'{path}.{k}')
                  for k in ('start', 'end'))
    if start > end:
        raise ValueError(f'{path}.end: 小于起始地址')
    if 'dns' in pool:
        dns = ios.address(pool['dns'], path + '.dns')
        if dns.is_unspecified or dns.is_multicast:
            raise ValueError(f'{path}.dns: 需要 DNS 服务器的单播地址')
        reserved.append(dns)
    for addr in reserved:
        if start <= addr <= end:
            raise ValueError(f'{path}.start/end: 地址池包含已占用地址 {addr}')


def _server(device):
    config = ios.fields(device.get('services', {}), 'services', _DATA)
    for key, payload in _DATA.items():
        path = 'services.' + key
        entry = config.setdefault(key, {'enabled': False})
        ios.fields(entry, path, {'enabled', payload}, ('enabled',))
        enabled = ios.flag(entry, 'enabled', path)
        if key == 'http':
            page = entry.get('page', '')
            if not isinstance(page, str):
                raise ValueError('services.http.page: 需要网页文本')
            try:
                escape(page)
            except ValueError as exc:
                raise ValueError('services.http.page: 含 XML 非法字符') from exc
            if page or enabled:
                entry['page'] = page.replace('\r\n', '\n').replace('\r', '\n')
            else:
                entry.pop('page', None)
            continue

        path += '.' + payload
        rows = ios.array(entry.get(payload, []), path, nonempty=enabled and key != 'dns')
        if not rows:
            entry.pop(payload, None)
        names, networks = set(), []
        for index, row in enumerate(rows):
            p = f'{path}[{index}]'
            if key == 'dns':
                ios.fields(row, p, {'name', 'ip', 'ttl'}, ('name', 'ip'))
                name = _text(row['name'], p + '.name')
                if len(name) > 253 or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                                          for label in name.split('.')):
                    raise ValueError(f'{p}.name: 无效的 DNS 主机名')
                ios.address(row['ip'], p + '.ip')
                ios.integer(row.setdefault('ttl', 86400), p + '.ttl', 0, 2147483647)
            elif key == 'ftp':
                ios.fields(row, p, {'username', 'password', 'permissions'}, ('username', 'password'))
                name = _text(row['username'], p + '.username')
                _text(row['password'], p + '.password')
                perm = _text(row.setdefault('permissions', 'RL'), p + '.permissions')
                if set(perm) - set('RWDNL') or len(set(perm)) != len(perm):
                    raise ValueError(f'{p}.permissions: 需使用 RWDNL 中不重复的权限字符')
            else:
                ios.fields(row, p, {'name', 'network', 'start', 'end', 'gateway', 'dns'},
                           ('name', 'network', 'start', 'end'))
                name = _text(row['name'], p + '.name')
                net = ios.network(row['network'], p + '.network')
                if any(net.overlaps(other) for other in networks):
                    raise ValueError(f'{p}.network: DHCP 地址池网段重叠')
                networks.append(net)
                row['network'] = str(net)
                reserved = []
                if device.get('ip') not in (None, 'dhcp'):
                    reserved.append(ios.interface_ip(device['ip'], 'ip').ip)
                elif enabled:
                    raise ValueError(f'{p}: 启用 DHCP 服务需要服务器静态 ip')
                if 'gateway' in row:
                    gw = ios.address(row['gateway'], p + '.gateway')
                    reserved.append(ios.usable(gw, net, p + '.gateway'))
                _pool_range(row, p, net, reserved)
            if name.casefold() in names:
                field = 'username' if key == 'ftp' else 'name'
                raise ValueError(f'{p}.{field}: 名称重复')
            names.add(name.casefold())
    return config


def _router(device):
    for key in ('ip', 'gateway', 'dns'):
        if key in device:
            raise ValueError(f'{key}: WRT300N 的地址写在 wireless 内')
    w = ios.fields(device.get('wireless'), 'wireless',
                   {'ssid', 'lan', 'wan', 'gateway', 'dns', 'dhcp'}, ('ssid', 'lan'))
    lan = ios.interface_ip(w['lan'], 'wireless.lan')
    w['lan'] = str(lan)
    if w.setdefault('wan', 'dhcp') == 'dhcp':
        if 'gateway' in w:
            raise ValueError('wireless.gateway: 动态 WAN 不指定网关')
    else:
        wan = ios.interface_ip(w['wan'], 'wireless.wan')
        w['wan'] = str(wan)
        if wan.network.overlaps(lan.network):
            raise ValueError('wireless.wan: WAN 和 LAN 网段重叠')
        gw = ios.address(w.get('gateway'), 'wireless.gateway')
        if ios.usable(gw, wan.network, 'wireless.gateway') == wan.ip:
            raise ValueError('wireless.gateway: WAN 地址与网关重复')
    if 'dns' in w:
        ios.address(w['dns'], 'wireless.dns')
    pool = w.setdefault('dhcp', {'enabled': False})
    ios.fields(pool, 'wireless.dhcp', {'enabled', 'start', 'end', 'dns'}, ('enabled',))
    if ios.flag(pool, 'enabled', 'wireless.dhcp') or len(pool) > 1:
        for key in ('start', 'end'):
            if key not in pool:
                raise ValueError(f'wireless.dhcp.{key}: 缺少地址池边界')
        _pool_range(pool, 'wireless.dhcp', lan.network, [lan.ip])


def validate(device: dict, target: str) -> None:
    """在展开副本中规范地址、服务开关与可选默认值，便于独立回读逐字段比较。"""
    catalog.require_target(target)
    if not isinstance(device, dict) or not isinstance(device.get('model'), str):
        raise ValueError('model: 需要设备型号')
    model = device['model']
    if model == 'Server-PT':
        device['services'] = _server(device)
    elif 'services' in device:
        raise ValueError('services: 仅支持 Server-PT')
    if model == catalog.WRT:
        _router(device)
    if 'wireless' in device:
        wireless.validate(device)
    if 'gateway6' in device and 'ipv6' not in device:
        raise ValueError('gateway6: 需要终端静态 ipv6 地址')
    if 'ipv6' in device:
        if model not in catalog.HOSTS:
            raise ValueError('ipv6: 仅支持 PC-PT、Laptop-PT 和 Server-PT 的静态地址')
        host = ios.interface_ip(device['ipv6'], 'ipv6', 6)
        if host.ip.is_unspecified or host.ip.is_multicast or host.ip.is_loopback or host.ip.is_link_local:
            raise ValueError('ipv6: 需要非链路本地的单播地址')
        device['ipv6'] = str(host)
        if 'gateway6' in device:
            gw = ios.address(device['gateway6'], 'gateway6', 6)
            if (gw == host.ip or gw.is_unspecified or gw.is_multicast or gw.is_loopback
                    or not (gw.is_link_local or gw in host.network)):
                raise ValueError('gateway6: 需要不同于本机的同前缀或链路本地单播地址')
            device['gateway6'] = str(gw)


def _add(parent, **values):
    for tag, value in values.items():
        ET.SubElement(parent, tag).text = str(value)


def _write_dhcp(server, enabled, pools):
    one(server, 'ENABLED').text = str(int(enabled))
    holder = one(server, 'POOLS')
    holder.clear()
    for row in pools:
        net = ip.IPv4Network(row['network'])
        size = int(ip.IPv4Address(row['end'])) - int(ip.IPv4Address(row['start'])) + 1
        pool = ET.SubElement(holder, 'POOL')
        _add(pool, NAME=row['name'], NETWORK=net.network_address, MASK=net.netmask,
             DEFAULT_ROUTER=row.get('gateway', _ZERO), TFTP_ADDRESS=_ZERO,
             START_IP=row['start'], END_IP=row['end'], DNS_SERVER=row.get('dns', _ZERO),
             MAX_USERS=size, DOMAIN_NAME='')
        ET.SubElement(pool, 'DHCP_POOL_LEASES')
        _add(pool, LEASE_TIME=86400000, WLC_ADDRESS=_ZERO)


def _write_server(engine, config):
    for key in ('http', 'dns', 'ftp'):
        one(engine, key.upper() + '_SERVER/ENABLED').text = str(int(config[key]['enabled']))
    # 0.4.1 的 Server-PT 有两套 FILE_MANAGER，PT 重存后也可能只保留一套。
    pages = engine.findall(_HOME)
    if not pages:
        raise ValueError('services.http.page: 模板缺少 http:/index.html')
    for page in pages:
        page.text = config['http'].get('page', '')
    records = one(engine, 'DNS_SERVER/NAMESERVER-DATABASE')
    records.clear()
    for row in config['dns'].get('records', []):
        _add(ET.SubElement(records, 'RESOURCE-RECORD'), TYPE='A-REC', NAME=row['name'],
             TTL=row['ttl'], IPADDRESS=row['ip'])
    accounts = one(engine, 'FTP_SERVER/USER_ACCOUNT_MNGR')
    accounts.clear()
    for row in config['ftp'].get('accounts', []):
        _add(ET.SubElement(accounts, 'ACCOUNT'), USERNAME=row['username'],
             PASSWORD=row['password'], PERMISSIONS=row['permissions'])
    # 单网卡模板重复绑定了两次 FastEthernet0，保留一份并移除旧地址池和租约。
    bindings = one(engine, _BINDINGS)
    ports = bindings.findall('ASSOCIATED_PORT')
    if not ports or any(p.findtext('NAME') != 'FastEthernet0' for p in ports):
        raise ValueError('services.dhcp: 需要 Server-PT 单网卡 FastEthernet0 模板')
    for port in ports[1:]:
        bindings.remove(port)
    dhcp = config['dhcp']
    _write_dhcp(one(ports[0], 'DHCP_SERVER'), dhcp['enabled'], dhcp.get('pools', []))


def _write_router(engine, w):
    lan = ip.IPv4Interface(w['lan'])
    wan = None if w['wan'] == 'dhcp' else ip.IPv4Interface(w['wan'])
    for tag, value in {'INTERNET_CONNECTION_TYPE': '2' if wan else '0',
                       'INTERNET_IP_ADDRESS': wan.ip if wan else _ZERO,
                       'INTERNET_SUBNET_MASK': wan.netmask if wan else _ZERO,
                       'DEFAULT_GATEWAY': w.get('gateway', _ZERO),
                       'DNS_CLIENT/SERVER_IP': w.get('dns', ''),
                       'LAN_IP_ADDRESS': lan.ip, 'LAN_SUBNET_MASK': lan.netmask}.items():
        one(engine, tag).text = str(value)
    internet = one(engine, './/MODULE/PORT[IP]')
    one(internet, 'IP').text = str(wan.ip) if wan else ''
    one(internet, 'SUBNET').text = str(wan.netmask) if wan else ''
    for tag, value in {'PORT_GATEWAY': w.get('gateway', ''), 'PORT_DNS': w.get('dns', ''),
                       'PORT_DHCP_ENABLE': 'false' if wan else 'true'}.items():
        field = one(internet, tag, optional=True)
        if field is None:
            field = ET.SubElement(internet, tag)
        field.text = value
    dhcp = w['dhcp']
    pools = []
    if 'start' in dhcp:
        pools.append(dict(dhcp, name='linksysPool', network=str(lan.network), gateway=str(lan.ip)))
    _write_dhcp(one(engine, 'DHCP_SERVER'), dhcp['enabled'], pools)
    for tag in ('SINGLE_PORT_FORWARDING', 'ACCESS_POLICIES'):
        one(engine, tag).clear()
    one(engine, 'DMZ_SETTINGS/STATUS').text = 'false'
    one(engine, 'DMZ_SETTINGS/DESTINATION_IP_ADDR').text = _ZERO


def _host_port(engine):
    # 蓝牙辅助口也可能保存 IP 和 IPV6_ADDRESSES，不参与终端主网卡选择。
    ports = [p for p in engine.findall('.//MODULE/PORT')
             if p.findtext('TYPE') not in (None, 'eBluetooth') and
             (p.find('IP') is not None or p.find('IPV6_ADDRESSES') is not None)]
    if len(ports) > 1:
        raise ValueError('wireless/ipv6: 多网卡终端需人工确认主网卡')
    return ports[0] if ports else None


def _write_ipv6(engine, device):
    port = _host_port(engine)
    if port is None:
        raise ValueError('ipv6: 缺少可用的终端网卡')
    host = ip.IPv6Interface(device['ipv6'])
    gateway = device.get('gateway6', '').upper()
    # 旧笔记本模板只有设备网关，端口补齐与 PC、无线卡相同的原生网关标签。
    one(engine, 'GATEWAYV6').text = gateway
    for tag, value in {'IPV6_ENABLED': 'true', 'IPV6_ADDRESS_AUTOCONFIG': 'false',
                       'IPV6_PORT_DHCP_ENABLED': 'false', 'IPV6_PORT_GATEWAY': gateway}.items():
        node = one(port, tag, optional=True)
        if node is None:
            node = ET.SubElement(port, tag)
        node.text = value
    auto = one(port, 'IPV6_PORT_AUTO_CONFIG_ENABLED', optional=True)
    if auto is not None:
        auto.text = 'false'
    one(engine, 'DHCPV6_MAIN/ENABLED_PORTS').clear()
    # 克隆模板会遗留相同的链路本地地址。按新网卡 MAC 生成 modified EUI-64。
    raw = one(port, 'MACADDRESS').text or ''
    if not re.fullmatch(r'[0-9A-Fa-f]{4}(?:\.[0-9A-Fa-f]{4}){2}', raw):
        raise ValueError('ipv6: 端口 MACADDRESS 格式无效')
    mac = int(raw.replace('.', ''), 16) ^ (1 << 41)
    iid = (mac >> 24) << 40 | (0xfffe << 24) | (mac & 0xffffff)
    link = str(ip.IPv6Address(int(ip.IPv6Address('fe80::')) | iid)).upper()
    for tag in ('IPV6_LINK_LOCAL', 'IPV6_DEFAULT_LINK_LOCAL'):
        one(port, tag).text = link
    addresses = one(port, 'IPV6_ADDRESSES')
    addresses.clear()
    _add(ET.SubElement(addresses, 'IPV6_ADDRESS'), ADDRESS=str(host.ip).upper(),
         PREFIX=host.network.prefixlen, TYPE=0)


def apply(lab, ref: str, device: dict, target: str) -> None:
    """作用于新建设备。调用方随后在最终网卡上写入 IPv4。"""
    validate(device, target)
    if not device.keys() & {'services', 'wireless', 'ipv6'}:
        return
    engines = [e for e in lab.devs.findall('DEVICE/ENGINE') if e.findtext('SAVE_REF_ID') == ref]
    if len(engines) != 1 or one(engines[0], 'TYPE').get('model') != device['model']:
        raise ValueError('model: 原生设备引用不唯一或型号不符')
    engine = engines[0]
    if 'services' in device:
        _write_server(engine, device['services'])
    if 'wireless' in device:
        wireless.apply(lab, engine, device)
        if device['model'] == catalog.WRT:
            _write_router(engine, device['wireless'])
    if 'ipv6' in device:
        _write_ipv6(engine, device)


def _enabled(server):
    flag = one(server, 'ENABLED').text
    if flag not in ('0', '1'):
        raise ValueError(f'{server.tag}/ENABLED: 未识别的服务开关')
    return flag == '1'


def _read_dhcp(server):
    enabled = _enabled(server)
    pools = []
    for pool in one(server, 'POOLS').findall('POOL'):
        start, end = pool.findtext('START_IP'), pool.findtext('END_IP')
        if not enabled and pool.findtext('NAME') == 'serverPool' and start == pool.findtext('NETWORK'):
            # 关闭服务时 PT 可能保存初始 serverPool，占位行没有可分配范围。
            continue
        try:
            net = ip.IPv4Network(f"{pool.findtext('NETWORK')}/{pool.findtext('MASK')}")
            size = int(ip.IPv4Address(end)) - int(ip.IPv4Address(start)) + 1
            if (size < 1 or size != int(pool.findtext('MAX_USERS', '')) or
                    ip.IPv4Address(start) not in net or ip.IPv4Address(end) not in net):
                raise ValueError
        except ValueError:
            raise ValueError('DHCP_SERVER/POOLS: 原生网段、起止地址或 MAX_USERS 不一致') from None
        row = {'name': pool.findtext('NAME'), 'network': str(net), 'start': start, 'end': end}
        for key, tag in (('gateway', 'DEFAULT_ROUTER'), ('dns', 'DNS_SERVER')):
            if pool.findtext(tag) not in (None, '', _ZERO):
                row[key] = pool.findtext(tag)
        pools.append(row)
    return {'enabled': enabled, **({'pools': pools} if pools else {})}


def _read_server(engine):
    config = {}
    for key in ('http', 'dns', 'ftp'):
        server = one(engine, key.upper() + '_SERVER', optional=True)
        if server is None:
            continue
        entry = config[key] = {'enabled': _enabled(server)}
        if key == 'http':
            pages = {p.text or '' for p in engine.findall(_HOME)}
            if len(pages) > 1:
                raise ValueError('services.http.page: 多份 http:/index.html 内容冲突')
            if pages and (entry['enabled'] or pages != {''}):
                entry['page'] = pages.pop()
        elif key == 'dns':
            for rec in one(server, 'NAMESERVER-DATABASE'):
                if rec.tag != 'RESOURCE-RECORD' or rec.findtext('TYPE') != 'A-REC':
                    raise ValueError('services.dns.records: 仅能回读 A-REC，其他记录需人工核对')
                ttl = rec.findtext('TTL', '')
                if not ttl.isdecimal():
                    raise ValueError('services.dns.records.ttl: 无效原生 TTL')
                entry.setdefault('records', []).append({'name': rec.findtext('NAME'),
                                                         'ip': rec.findtext('IPADDRESS'), 'ttl': int(ttl)})
        else:
            for user in one(server, 'USER_ACCOUNT_MNGR').findall('ACCOUNT'):
                entry.setdefault('accounts', []).append({k: user.findtext(k.upper())
                                                         for k in ('username', 'password', 'permissions')})
    port = one(engine, _BINDINGS + '/ASSOCIATED_PORT', optional=True)
    if port is not None:
        if port.findtext('NAME') != 'FastEthernet0':
            raise ValueError('services.dhcp: 非 FastEthernet0 绑定需人工核对')
        config['dhcp'] = _read_dhcp(one(port, 'DHCP_SERVER'))
    return config


def _read_router(engine):
    w = wireless.read(engine, catalog.WRT)
    lan = ip.IPv4Interface(f"{engine.findtext('LAN_IP_ADDRESS')}/{engine.findtext('LAN_SUBNET_MASK')}")
    w['lan'] = str(lan)
    mode = engine.findtext('INTERNET_CONNECTION_TYPE')
    port = one(engine, './/MODULE/PORT[IP]')
    dhcp = port.findtext('PORT_DHCP_ENABLE')
    if mode in ('0', '2') and dhcp is not None and dhcp != ('true' if mode == '0' else 'false'):
        raise ValueError('wireless.wan: Internet 端口 DHCP 与 WAN 模式冲突')
    if mode == '0':
        w['wan'] = 'dhcp'
    elif mode == '2':
        addr, mask = (engine.findtext(t) for t in ('INTERNET_IP_ADDRESS', 'INTERNET_SUBNET_MASK'))
        if (addr, mask) != (port.findtext('IP'), port.findtext('SUBNET')):
            raise ValueError('wireless.wan: 设备与 Internet 端口地址不一致')
        if port.findtext('PORT_GATEWAY') not in (None, engine.findtext('DEFAULT_GATEWAY')):
            raise ValueError('wireless.gateway: 设备与 Internet 端口网关不一致')
        w.update(wan=str(ip.IPv4Interface(f'{addr}/{mask}')), gateway=engine.findtext('DEFAULT_GATEWAY'))
    else:
        raise ValueError('wireless.wan: 仅支持静态地址和 DHCP，其他 WAN 模式需人工核对')
    if engine.findtext('DNS_CLIENT/SERVER_IP'):
        w['dns'] = engine.findtext('DNS_CLIENT/SERVER_IP')
    service = _read_dhcp(one(engine, 'DHCP_SERVER'))
    pools = service.pop('pools', [])
    if pools:
        pool = pools[0]
        if len(pools) != 1 or pool['network'] != str(lan.network) or pool.get('gateway') != str(lan.ip):
            raise ValueError('wireless.dhcp: LAN 与 DHCP 地址池不一致')
        service.update({k: pool[k] for k in ('start', 'end', 'dns') if k in pool})
    w['dhcp'] = service
    return w


def _read_ipv6(engine, port):
    if port.findtext('IPV6_ENABLED') != 'true':
        return {}
    addresses = port.findall('IPV6_ADDRESSES/IPV6_ADDRESS')
    if not addresses:
        return {}
    if (len(addresses) != 1 or addresses[0].findtext('TYPE') != '0' or
            any(port.findtext(tag) == 'true' for tag in ('IPV6_PORT_DHCP_ENABLED',
                'IPV6_ADDRESS_AUTOCONFIG', 'IPV6_PORT_AUTO_CONFIG_ENABLED'))):
        raise ValueError('ipv6: 多地址、动态地址或未知地址类型需人工核对')
    record = addresses[0]
    host = ios.interface_ip(f"{record.findtext('ADDRESS')}/{record.findtext('PREFIX')}", 'ipv6', 6)
    result = {'ipv6': str(host)}
    gw = engine.findtext('GATEWAYV6', '')
    port_gw = port.findtext('IPV6_PORT_GATEWAY', gw)
    gateway = ios.address(gw or '::', 'gateway6', 6)
    if gateway != ios.address(port_gw or '::', 'gateway6', 6):
        raise ValueError('gateway6: GATEWAYV6 与 IPV6_PORT_GATEWAY 不一致')
    if not gateway.is_unspecified:
        result['gateway6'] = str(gateway)
    return result


def read(engine: ET.Element) -> dict:
    """从原生字段还原设备规划。运行时租约和无线关联状态不作推断。"""
    tag = one(engine, 'TYPE')
    model = tag.get('model') or tag.get('customModel')
    if model == catalog.WRT:
        return {'wireless': _read_router(engine)}
    if model not in catalog.HOSTS:
        return {}
    result = {}
    if model == 'Server-PT':
        result['services'] = _read_server(engine)
    port = _host_port(engine)
    if port is not None:
        if port.findtext('TYPE', '').startswith('eHostWireless'):
            result['wireless'] = wireless.read(engine, model)
        result.update(_read_ipv6(engine, port))
    return result
