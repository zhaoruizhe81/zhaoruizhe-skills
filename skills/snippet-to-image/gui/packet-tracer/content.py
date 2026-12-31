"""Read Packet Tracer display fields only. Keep native project support optional."""
import ipaddress
import json
import re
import sys
from importlib import import_module
from pathlib import Path

from scripts.core import limits
from scripts.content.scene import fields


_HOSTS = ('pc', 'laptop', 'server')
_KINDS = {
    'wrt': ('WRT', 'LINKSYS', 'WIRELESSROUTER', 'HOMEGATEWAY', 'HOMEROUTER'),
    'multilayer': ('MULTILAYER', '3560', '3650', '3850'),
    'switch': ('SWITCH', '2950', '2960', 'IE-'), 'hub': ('HUB', 'REPEATER'),
    'laptop': ('LAPTOP', 'NOTEBOOK'), 'pc': ('PC', 'GENERICPC'),
    'server': ('SERVER', 'GENERICSERVER'), 'ap': ('ACCESSPOINT', 'AP-', 'LAP-'),
    'firewall': ('ASA', 'FIREWALL', '5505', '5506'), 'cloud': ('CLOUD', 'PT-CLOUD'),
    'phone': ('PHONE', 'IPPHONE', 'SMARTPHONE', '7960', 'TABLET'),
    'router': ('ROUTER', 'ISR', 'CGR', 'PT-ROUTER', 'PT8200', 'IR8', 'IR1', '8', '1', '2', '4'),
}
_NETWORK = dict(interface='FastEthernet0', ip='', mask='', gateway='', dns='', dhcp=False,
                ipv6='', prefix='', linkLocal='', gateway6='', dns6='', automatic=False)


def _compose(module, method, arg):
    # Only the installed package or the known sibling skill can supply the reader.
    sibling = Path.home() / '.config/opencode/skills/packet-compose/scripts'
    added = sibling.is_dir() and str(sibling) not in sys.path
    if added:
        sys.path.append(str(sibling))
    try:
        reader = import_module('pkt_compose.' + module)
        return getattr(reader, method)(arg)
    except ImportError as exc:
        raise ValueError(f'Packet Tracer requires packet-compose for .pkt and unexpanded plans ({exc}). '
                         'Install it or provide JSON with device coordinates') from None
    except (KeyError, TypeError, IndexError, ArithmeticError, RecursionError, ValueError) as exc:
        raise ValueError(f'Packet Tracer {method}: {exc}') from None
    finally:
        if added:
            sys.path.remove(str(sibling))


def read_project(path):
    path = path.expanduser()
    if not path.is_file() or path.stat().st_size > limits.MAX_INPUT_BYTES:
        raise ValueError('Packet Tracer requires a local .pkt of at most 64 MiB')
    return _compose('native', 'read_packet', path)


def _entries(data, key, limit):
    entries = data.get(key, [])
    if not isinstance(entries, list) or len(entries) > limit or not all(isinstance(d, dict) for d in entries):
        raise ValueError(f'Packet Tracer {key} requires an array of at most {limit} objects')
    return entries


def snapshot(raw, view):
    if not raw.strip() and view == 'config':
        return {}
    try:
        data = json.loads(raw.lstrip('\ufeff'))
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'Packet Tracer {view} requires JSON: {exc}') from None
    if not isinstance(data, dict):
        raise ValueError('Packet Tracer requires a JSON object')
    if view in ('topology', 'config', 'setup'):
        devices = _entries(data, 'devices', 256)
        _entries(data, 'links', 512)
        if 'design' in data or (data.get('schema') == 1 and any('x' not in d or 'y' not in d for d in devices)):
            return _compose('plan', 'expand', data)
    return data


def _name(value, key):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 128:
        raise ValueError(f'Packet Tracer {key} requires a short nonempty string')
    return value


