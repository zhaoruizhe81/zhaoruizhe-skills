"""Read just the visible portion of a Windows client snapshot or exported event log."""
import json
import math
import re
from ipaddress import IPv4Address, IPv6Address

from scripts.content.cluster import record, unique
from scripts.content.scene import strings
from scripts.apps.windows import event_rows, folder_properties, network_adapters, select_row


PANELS = {
    'desktop': ('desktop', 'start'), 'explorer': ('files', 'pc', 'map'),
    'domain': ('name', 'join', 'welcome'), 'ipv4': ('details', 'connections', 'status', 'properties'),
    'sharing': ('sharing', 'security'), 'terminal': ('cmd', 'powershell'), 'control': ('category', 'icons'),
    'settings': ('about', 'network'), 'devices': ('tree', 'properties'), 'services': ('extended', 'standard'),
    'tasks': ('processes', 'performance', 'startup'),
}
_ICONS = ('pc', 'bin', 'folder', 'network', 'edge', 'settings', 'terminal', 'store', 'explorer', 'document',
          'photos', 'mail', 'calendar', 'word', 'excel', 'calculator', 'browser', 'notepad')
_FILES = ('folder', 'document', 'word', 'excel', 'pdf', 'image', 'text', 'zip')
_SYSTEM = dict(processor='', ram='', architecture='', edition='', release='', build='', installed='',
               deviceId='', productId='')
_DEFAULTS = dict(computer='', domain='', workgroup='', description='', member=False, user='', date='', time='',
                 shortcuts=[], pinned=[], path='', files=[], drives=[], mapping={}, adapters=[], folder={},
                 system={}, browser={}, screen='', devices=[], disks=[], services=[], key='', values=[],
                 events=[], log='', policyPath='', policies=[], processes=[], stats={}, startup=[])


def _number(value, label, maximum=2**53-1):
    if type(value) not in (float, int) or not 0 <= value <= maximum or not math.isfinite(value):
        raise ValueError(f'{label} must be a number between 0 and {maximum}')
    return value


def _row(raw, label, **defaults):
    # Keep display counters integral. Capacities and utilization also accept fractional readings.
    numbers = {k for k, v in defaults.items() if type(v) is float}
    if isinstance(raw, dict):
        for key in numbers & raw.keys():
            defaults[key] = _number(raw[key], f'{label}.{key}')
    return record(raw, label, **defaults)


def _rows(source, key, /, *, choices=None, **defaults):
    if len(source[key]) > 500:
        raise ValueError(f'{key}: select at most 500 rows per screenshot')
    result = []
    for i, raw in enumerate(source[key]):
        label = f'{key}[{i}]'
        row = _row(raw, label, **defaults)
        for field, allowed in (choices or {}).items():
            if row[field] not in allowed:
                raise ValueError(f'{label}.{field} must be one of {", ".join(allowed)}')
        result.append(row)
    return result


def _letter(value):
    if not re.fullmatch('[A-Za-z]:', value):
        raise ValueError(f'expected a drive letter such as C:, got {value!r}')
    return value.upper()


def _capacity(volume):
    if not volume['size'] or volume['free'] > volume['size']:
        raise ValueError('volume requires positive size and free space no larger than size')


def _explorer(data, panel, node):
    if panel == 'map':
        mapping = record(data['mapping'], 'mapping', letter='Z:', path='', reconnect=True, other=False)
        mapping['letter'] = _letter(mapping['letter'])
        return dict(mapping=mapping)
    if panel == 'pc':
        drives = _rows(data, 'drives', name='', letter='', size=0.0, free=0.0, path='')
        for drive in drives:
            drive['letter'] = _letter(drive['letter'])
            _capacity(drive)
        unique(drives, 'letter', 'drives')
        return dict(drives=drives, selected=select_row(drives, node, 'letter'))
    files = _rows(data, 'files', name='', modified='', type='', size='', kind='document', choices={'kind': _FILES})
    return dict(path=data['path'], files=files, selected=select_row(files, node))


def _disks(data, node):
    disks = _rows(data, 'disks', number=0, size=0.0, style='GPT', online=True, partitions=[],
                  choices={'style': ('GPT', 'MBR')})
    unique(disks, 'number', 'disks')
    letters, total = [], 0
    for disk in disks:
        total += len(disk['partitions'])
        if total > 500:
            raise ValueError('select at most 500 partitions')
        parts = _rows(disk, 'partitions', name='', letter='', size=0.0, free=0.0, fs='', status='', kind='primary',
                      choices={'kind': ('primary', 'recovery', 'efi', 'unallocated')})
        if not disk['size'] or sum(part['size'] for part in parts) > disk['size'] + 1e-6:
            raise ValueError('disk size must be positive and cover its partitions')
        for part in parts:
            _capacity(part)
            if part['letter']:
                if part['kind'] == 'unallocated':
                    raise ValueError('unallocated space cannot have a drive letter')
                part['letter'] = _letter(part['letter'])
                letters.append(part)
        disk['partitions'] = parts
    unique(letters, 'letter', 'partitions')
    return dict(disks=disks, selected=select_row(letters, node, 'letter'))


