"""在原生无线服务和当前客户端配置文件中设置开放 SSID。"""
from __future__ import annotations

import ipaddress as ip
import xml.etree.ElementTree as ET

from pkt_edit import one
from . import catalog, ios


# 库里的 WPC300N 模板属于 ePtPdaModule，笔记本使用槽型匹配的 1W。
_CARDS = {'PC-PT': 'Linksys-WMP300N', 'Laptop-PT': 'PT-LAPTOP-NM-1W'}
_CURRENT = 'WIRELESS_CLIENT/CURRENT_PROFILE/WIRELESS_PROFILE'
_SAVED = 'WIRELESS_CLIENT/PROFILES/WIRELESS_PROFILE'


def validate(device):
    if device['model'] != catalog.WRT:
        if device['model'] not in _CARDS:
            raise ValueError('wireless: 仅支持 Linksys-WRT300N、PC-PT 和 Laptop-PT')
        ios.fields(device['wireless'], 'wireless', {'ssid'}, ('ssid',))
        if device.get('modules'):
            raise ValueError('wireless: 终端自动更换网卡，请勿另填 modules')
        if device.get('ip') not in (None, 'dhcp'):
            ios.interface_ip(device['ip'], 'ip')
    ssid = device['wireless']['ssid']
    if (not isinstance(ssid, str) or not ssid.strip() or not ssid.isprintable()
            or len(ssid.encode('utf-8')) > 32):
        raise ValueError('wireless.ssid: 需要 1 至 32 字节的可打印 UTF-8 名称')


def _install(lab, engine, model):
    card = _CARDS[model]
    if card not in lab.modules:
        raise ValueError(f'wireless: 缺少无线网卡模板 {card}')
    try:
        replacement = ET.fromstring(lab.modules[card])
    except ET.ParseError as exc:
        raise ValueError(f'wireless: 无线网卡模板 {card} 不完整') from exc
    slots = [s for s in engine.findall('MODULE/SLOT')
             if s.findtext('MODULE/PORT/TYPE') not in (None, 'eBluetooth')]
    if len(slots) != 1 or slots[0].findtext('TYPE') != replacement.findtext('TYPE'):
        raise ValueError(f'wireless: {model} 的单网卡槽与 {card} 不匹配')
    slot = slots[0]
    old, new = one(slot, 'MODULE/PORT'), one(replacement, 'MODULE/PORT')
    if (replacement.findtext('MODULE/TYPE') != slot.findtext('TYPE') or
            replacement.findtext('MODULE/MODEL') != card or not new.findtext('TYPE', '').startswith('eHostWireless')):
        raise ValueError(f'wireless: 模板 {card} 缺少无线端口')
    # 保留 Lab.add_device 新分配的唯一硬件身份，去掉供体 IP、租约与 IPv6 状态。
    for tag in ('MACADDRESS', 'BIA'):
        one(new, tag).text = one(old, tag).text
    for tag in ('IP', 'SUBNET', 'PORT_GATEWAY', 'PORT_DNS', 'IPV6_LINK_LOCAL',
                'IPV6_DEFAULT_LINK_LOCAL', 'IPV6_PORT_GATEWAY', 'IPV6_PORT_DNS', 'DHCP_SERVER_IP'):
        node = one(new, tag, optional=True)
        if node is not None:
            node.text = ''
    for tag in ('IPV6_ENABLED', 'IPV6_ADDRESS_AUTOCONFIG', 'IPV6_PORT_DHCP_ENABLED'):
        one(new, tag).text = 'false'
    one(new, 'IPV6_ADDRESSES').clear()
    slot[:] = list(replacement)