def _kind(item):
    model = _name(item.get('model'), 'model')
    for value in (_name(item.get('kind', model), 'kind'), model):
        for kind, prefixes in _KINDS.items():
            if value.lower() == kind or value.upper().replace(' ', '').startswith(prefixes):
                return kind
    raise ValueError(f'Packet Tracer unknown model {model}, specify kind in JSON')


def _devices(data):
    devices = {}
    for device in _entries(data, 'devices', 256):
        key = _name(device.get('id'), 'device ID')
        if ':' in key or key in devices:
            raise ValueError(f'Packet Tracer duplicate or invalid ID {key}')
        _name(device.get('name', key), 'device name')
        devices[key] = device
    if not devices:
        raise ValueError('Packet Tracer requires devices')
    return devices


def _select(devices, node, kinds=None):
    if node is not None:
        _name(node, 'node')
    matches = [k for k, d in devices.items() if (node is None or node == k or node == d.get('name'))
               and (kinds is None or _kind(d) in kinds)]
    if len(matches) != 1:
        raise ValueError('Packet Tracer --node must identify one compatible device by ID or name')
    return matches[0]


def _position(row):
    coords = {k: row.get(k) for k in ('x', 'y')}
    if not all(type(v) in (int, float) and -1000000 <= v <= 1000000 for v in coords.values()):
        raise ValueError('Packet Tracer requires finite x and y coordinates within +/-1000000')
    return coords


def _endpoint(raw, devices):
    key, _, port = _name(raw, 'endpoint').partition(':')
    if key not in devices or not port.strip():
        raise ValueError(f'Packet Tracer expects DEVICE:PORT for an existing device, got {raw}')
    return key, port


def _link(row, devices):
    a, pa = _endpoint(row.get('a'), devices)
    b, pb = _endpoint(row.get('b'), devices)
    if a == b:
        raise ValueError('Packet Tracer requires two distinct devices per link')
    medium = row.get('type')
    if medium == 'eFiber':
        medium = 'fiber'
    if medium is None:
        # packet-compose treats the WRT LAN ports as switch ports, but not its WAN port.
        def switched(key, port):
            return devices[key]['kind'] in ('switch', 'multilayer', 'hub') or port.startswith('Ethernet ')

        if pa.startswith('Serial') and pb.startswith('Serial'):
            medium = 'serial'
        else:
            medium = 'cross' if switched(a, pa) == switched(b, pb) else 'straight'
    if medium not in ('straight', 'cross', 'serial', 'fiber', 'console', 'wireless'):
        raise ValueError(f'Packet Tracer unknown cable type {medium}')
    if not isinstance(row.get('down', False), bool):
        raise ValueError('Packet Tracer down must be boolean')
    status = row.get('status', 'down' if row.get('down') else 'unknown')
    left, right = row.get('a_status', status), row.get('b_status', status)
    if any(value not in ('up', 'down', 'pending', 'unknown') for value in (status, left, right)):
        raise ValueError('Packet Tracer status must be up, down, pending or unknown')
    return dict(source=a, target=b, sourcePort=pa, targetPort=pb, medium=medium,
                sourceStatus=left, targetStatus=right)


def _notes(data):
    for note in _entries(data, 'notes', 256):
        text = note.get('text')
        if not isinstance(text, str) or len(text) > 2048 or text.count('\n') > 32:
            raise ValueError('Packet Tracer note requires text of at most 2048 characters and 33 lines')
        if text.strip():
            yield dict(text=text, **_position(note))


