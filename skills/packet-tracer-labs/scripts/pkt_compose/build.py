"""从展开规划创建新工程。所有转换都发生在独立的临时目录。"""
from __future__ import annotations

import csv
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import tempfile
import uuid
import xml.etree.ElementTree as ET

import pkt_lint
from pkt_topology import parse_port_table
from . import catalog
from .plan import address_rows


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                          encoding='utf-8')


def digest(path):
    with open(path, 'rb') as src:
        h = hashlib.sha256()
        for part in iter(lambda: src.read(65536), b''):
            h.update(part)
    return h.hexdigest()


def _put(parent, tag, value):
    node = parent.find(tag)
    if node is None:
        node = ET.SubElement(parent, tag)
    node.text = str(value)


def _host(engine, device):
    ports = [p for p in engine.iter('PORT') if p.find('TYPE') is not None and
             p.findtext('TYPE') != 'eBluetooth' and
             (p.find('IP') is not None or p.find('PORT_DHCP_ENABLE') is not None)]
    if len(ports) != 1:
        raise ValueError(f"{device['id']}: 需要唯一 IPv4 网卡，发现 {len(ports)} 张")
    dhcp = device.get('ip') == 'dhcp'
    addr = ipaddress.IPv4Interface(device['ip']) if device.get('ip') and not dhcp else None
    gateway, dns = device.get('gateway', ''), device.get('dns', '')
    for tag, value in {'IP': addr.ip if addr else '', 'SUBNET': addr.netmask if addr else '',
                       'PORT_GATEWAY': gateway, 'PORT_DNS': dns,
                       'PORT_DHCP_ENABLE': str(dhcp).lower()}.items():
        _put(ports[0], tag, value)
    _put(engine, 'GATEWAY', gateway)
    client = engine.find('DNS_CLIENT')
    if client is not None:
        _put(client, 'SERVER_IP', dns)


def _vlans(engine, lines):
    table = engine.find('VLANS')
    if table is None:
        return
    for child in list(table):
        if child.get('number') not in {'1', '1002', '1003', '1004', '1005'}:
            table.remove(child)
    for i, line in enumerate(lines):
        match = re.fullmatch(r'vlan\s+(\d+)', line.strip(), re.I)
        if not match:
            continue
        number = match[1]
        node = table.find(f"VLAN[@number='{number}']")
        if node is None:
            node = ET.SubElement(table, 'VLAN', number=number, name=f'VLAN{int(number):04}')
        if i + 1 < len(lines) and lines[i+1].strip().lower().startswith('name '):
            node.set('name', lines[i+1].strip()[5:].strip())


def _configure(node, device, serial_rates):
    engine = node.find('ENGINE')
    if engine.find('SYS_NAME') is not None:
        _put(engine, 'SYS_NAME', device['name'])
    physical = [p for p in engine.iter('PORT') if p.find('TYPE') is not None]
    for port in physical:
        if 'Wireless' in port.findtext('TYPE'):
            continue
        # PT 会把 WIC-2T 上关闭的旧 IPv6 地址导回运行配置。路由器由 IOS 配置地址。
        if 'ios' in device and port.find('IPV6_ADDRESSES') is not None:
            port.find('IPV6_ADDRESSES').clear()
            for tag in ('IPV6_LINK_LOCAL', 'IPV6_PORT_GATEWAY', 'IPV6_PORT_DNS'):
                if port.find(tag) is not None:
                    _put(port, tag, '')
        for tag in ('POWER', 'FULLDUPLEX'):
            if port.find(tag) is not None:
                _put(port, tag, 'true')
    if 'ios' not in device:
        if device['model'] in catalog.HOSTS:
            _host(engine, device)
        return
    for tag, key in [('RUNNINGCONFIG', 'ios'), ('STARTUPCONFIG', 'startup')]:
        block = engine.find(tag)
        if block is None:
            block = ET.SubElement(engine, tag)
        block.clear()
        for line in device[key]:
            ET.SubElement(block, 'LINE').text = line
    if 'switch' in device['kind'].lower():
        _vlans(engine, device['ios'])
    interfaces = pkt_lint.parse_interfaces(device['ios'])
    # 使用完整槽号映射。仅按 Serial 最后一段编号会把第二张卡误写到第一张卡。
    for name, port in parse_port_table(node)[0]['ports'].items():
        p = physical[port['port_index']]
        rec = interfaces.get(name, {})
        if p.find('IP') is not None:
            for tag, value in [('IP', rec.get('ip') if rec.get('subnet') else ''),
                               ('SUBNET', rec.get('subnet') or ''), ('PORT_GATEWAY', ''), ('PORT_DNS', '')]:
                if p.find(tag) is not None:
                    _put(p, tag, value)
        if name.startswith('serial'):
            # 原生链路的两端都需置位，DTE 的初始速率为零，闲置串口不置位。
            rate = serial_rates.get((device['id'], name))
            _put(p, 'CLOCKRATEFLAG', str(rate is not None).lower())
            _put(p, 'CLOCKRATE', rate or 0)


