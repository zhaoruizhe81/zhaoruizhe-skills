"""Translate a local Windows Server display snapshot into the requested console only."""
import json
from ipaddress import IPv4Address, IPv4Network

from ..grid_data import parse_grid
from .cluster import record, unique
from .scene import strings


PANELS = {'dashboard': ('overview', 'events'), 'dns': ('forward', 'reverse'), 'dhcp': ('leases', 'pool', 'options'),
          'iis': ('sites', 'home', 'bindings', 'documents'), 'ipv4': ('properties', 'connections'),
          'sharing': ('sharing', 'security')}
_ROLES = ('ad', 'dns', 'dhcp', 'iis', 'file', 'gpmc')
_RIGHTS = ('full', 'modify', 'readExecute', 'list', 'read', 'write', 'special')
_EVENT_FIELDS = {
    'time': ('TimeCreated', 'Date and Time', '日期和时间', '时间'),
    'id': ('Id', 'Event ID', '事件 ID'), 'source': ('ProviderName', 'Source', '来源', '源'),
    'log': ('LogName', 'Log Name', '日志名称', '日志'),
    'level': ('LevelDisplayName', 'Level', '级别'),
    'machine': ('MachineName', 'Computer', 'Server', '计算机', '服务器'),
    'message': ('Message', 'Description', '消息', '描述', '常规'),
    'category': ('TaskDisplayName', 'Task Category', '任务类别'),
}


def event_rows(raw):
    # Windows PowerShell 5.1 may place type metadata before the CSV header.
    raw = raw.removeprefix('\ufeff')
    if raw.startswith('#TYPE '):
        raw = raw.partition('\n')[2]
    headers, rows, _ = parse_grid(raw, sql_nulls=False)
    if not 1 <= len(rows) <= 500:
        raise ValueError('events requires 1 to 500 rows')
    columns = {name.replace(' ', '').casefold(): i for i, name in enumerate(headers)}
    fields = {}
    for key, names in _EVENT_FIELDS.items():
        for name in names:
            index = columns.get(name.replace(' ', '').casefold())
            if index is not None:
                fields[key] = index
                break
    if not {'time', 'id', 'source'} <= fields.keys():
        raise ValueError('events requires TimeCreated, Id and ProviderName columns')
    return [{key: row[i] or '' for key, i in fields.items()} for row in rows]


def _rows(raw, label, **defaults):
    if len(raw) > 500:
        raise ValueError(f'{label}: select at most 500 rows per screenshot')
    return [record(value, f'{label}[{i}]', **defaults) for i, value in enumerate(raw)]


def _choices(values, label, allowed):
    strings(values, label)
    if len(set(values)) != len(values) or not set(values) <= set(allowed):
        raise ValueError(f'{label} requires distinct values from {", ".join(allowed)}')


def select_row(rows, node, key='name', *, first=False):
    if node is None and (not first or not rows):
        return ''
    if node is None:
        return rows[0][key]
    if not node.strip() or sum(r[key] == node for r in rows) != 1:
        raise ValueError(f'--node must select one {key} in this panel: {node!r}')
    return node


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


def network_adapters(data, node, **details):
    adapters = _rows(data['adapters'], 'adapters', name='', network='', description='', ip='', mask='',
                     gateway='', dns='', alternate='', automatic=False, dnsAuto=False, validate=False, **details)
    if not adapters:
        raise ValueError('ipv4 requires adapters')
    by_name = unique(adapters, 'name', 'adapters')
    for adapter in adapters:
        for key in ('ip', 'mask', 'gateway', 'dns', 'alternate'):
            if adapter[key]:
                IPv4Address(adapter[key])
    selected = select_row(adapters, node, first=True)
    return dict(adapter=by_name[selected], adapters=adapters, selected=selected)


def folder_properties(data, node):
    folder = record(data['folder'], 'folder', path='', share='', unc='', shared=False, principals=[])
    if folder['shared'] and not folder['unc'] and folder['share'] and data['server']:
        folder['unc'] = '\\\\' + data['server'] + '\\' + folder['share']
    people = _rows(folder['principals'], 'principals', name='', kind='group', allow=[], deny=[], inherited=False)
    unique(people, 'name', 'principals')
    for person in people:
        if person['kind'] not in ('user', 'group'):
            raise ValueError('principals.kind must be user or group')
        for key in ('allow', 'deny'):
            _choices(person[key], 'principals.' + key, _RIGHTS)
    folder['principals'] = people
    return dict(folder=folder, selected=select_row(people, node, first=True))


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