def topology(data, req):
    devices = {key: dict(id=key, name=d.get('name', key), kind=_kind(d), model=d['model'], **_position(d))
               for key, d in _devices(data).items()}
    links = [_link(row, devices) for row in _entries(data, 'links', 512)]
    notes = list(_notes(data))
    pdus = []
    for row in _entries(data, 'pdus', 128):
        pdu = fields(row, 'Packet Tracer PDU', source='', destination='', type='ICMP', status='',
                     color='#6e31aa', time='0.000', periodic=False)
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', pdu['color']):
            raise ValueError('Packet Tracer PDU color must be #RRGGBB')
        pdus.append(pdu)
    selected = _select(devices, req.node) if req.node is not None else None
    show = data.get('show_ports', False) if req.origin('show_ports') is None else req.show_ports
    if not isinstance(show, bool):
        raise ValueError('Packet Tracer show_ports must be boolean')
    return dict(devices=list(devices.values()), links=links, selected=selected, showPorts=show,
                notes=notes, pdus=pdus, time=_name(data.get('time', '00:00:00'), 'time'),
                elapsed=_name(data.get('elapsed', '00:00:00'), 'elapsed'))


def _nic(data, key):
    source = data.get('source', {})
    devices = source.get('devices') if isinstance(source, dict) else None
    meta = devices.get(key) if isinstance(devices, dict) else None
    if not isinstance(meta, dict) or type(meta.get('nic')) is not int:
        return {}
    return next((row for row in _entries(meta, 'ports', 512) if row.get('index') == meta['nic']), {})


def network(data, node):
    if 'devices' in data:
        devices = _devices(data)
        key = _select(devices, node, _HOSTS)
        device = devices[key]
        nic = _nic(data, key)
        net = {k: device[k] for k in _NETWORK if k in device}
        net.setdefault('interface', nic.get('name') or ('Wireless0' if device.get('wireless') else 'FastEthernet0'))
        net.setdefault('linkLocal', nic.get('link_local') or '')
        net.setdefault('dns6', nic.get('dns6') or '')
        net.setdefault('automatic', nic.get('ipv6_auto') in ('true', '1') or nic.get('port_auto6') in ('true', '1'))
        if net.get('ip') == 'dhcp':
            net.update(dhcp=True, ip=nic.get('ip') or '', mask=nic.get('subnet') or '')
    else:
        if node is not None:
            raise ValueError('Packet Tracer --node requires devices')
        net = data.get('network', data)
    net = fields(net, 'Packet Tracer network', **_NETWORK)
    if net['ip'] == 'dhcp':
        net.update(dhcp=True, ip='')
    if '/' in net['ip']:
        value = ipaddress.IPv4Interface(net['ip'])
        net.update(ip=str(value.ip), mask=str(value.netmask))
    if '/' in net['ipv6']:
        value = ipaddress.IPv6Interface(net['ipv6'])
        net.update(ipv6=str(value.ip), prefix=str(value.network.prefixlen))
    return net


def router(data, node):
    if 'devices' in data:
        devices = _devices(data)
        data = devices[_select(devices, node, ('wrt',))]
    elif node is not None:
        raise ValueError('Packet Tracer --node requires devices')
    settings = data.get('wireless', data)
    if not isinstance(settings, dict) or not all(isinstance(settings.get(k), str) for k in ('lan', 'wan')):
        raise ValueError('Packet Tracer setup requires WRT300N lan and wan settings')
    lan = ipaddress.IPv4Interface(settings['lan'])
    wan = None if settings['wan'] == 'dhcp' else ipaddress.IPv4Interface(settings['wan'])
    pool = fields(settings.get('dhcp', {}), 'Packet Tracer dhcp', enabled=False, start='', end='', dns='')
    count = ''
    if pool['start'] or pool['end']:
        start, end = (ipaddress.IPv4Address(pool[k]) for k in ('start', 'end'))
        if start not in lan.network or end not in lan.network or start > end:
            raise ValueError('Packet Tracer DHCP range must be ordered and inside LAN')
        count = str(int(end) - int(start) + 1)
    return dict(lan=str(lan.ip), lanMask=str(lan.netmask), auto=wan is None,
                wan=str(wan.ip) if wan else '', wanMask=str(wan.netmask) if wan else '',
                gateway=str(ipaddress.IPv4Address(settings['gateway'])) if settings.get('gateway') else '',
                dns=str(ipaddress.IPv4Address(settings['dns'])) if settings.get('dns') else '',
                pool=dict(pool, count=count))
