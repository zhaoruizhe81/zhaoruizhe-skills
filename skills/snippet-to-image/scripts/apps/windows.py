"""Shared Windows event log, network and folder display data."""
from ipaddress import IPv4Address

from scripts.grid_data import parse_grid
from scripts.content.cluster import record, unique
from scripts.content.scene import strings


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


def inherit_selection(inherited, defaults, item):
    if 'view' in item and item.get('view') != defaults.get('view'):
        inherited.pop('panel', None)
        inherited.pop('node', None)
    if 'input' in item or 'text' in item or item.get('panel', defaults.get('panel')) != defaults.get('panel'):
        inherited.pop('node', None)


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