def apply(lab, engine, device):
    model, ssid = device['model'], device['wireless']['ssid']
    router = model == catalog.WRT
    common = one(engine, ('WIRELESS_SERVER' if router else 'WIRELESS_CLIENT') + '/WIRELESS_COMMON')
    for tag, value in (('SSID', ssid), ('AUTHEN_TYPE', '0'), ('ENCRYPT_TYPE', '0')):
        one(common, tag).text = value
    for process in common.findall('WEP_PROCESS'):
        common.remove(process)
    if router:
        # 旧 WRT 模板缺广播开关，采用 wireless.pppoe.pkt 的开放网络设置。
        server = one(engine, 'WIRELESS_SERVER')
        for tag, value in (('SSID_BROADCAST_ENABLED', '1'), ('MAC_FILTER_ENABLED', '0')):
            node = one(server, tag, optional=True)
            if node is None:
                node = ET.SubElement(server, tag)
            node.text = value
        return
    _install(lab, engine, model)
    dynamic = device.get('ip') == 'dhcp'
    static = ip.IPv4Interface(device['ip']) if device.get('ip') and not dynamic else None
    mapping = one(engine, 'DHCP_CLIENT/PORT_DATA_MAP')
    mapping.clear()
    if dynamic:
        ET.SubElement(ET.SubElement(mapping, 'PORT_DATA_ENTRY'), 'PORT').text = 'Wireless0'
    for path in (_CURRENT, _SAVED):
        profile = one(engine, path)
        for tag, value in {'SSID': ssid, 'AUTHEN_TYPE': '0', 'ENCRYPT_TYPE': '0',
                           'WEP_KEY': '', 'WPA_EAP_USERID': '', 'WPA_EAP_PASSWORD': '',
                           'DHCP_ENABLED': '1' if dynamic else '0',
                           'IP_ADDRESS': str(static.ip) if static else '',
                           'SUBNET_MASK': str(static.netmask) if static else '',
                           'DEFAULT_GATEWAY': device.get('gateway', ''),
                           'DNS': device.get('dns', '')}.items():
            one(profile, tag).text = value
        v6 = one(profile, 'DHCPV6_ENABLED', optional=True)
        if v6 is not None:
            v6.text = '0'


def read(engine, model):
    if model == catalog.WRT:
        server = one(engine, 'WIRELESS_SERVER')
        if (server.findtext('SSID_BROADCAST_ENABLED', '1') != '1' or
                server.findtext('MAC_FILTER_ENABLED', '0') != '0'):
            raise ValueError('wireless: 隐藏 SSID 或启用 MAC 过滤，需人工核对关联条件')
        nodes = [one(server, 'WIRELESS_COMMON')]
    else:
        if model not in _CARDS or _CARDS[model] not in [m.text for m in engine.findall('MODULE/SLOT/MODULE/MODEL')]:
            raise ValueError('wireless: 无线网卡与支持的终端模板不匹配，需人工核对')
        current = one(engine, _CURRENT)
        saved = [p for p in engine.findall(_SAVED) if p.findtext('NAME') == current.findtext('NAME')]
        if len(saved) != 1:
            raise ValueError('wireless: 当前配置文件缺失或重名，需人工核对')
        for tag in ('DHCP_ENABLED', 'IP_ADDRESS', 'SUBNET_MASK', 'DEFAULT_GATEWAY', 'DNS'):
            if current.findtext(tag) != saved[0].findtext(tag):
                raise ValueError(f'wireless: 当前与已存配置文件的 {tag} 不一致')
        nodes = [one(engine, 'WIRELESS_CLIENT/WIRELESS_COMMON'), current, saved[0]]
    ssid = nodes[0].findtext('SSID')
    if not ssid or any(p.findtext('SSID') != ssid for p in nodes):
        raise ValueError('wireless.ssid: SSID 为空或与当前、已存配置文件不一致')
    if any(p.findtext(t) != '0' for p in nodes for t in ('AUTHEN_TYPE', 'ENCRYPT_TYPE')):
        raise ValueError('wireless: 非开放认证或加密字段不一致，需在 PT 中人工核对')
    return {'ssid': ssid}
