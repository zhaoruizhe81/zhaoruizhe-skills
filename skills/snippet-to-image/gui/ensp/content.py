"""Read the display subset of an eNSP project. Never open device directories or configurations."""
import ipaddress
import json
import math
import re
import xml.etree.ElementTree as ET

from scripts.content.scene import fields


_MODELS = {
    'router': ('AR', 'NE', 'ROUTER'), 'switch': ('S', 'CE', 'LSW', 'FRSW'),
    'server': ('SERVER',), 'client': ('CLIENT',), 'pc': ('PC', 'LAPTOP', 'MCS'),
    'sta': ('STA', 'CELLPHONE'), 'ac': ('AC',), 'ap': ('AP', 'AD', 'R250D'),
    'cloud': ('CLOUD',), 'firewall': ('USG', 'FW', 'FIREWALL'), 'hub': ('HUB',),
}
_NETWORK = dict(ip='', mask='', gateway='', mac='', dns1='', dns2='', ipv6='', prefix='',
                gatewayv6='', dhcp=False, dhcpv6=False, dns_auto=False)
_MAX_DEVICES = 256
_MAX_LINKS = 512


def _name(value, key):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 128:
        raise ValueError(f'eNSP {key} requires a short, nonempty name')
    return value


def _entries(data, key, limit):
    items = data.get(key, [])
    if not isinstance(items, list) or len(items) > limit or not all(isinstance(i, dict) for i in items):
        raise ValueError(f'eNSP {key} requires an array of at most {limit} objects')
    return items


def _position(item, key, fallback=None):
    pos = item.get('pos', [item.get('x'), item.get('y')] if 'x' in item or 'y' in item else fallback)
    if not isinstance(pos, list) or len(pos) != 2 or any(
            type(v) not in (int, float) or not -100000 <= v <= 100000 for v in pos):
        raise ValueError(f'eNSP {key} expects [x, y] coordinates')
    return pos


def _kind(item, model):
    if 'kind' in item:
        kind = _name(item['kind'], 'kind')
        if kind not in _MODELS:
            raise ValueError(f'eNSP unknown device kind {kind}')
        return kind
    # Match Server and STA before the S-series switch prefix.
    for kind, prefixes in _MODELS.items():
        if kind != 'switch' and model.upper().startswith(prefixes):
            return kind
    if model.upper().startswith(_MODELS['switch']):
        return 'switch'
    raise ValueError(f'eNSP unknown model {model}, specify a device kind in JSON')


def _port(dev, index):
    if index is None:
        return ''
    if not re.fullmatch(r'[0-9]{1,6}', index):
        raise ValueError('eNSP invalid interface index')
    model = dev.get('model', '').upper()
    remaining = int(index)
    # A flat index spans all interface groups. AR2220 splits GE into two
    # consecutive groups, whereas S3700 restarts numbering after Ethernet.
    first = int(model.startswith(('S', 'AC', 'AP', 'AD', 'R250D', 'PC', 'LAPTOP', 'HUB')))
    counts = {}
    for group in dev.iter('interface'):
        if not re.fullmatch(r'[0-9]{1,5}', group.get('count', '')):
            raise ValueError('eNSP invalid interface count')
        count = int(group.get('count'))
        prefix = group.get('interfacename') or group.get('sztype', '')
        if model in ('PC', 'SERVER'):
            prefix = 'Ethernet'
        if remaining < count:
            # The AR201 has a separate one-port Ethernet group numbered from zero.
            start = 0 if model == 'AR201' and prefix == 'Ethernet' and count == 1 else counts.get(prefix, 0)
            return f'{prefix}0/0/{first + start + remaining}' if prefix else ''
        counts[prefix] = counts.get(prefix, 0) + count
        remaining -= count
    # Some saved projects omit the board definitions. Do not infer an interface.
    return ''


def _settings(dev):
    options = dict(re.findall(r'(?:^|\s)-([a-z0-9_]+)\s+([^-\s]\S*)', dev.get('settings', '')))
    prefix = 'simsta_' if dev.get('model', '').upper() == 'STA' else 'simpc_'
    network = {}
    for key, default in _NETWORK.items():
        if type(default) is bool:
            network[key] = options.get(f'{prefix}{key}_state') == '1'
        elif prefix + key in options:
            network[key] = options[prefix + key]
    if prefix == 'simsta_' and 'simsta_dhcp_state' not in options:
        network['dhcp'] = network.get('ip') in (None, '0.0.0.0')
    for key, option in dict(mac='eth', ip='ipaddr', mask='ipmask', gateway='gateway', dns1='ipv4dns',
                            ipv6='ipv6addr', gatewayv6='ipv6gateway', prefix='prefixlen').items():
        if option in options:
            network[key] = options[option]
    network.setdefault('mac', dev.get('system_mac', ''))
    return network