def _notes(lab, plan):
    parent = lab.base.find('PHYSICALWORKSPACE/NOTES')
    for i, note in enumerate(plan['notes']):
        key = uuid.uuid5(uuid.NAMESPACE_URL, f"pkt-compose/{plan['id']}/note/{i}")
        node = ET.SubElement(parent, 'NOTE', uuid='{' + str(key) + '}')
        _put(node, 'X', note['x'])
        _put(node, 'Y', note['y'])
        _put(node, 'Z', 40000 + i)
        ET.SubElement(node, 'TEXT', translate='true').text = note['text']
        _put(node, 'NOTECLUSTERID', lab.base.findtext('CLUSTERS/ROOTCLUSTER/CLUSTERID'))
        _put(node, 'MEM_ADDR', 800000 + i)


def generate(plan, path):
    from . import services
    lab = catalog.new_lab(plan['target'])
    refs = {}
    for d in plan['devices']:
        ref = lab.add_device(d['model'], d['name'], x=d['x'], y=d['y'], power=d['power'])
        refs[d['id']] = ref
        catalog.install(lab, ref, d.get('modules', []))
        services.apply(lab, ref, d, plan['target'])
    rates = {}
    for link in plan['links']:
        a, pa = link['a'].split(':')
        b, pb = link['b'].split(':')
        if link['type'] == 'serial':
            lab.link(refs[a], pa, refs[b], pb, kind='serial', dce=refs[link['dce']], clock=link['clock'])
            for key, port in ((a, pa), (b, pb)):
                rates[key, port.lower()] = link['clock'] if link['dce'] == key else 0
        else:
            lab.link(refs[a], pa, refs[b], pb)
        cable = lab.net.find('LINKS')[-1].find('CABLE')
        if link['type'] == 'cross':
            _put(cable, 'TYPE', 'eCrossOver')
            _put(cable, 'GEO_VIEW_COLOR', '#f7990d')
        if link.get('down'):
            _put(cable, 'FUNCTIONAL', 'false')
    for node, device in zip(lab.devs, plan['devices']):
        _configure(node, device, rates)
    _notes(lab, plan)
    lab.save(str(path))


def build(plan, directory):
    from .verify import verify
    directory = Path(directory).absolute()
    if directory.is_symlink() or (directory.exists() and (not directory.is_dir() or any(directory.iterdir()))):
        raise ValueError(f'输出目录非空或为链接，请另选目录 {directory}')
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.pkt-', dir=directory.parent) as tmp:
        stage = Path(tmp) / 'project'
        configs = stage / 'configs'
        configs.mkdir(parents=True)
        pkt = stage / (plan['id'] + '.pkt')
        generate(plan, pkt)
        report = verify(plan, pkt)
        if not report['ok']:
            return report
        write_json(stage / 'expanded.json', plan)
        write_json(stage / 'verification.json', report)
        rows = list(address_rows(plan))
        with (stage / 'addresses.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, ['device','port','ip','gateway','dns','ipv6','gateway6'])
            writer.writeheader()
            writer.writerows(rows)
        for d in plan['devices']:
            if 'ios' in d:
                for key, suffix in [('ios', '.cfg'), ('startup', '.startup.cfg')]:
                    (configs / (d['id'] + suffix)).write_text('\n'.join(d[key]) + '\n', encoding='utf-8')
            else:
                write_json(configs / (d['id'] + '.json'), d)
        stage.rename(directory)
    return dict(report, packet=str(directory / pkt.name), output=str(directory))
