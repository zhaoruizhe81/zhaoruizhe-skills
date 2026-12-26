"""模板、真实样本和上机证据分开记录。插槽以真实模板的绝对索引为准。"""
from __future__ import annotations

from functools import lru_cache
import re
import xml.etree.ElementTree as ET

from pkt_core import Lab, decode_bytes, encode_bytes
from pkt_topology import parse_devices, parse_port_table, PORT_TYPE_PREFIX

TARGETS = {"8.2.0": "8.2.0.0162", "9.0.1": "9.0.1.0858"}
HOSTS = {"PC-PT", "Laptop-PT", "Server-PT"}
WRT = "Linksys-WRT300N"
SUPPORTED = HOSTS | {WRT, "2811", "1841", "1941", "2901", "2911", "2950-24",
                     "2950T-24", "2960-24TT", "3560-24PS", "3650-24PS"}
CARDS = {"2811": ("WIC-1ENET", "WIC-2T", "HWIC-2T"),
         "1841": ("WIC-1ENET", "WIC-2T", "HWIC-2T"),
         **{m: ("HWIC-2T",) for m in ("1941", "2901", "2911")}}
NATIVE = {"2811": "8200.pkt (9.0.0)", "2960-24TT": "8200.pkt (9.0.0)",
          "PC-PT": "dhcp_apipa.pkt (6.1.0)", "Server-PT": "HTTPS.pkt (5.2.0)",
          WRT: "wireless.pppoe.pkt (7.1.0)", "1841": "eigrp_neighbor_hdlc.pkt (6.1.0)",
          "2950-24": "dhcp_apipa.pkt (6.1.0)", "2950T-24": "Hsrp_Simple_Ping_With_Same_Priority.pkt (6.0.0)",
          "3560-24PS": "voip_remote.pkt (5.3.0)", "3650-24PS": "HotSwappablePower.pkt (7.1.0)",
          **{m: "cable_test.pkt (5.4.0)" for m in ("1941", "2901", "2911")}}
HARDWARE = {"2811": "basic-lan / serial / campus / wan", "2950-24": "basic-lan / campus / services",
            "1841": "serial", "PC-PT": "basic-lan / serial / wireless", "Server-PT": "campus / wan / services",
            WRT: "wireless", "Laptop-PT": "wireless"}
PREFIX = {x.lower(): x for x in ("Ethernet", "FastEthernet", "GigabitEthernet",
                                  "TenGigabitEthernet", "Serial")}


def require_target(target):
    if not isinstance(target, str) or target not in TARGETS:
        raise ValueError(f"target: {target!r}，可选 {', '.join(TARGETS)}")


@lru_cache(maxsize=1)
def _templates():
    lab = Lab()
    return lab.models, lab.modules


def new_lab(target):
    require_target(target)
    models, modules = _templates()
    lab = Lab(models=models, modules=modules)
    lab.drop_initial()
    lab.base.find('VERSION').text = TARGETS[target]
    # 不把种子工程历史命令和注释带给新工程。
    for path in ('COMMAND_LOGS', 'PHYSICALWORKSPACE/NOTES'):
        element = lab.base.find(path)
        if element is not None:
            element.clear()
    return lab


def _slots(element):
    return [n.findtext('MODULE/MODEL') for n in element.iter('SLOT')
            if n.findtext('TYPE') == 'eInterfaceCard']


def install(lab, ref, modules):
    for m in modules:
        lab.install_module(ref, m['model'], slot=m['slot'])


def port_names(element, model):
    table = parse_port_table(element)[0]
    if model == WRT:
        return ['Internet', 'Ethernet 1', 'Ethernet 2', 'Ethernet 3', 'Ethernet 4']
    if model in HOSTS:
        names = []
        for p in parse_devices(element)[0]['ports']:
            kind = PORT_TYPE_PREFIX.get(p['type'])
            if kind:
                names.append(PREFIX[kind] + '0')
            elif 'Wireless' in p['type']:
                names.append('Wireless0')
        return names
    return [re.sub(r'^[a-z]+', lambda m: PREFIX.get(m[0], m[0]), n) for n in table['ports']]


@lru_cache(maxsize=128)
def _probe(model, target, cards):
    lab = new_lab(target)
    if model not in lab.models:
        raise ValueError(f"model: 缺少模板 {model!r}")
    ref = lab.add_device(model, 'Probe')
    node = lab.devs[-1]
    for slot, card in cards:
        if card not in CARDS.get(model, ()):
            raise ValueError(f"modules: {model} 未支持 {card}，可选 {CARDS.get(model, ())}")
        lab.install_module(ref, card, slot=slot)
    return node.findtext('ENGINE/TYPE'), tuple(port_names(node, model)), tuple(_slots(node))


def capabilities(model, target, modules=()):
    require_target(target)
    cards = []
    for m in modules:
        if (not isinstance(m, dict) or set(m) != {'model', 'slot'} or type(m['slot']) is not int
                or not isinstance(m['model'], str)):
            raise ValueError('modules: 需要 {model, slot}，slot 是从 0 开始的整数')
        cards.append((m['slot'], m['model']))
    kind, ports, slots = _probe(model, target, tuple(cards))
    return {'model': model, 'kind': kind, 'ports': list(ports), 'target': target,
            'slots': [{'slot': i, 'installed': card,
                       'options': list(CARDS.get(model, ())) if not card else []}
                      for i, card in enumerate(slots)]}


def probe(model, target, modules=()):
    data = capabilities(model, target, modules)
    lab = new_lab(target)
    ref = lab.add_device(model, 'Probe')
    install(lab, ref, modules)
    packed = encode_bytes(ET.tostring(lab.base, encoding='utf-8'), 'pkt')
    xml = decode_bytes(packed, 'pkt').xml
    node = ET.fromstring(xml).find('NETWORK/DEVICES/DEVICE')
    data['roundtrip'] = (parse_devices(node)[0]['model'] == model and
                         port_names(node, model) == data['ports'] and
                         _slots(node) == [s['installed'] for s in data['slots']])
    return data


def models(target, model=None):
    require_target(target)
    templates, _ = _templates()
    rows = []
    for name in ([model] if model else sorted(templates)):
        if name not in templates:
            raise ValueError(f'model: 缺少模板 {name!r}')
        supported = name in SUPPORTED
        rows.append({'model': name, 'target': target, 'template': True, 'build': supported,
                     'sample': NATIVE.get(name),
                     'roundtrip': probe(name, target)['roundtrip'] if supported else None,
                     'tested_in_pt': HARDWARE.get(name) if target == '8.2.0' else None})
    return rows