def _admin(data, view, panel, node):
    if view == 'disks':
        return _disks(data, node)
    if view == 'devices':
        rows = _rows(data, 'devices', category='', name='', status='ok', description='', manufacturer='', location='',
                     choices={'status': ('ok', 'warning', 'disabled')})
        if not rows and panel == 'properties':
            raise ValueError('device properties require at least one device')
        return dict(devices=rows, selected=select_row(rows, node, first=True))
    if view == 'services':
        rows = _rows(data, 'services', name='', description='', state='stopped', startup='manual', account='',
                     choices={'state': ('running', 'stopped', 'paused'),
                              'startup': ('auto', 'manual', 'disabled', 'delayed')})
        return dict(services=rows, selected=select_row(rows, node, first=True))
    if view == 'registry':
        rows = _rows(data, 'values', name='', type='REG_SZ', data='')
        return dict(key=data['key'], values=rows, selected=select_row(rows, node))
    rows = _rows(data, 'policies', name='', state='unset', description='', comment='',
                 choices={'state': ('enabled', 'disabled', 'unset')})
    return dict(policyPath=data['policyPath'], policies=rows, selected=select_row(rows, node, first=True))


def _tasks(data, panel, node):
    if panel == 'startup':
        rows = _rows(data, 'startup', name='', publisher='', enabled=False, impact='')
        for row, raw in zip(rows, data['startup']):
            row['enabled'] = raw.get('enabled')
        return dict(startup=rows, selected=select_row(rows, node))
    stats = _row(data['stats'], 'stats', cpu=0.0, memory=0.0, disk=0.0, network=0.0, speed='', uptime='',
                 processes=0, threads=0, handles=0, history=[])
    for key in ('cpu', 'memory', 'disk', 'network'):
        _number(stats[key], 'stats.' + key, 100)
    if len(stats['history']) > 60:
        raise ValueError('stats.history takes at most 60 one-second samples')
    for value in stats['history']:
        _number(value, 'stats.history', 100)
    # Absent readings must remain distinguishable from a measured zero.
    for key in {'cpu', 'memory', 'disk', 'network', 'processes', 'threads', 'handles'} - data['stats'].keys():
        stats[key] = None
    if panel == 'performance':
        return dict(stats=stats, system=record(data['system'], 'system', **_SYSTEM))
    rows = _rows(data, 'processes', name='', kind='app', cpu=0.0, memory=0.0, disk=0.0, network=0.0,
                 status='', choices={'kind': ('app', 'background', 'system')})
    for row, raw in zip(rows, data['processes']):
        _number(row['cpu'], 'processes.cpu', 100)
        for key in {'cpu', 'memory', 'disk', 'network'} - raw.keys():
            row[key] = None
    return dict(stats=stats, processes=rows, selected=select_row(rows, node))


def _network(data, node, panel):
    result = network_adapters(data, node, mac='', speed='', dhcp='', obtained='', expires='', ipv6='',
                              ipv6Gateway='', suffix='', duration='', sent='', received='', media='',
                              connectivity='', connectivity6='')
    for adapter, raw in zip(result['adapters'], data['adapters']):
        if panel in ('network', 'details'):
            for key in ('automatic', 'dnsAuto'):
                adapter[key] = raw.get(key)
        if adapter['dhcp']:
            IPv4Address(adapter['dhcp'])
        for key in ('ipv6', 'ipv6Gateway'):
            if adapter[key]:
                IPv6Address(adapter[key])
    return result


def _events(rows, node, log=''):
    if not rows:
        raise ValueError('events requires at least one event')
    fields = ('time', 'id', 'source', 'log', 'level', 'machine', 'message', 'category')
    events = [{k: row.get(k, '') for k in fields} for row in rows]
    selected = select_row(events, node, 'id', first=True)
    current = next(i for i, row in enumerate(events) if row['id'] == selected)
    return dict(events=events, current=current, log=log or events[current]['log'], computer=events[current]['machine'])


def _view(data, view, panel, node):
    if view in ('desktop', 'login'):
        name = _network(data, None, 'details')['adapter']['name'] if data['adapters'] else ''
        return dict(wireless=bool(re.search(r'wlan|wi-?fi|无线', name, re.I)), **{
            key: _rows(data, key, name='', kind='document', choices={'kind': _ICONS})
            for key in (('shortcuts', 'pinned') if view == 'desktop' else ())})
    if view == 'domain':
        if (data['member'] or panel == 'welcome') and not data['domain'].strip():
            raise ValueError('domain name required for a domain member or welcome message')
        return dict(workgroup=data['workgroup'], member=data['member'], description=data['description'])
    if view == 'explorer':
        return _explorer(data, panel, node)
    if view == 'browser':
        page = record(data['browser'], 'browser', url='', title='', brand='', heading='', body='', links=[])
        strings(page['links'], 'browser.links')
        if data['screen'] and any(page[k] for k in ('brand', 'heading', 'body', 'links')):
            raise ValueError('supply screen or browser page content separately')
        return dict(browser=page, screen=data['screen'])
    if view == 'sharing':
        return folder_properties(dict(server=data['computer'], folder=data['folder']), node)
    if view == 'settings' and panel == 'about':
        return dict(system=record(data['system'], 'system', **_SYSTEM))
    if view in ('settings', 'ipv4'):
        return _network(data, node, panel)
    if view == 'tasks':
        return _tasks(data, panel, node)
    if view == 'events':
        rows = _rows(data, 'events', time='', id='', source='', log='', level='', machine=data['computer'],
                     message='', category='')
        return _events(rows, node, data['log'])
    if view == 'control':
        return dict(selected=node or '')
    return _admin(data, view, panel, node)


def snapshot(raw, view, panel=None, node=None):
    if view == 'events' and not raw.lstrip('\ufeff \r\n\t').startswith('{'):
        return dict(panel=None, **_events(event_rows(raw), node))
    try:
        source = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError(f'Windows client requires snapshot JSON: {exc}') from None
    data = record(source, 'windows-client', **_DEFAULTS)
    if view in PANELS and panel is None:
        panel = PANELS[view][0]
    common = {k: data[k] for k in ('computer', 'domain', 'user', 'time', 'date')}
    return dict(common, panel=panel, **_view(data, view, panel, node))
