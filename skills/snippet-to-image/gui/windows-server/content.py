"""Translate a local Windows Server display snapshot into the requested console only."""
import json
from ipaddress import IPv4Network

from scripts.apps.windows import _choices, _rows, event_rows, folder_properties, network_adapters, select_row
from scripts.content.cluster import record, unique
from scripts.content.scene import strings


PANELS = {'dashboard': ('overview', 'events'), 'dns': ('forward', 'reverse'), 'dhcp': ('leases', 'pool', 'options'),
          'iis': ('sites', 'home', 'bindings', 'documents'), 'ipv4': ('properties', 'connections'),
          'sharing': ('sharing', 'security')}
_ROLES = ('ad', 'dns', 'dhcp', 'iis', 'file', 'gpmc')


def _manager(data, node):
    roles, install = data['roles'], data['install']
    _choices(roles, 'roles', _ROLES)
    _choices(install, 'install', _ROLES)
    if set(install) & set(roles):
        raise ValueError('install contains an already installed role')
    focus = node if node is not None else next(iter(install or roles), 'ad')
    if focus not in _ROLES:
        raise ValueError('--node must name a server role')
    keys = ['local', 'all', *(k for k in roles if k != 'gpmc')]
    stats = dict(events=0, services=0, performance=0, bpa=0)
    cards = _rows(data['cards'], 'cards', key='', count=1, **stats)
    by_key = unique(cards, 'key', 'cards')
    if not by_key.keys() <= set(keys):
        raise ValueError('cards.key must be local, all or an installed server role')
    for card, raw in zip(cards, data['cards']):
        for key in stats.keys() - raw.keys():
            card[key] = None
    return dict(roles=roles, install=install, focus=focus,
                cards=[by_key.get(k, dict(key=k, count=1, **dict.fromkeys(stats))) for k in keys])


def _dns(data, panel, node):
    key = 'dns' if panel == 'forward' else 'reverse'
    zone = record(data[key], key, zone=data['domain'] if panel == 'forward' else '', records=[])
    if not zone['zone'].strip():
        raise ValueError(f'{key}.zone is required')
    records = _rows(zone['records'], key + '.records', name='@', type='A', data='', timestamp='')
    return dict(zone=zone['zone'], records=records, selected=select_row(records, node))


def _dhcp(data, panel, node):
    dhcp = record(data['dhcp'], 'dhcp', scope={}, leases=[], exclusions=[], options=[])
    scope = record(dhcp['scope'], 'dhcp.scope', name='', network='', start='', end='', mask='',
                   router='', dns='', active=True)
    if not scope['network'] and scope['start'] and scope['mask']:
        network = IPv4Network((scope['start'], scope['mask']), strict=False)
        scope['network'] = str(network.network_address)
    leases = _rows(dhcp['leases'], 'leases', ip='', name='', expires='', type='DHCP', mac='', description='')
    exclusions = _rows(dhcp['exclusions'], 'exclusions', start='', end='')
    options = _rows(dhcp['options'], 'options', code='', name='', value='')
    rows, key = {'leases': (leases, 'ip'), 'options': (options, 'code'),
                 'pool': ([scope, *exclusions], 'start')}[panel]
    return dict(scope=scope, leases=leases, exclusions=exclusions, options=options,
                selected=select_row(rows, node, key))


def _directory(data, view, node):
    directory = record(data['directory'], 'directory', ou='', ous=[], objects=[], policies=[])
    ou, ous = directory['ou'], directory['ous']
    strings(ous, 'directory.ous')
    if ou and ou not in ous:
        ous.append(ou)
    objects = _rows(directory['objects'], 'objects', name='', kind='user', description='', disabled=False)
    if any(obj['kind'] not in ('user', 'group', 'computer', 'ou') for obj in objects):
        raise ValueError('objects.kind must be user, group, computer or ou')
    policies = _rows(directory['policies'], 'policies', name='', order=0, enabled=True, enforced=False,
                     status='', filter='')
    for i, (policy, raw) in enumerate(zip(policies, directory['policies']), 1):
        if 'order' not in raw:
            policy['order'] = i
        elif not policy['order']:
            raise ValueError('policies.order starts at 1')
    unique(policies, 'order', 'policies')
    policies.sort(key=lambda r: r['order'])
    return dict(ou=ou, ous=ous, objects=objects, policies=policies,
                selected=select_row(objects if view == 'ad' else policies, node))


def _iis(data, panel, node):
    sites = _rows(data['sites'], 'sites', name='', id=0, state='', path='', bindings=[], documents=[])
    unique(sites, 'name', 'sites')
    for i, (site, raw) in enumerate(zip(sites, data['sites']), 1):
        if 'id' not in raw:
            site['id'] = i
        if not site['id']:
            raise ValueError('sites.id must be positive')
        site['bindings'] = _rows(site['bindings'], 'bindings', protocol='http', ip='*', port=80, host='')
        for binding in site['bindings']:
            if not 1 <= binding['port'] <= 65535:
                raise ValueError('bindings.port must be between 1 and 65535')
        site['documents'] = _rows(site['documents'], 'documents', name='', inherited=True)
    unique(sites, 'id', 'sites')
    if panel != 'sites' and not sites:
        raise ValueError(f'{panel} requires at least one site')
    return dict(sites=sites, selected=select_row(sites, node, first=panel != 'sites'))


def snapshot(raw, view, panel=None, node=None):
    if view == 'dashboard' and panel == 'events':
        return dict(panel=panel, events=event_rows(raw))
    try:
        source = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f'Windows Server requires snapshot JSON: {exc}') from None
    data = record(source, 'windows-server', server='', domain='', ip='', roles=[], install=[], cards=[],
                  dns={}, reverse={}, dhcp={}, directory={}, sites=[], adapters=[], folder={})
    if view in PANELS and panel is None:
        panel = PANELS[view][0]
    if view in ('roles', 'dashboard'):
        content = _manager(data, node)
    elif view in ('ad', 'gpo'):
        content = _directory(data, view, node)
    elif view in ('dns', 'dhcp', 'iis'):
        content = {'dns': _dns, 'dhcp': _dhcp, 'iis': _iis}[view](data, panel, node)
    elif view == 'ipv4':
        content = network_adapters(data, node)
    else:
        content = folder_properties(data, node)
    host, domain = data['server'], data['domain']
    return dict(server=host, domain=domain, ip=data['ip'], fqdn='.'.join(filter(None, (host, domain))),
                panel=panel, **content)