def _xml(raw):
    if '<!DOCTYPE' in raw or '<!ENTITY' in raw or '\x00' in raw:
        raise ValueError('eNSP topology must be plain XML without a DTD or entities')
    try:
        # eNSP declares UNICODE even when saving UTF-8. Input is already decoded.
        root = ET.fromstring(re.sub(r'^<\?xml\s+[^?]*\?>', '', raw, count=1))
    except ET.ParseError as exc:
        raise ValueError(f'eNSP invalid topology XML: {exc}') from None
    if root.tag != 'topo' or root.find('devices') is None:
        raise ValueError('eNSP expected a .topo project with devices')
    devices, links, ids = [], [], {}
    for dev in root.iterfind('devices/dev'):
        if len(devices) >= _MAX_DEVICES:
            raise ValueError(f'eNSP topology supports at most {_MAX_DEVICES} devices')
        uid = _name(dev.get('id'), 'device ID')
        if uid in ids:
            raise ValueError(f'eNSP duplicate device ID {uid}')
        ids[uid] = dev
        try:
            pos = [float(dev.get(key, '')) for key in ('cx', 'cy')]
        except ValueError:
            raise ValueError('eNSP expected cx and cy coordinates') from None
        devices.append(dict(name=dev.get('name'), model=dev.get('model'), pos=pos, network=_settings(dev)))
    for line in root.iterfind('lines/line'):
        a, b = (ids.get(line.get(k)) for k in ('srcDeviceID', 'destDeviceID'))
        if a is None or b is None:
            raise ValueError('eNSP link references an unknown device ID')
        for pair in line.findall('interfacePair') or [line]:
            if len(links) >= _MAX_LINKS:
                raise ValueError(f'eNSP topology supports at most {_MAX_LINKS} links')
            links.append(dict(a=a.get('name'), b=b.get('name'), media=pair.get('lineName', 'Copper'),
                              a_port=_port(a, pair.get('srcIndex')), b_port=_port(b, pair.get('tarIndex'))))
    return dict(devices=devices, links=links)


def snapshot(raw):
    raw = raw.lstrip('\ufeff \n\t\r')
    if raw.startswith('<'):
        return _xml(raw)
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f'eNSP requires a .topo file or JSON object: {exc}') from None
    if not isinstance(data, dict):
        raise ValueError('eNSP requires a JSON object')
    return data


def _devices(data):
    if 'devices' not in data:
        raise ValueError('eNSP expected devices in project')
    devices = _entries(data, 'devices', _MAX_DEVICES)
    columns = max(1, math.ceil(math.sqrt(len(devices) * 1.4)))
    by_name = {}
    for i, item in enumerate(devices):
        name = _name(item.get('name'), 'device')
        if name in by_name:
            raise ValueError(f'eNSP duplicate device {name}')
        model = _name(item.get('model', item.get('kind')), 'model')
        x, y = _position(item, name, [i % columns * 190, i // columns * 140])
        by_name[name] = dict(name=name, model=model, kind=_kind(item, model), x=x, y=y)
    return by_name


def _port_name(value):
    if value == '':
        return ''
    return _name(value, 'port').replace('GigabitEthernet', 'GE')


def topology(data, req):
    devices = _devices(data)
    selected = req.node if req.node is not None else data.get('selected')
    if selected is not None and _name(selected, 'selected') not in devices:
        raise ValueError(f'eNSP unknown device {selected}')
    palette = req.icon_color or data.get('palette', 'blue')
    show = data.get('show_ports', False)
    if palette not in ('orange', 'blue') or type(show) is not bool:
        raise ValueError('eNSP expected blue or orange palette and boolean show_ports')
    links, labels = [], []
    for item in _entries(data, 'links', _MAX_LINKS):
        a, b = (_name(item.get(key), f'link.{key}') for key in ('a', 'b'))
        if a not in devices or b not in devices or a == b:
            raise ValueError(f'eNSP invalid link endpoints {a} and {b}')
        status = item.get('status', 'unknown')
        if status not in ('up', 'down', 'unknown'):
            raise ValueError('eNSP link status requires up, down or unknown')
        links.append(dict(source=a, target=b, status=status, medium=_name(item.get('media', 'Copper'), 'media'),
                          sourcePort=_port_name(item.get('a_port', '')), targetPort=_port_name(item.get('b_port', ''))))
    for item in _entries(data, 'labels', 256):
        x, y = _position(item, 'label')
        labels.append(dict(x=x, y=y, text=_name(item.get('text'), 'label')))
    return dict(devices=list(devices.values()), links=links, labels=labels, palette=palette,
                selected=selected, showPorts=req.show_ports if req.origin('show_ports') else show)


def _terminal(item):
    if 'network' in item:
        return item['network']
    terminal = item.get('terminal', {})
    if not isinstance(terminal, dict):
        raise ValueError('eNSP terminal requires an object')
    values = {k: v for k, v in terminal.items() if v is not None}
    network = {k: values[k] for k in _NETWORK if k in values}
    network.setdefault('dhcp', not values.get('ip'))
    network['dns1'] = values.get('dns', network.get('dns1', ''))
    network['gatewayv6'] = values.get('ipv6_gateway', network.get('gatewayv6', ''))
    for key, parse in [('ip', ipaddress.IPv4Interface), ('ipv6', ipaddress.IPv6Interface)]:
        value = network.get(key)
        if isinstance(value, str) and '/' in value:
            address = parse(value)
            network[key] = str(address.ip)
            if key == 'ip':
                network['mask'] = str(address.netmask)
            else:
                network['prefix'] = str(address.network.prefixlen)
    return network


def pc_config(data, node):
    if 'devices' in data:
        devices = _devices(data)
        candidates = [name for name, dev in devices.items() if dev['kind'] in ('pc', 'sta', 'client', 'server')]
        if node is None and len(candidates) == 1:
            node = candidates[0]
        if node not in candidates:
            raise ValueError('eNSP config requires --node identifying one terminal in the project')
        item = next(item for item in data['devices'] if item['name'] == node)
        network = _terminal(item)
    else:
        if node is not None:
            raise ValueError('eNSP --node requires a project with devices')
        node = _name(data.get('device', 'PC1'), 'device')
        network = data.get('network', {k: v for k, v in data.items() if k != 'device'})
    return dict(device=node, network=fields(network, 'eNSP network', **_NETWORK))
