"""Read SSMS display snapshots. Database paths, logins and SQL stay inert text."""
import json
import re

from .cluster import record, unique
from .scene import fields, strings


PANELS = {'query': ('editor', 'result', 'messages'), 'data': ('edit', 'select'),
          'database': ('general', 'options'), 'security': ('login', 'user', 'roles', 'membership', 'permissions')}
DIALOGS = ('connect', 'database', 'security', 'backup', 'restore')
_BACKUPS = ('full', 'differential', 'log')
_AUTH = ('windows', 'sql')


class _DecimalText(str):
    """Keep inline result precision without accepting a number as a scene string."""


def _choice(value, key, allowed):
    if value not in allowed:
        raise ValueError(f'{key} must be one of {", ".join(allowed)}')
    return value


def _list(values, key, limit=256):
    if not isinstance(values, list) or len(values) > limit:
        raise ValueError(f'{key} requires a list of at most {limit} items')
    return values


def _names(values, key):
    strings(_list(values, key), key)
    if len(set(values)) != len(values):
        raise ValueError(f'duplicate {key}')
    return values


def _table(raw):
    if isinstance(raw, str):
        raw = {'name': raw}
    table = record(raw, 'table', name='', columns=[], triggers=[], x=0, y=0)
    if ('x' in raw) != ('y' in raw):
        raise ValueError('table requires both x and y or neither')
    if 'x' not in raw:
        table['x'] = table['y'] = None
    elif max(table['x'], table['y']) > 16384:
        raise ValueError('table position exceeds 16384')
    _names(table['triggers'], 'triggers')
    cols = []
    for item in _list(table['columns'], 'columns'):
        col = fields(item, 'column', name='', type='', nullable=False, primary=False, foreign=False,
                     identity=False, seed=1, increment=1, description='', default='')
        if max(abs(col['seed']), abs(col['increment'])) > 2**53 - 1:
            raise ValueError('identity seed and increment must be JS-safe integers')
        if not col['type'].strip():
            raise ValueError('column.type cannot be empty')
        if col['nullable'] and (col['identity'] or col['primary']):
            raise ValueError('primary and identity columns cannot be nullable')
        if col['identity'] and col['increment'] == 0:
            raise ValueError('identity increment cannot be zero')
        cols.append(col)
    if sum(col['identity'] for col in cols) > 1:
        raise ValueError('only one identity column per table')
    unique(cols, 'name', 'column')
    table['columns'] = cols
    return table


def _catalog(data, out, view, node):
    tables = [_table(item) for item in _list(data['tables'], 'tables')]
    by_name = unique(tables, 'name', 'table')
    columns = {t['name']: {f['name']: f for f in t['columns']} for t in tables}
    relations = []
    for link in _list(data['relations'], 'relations', 512):
        r = record(link, 'relation', **{'from': '', 'to': '', 'column': '', 'reference': '', 'name': ''})
        if r['column'] not in columns.get(r['from'], {}) or r['reference'] not in columns.get(r['to'], {}):
            raise ValueError('relation requires existing tables and columns')
        columns[r['from']][r['column']]['foreign'] = True
        relations.append(r)
    out.update(tables=tables, relations=relations)
    possible = set(by_name) | {out['database'], out['connection']}
    for key in ('databases', 'views', 'procedures', 'functions', 'users', 'logins', 'expanded'):
        out[key] = _names(data[key], key)
        if key != 'expanded':
            possible.update(data[key])
    for t in tables:
        possible.update(t['triggers'])
        possible.update(f"{t['name']}.{name}" for name in columns[t['name']])
    if view == 'diagram':
        if not 1 <= len(tables) <= 40 or any(not t['columns'] for t in tables):
            raise ValueError('diagram requires 1–40 tables with columns')
        out['selected'] = node or ''
        if node and node not in by_name:
            raise ValueError('--node must select an existing diagram table')
    elif view in ('designer', 'data'):
        name = node or data['table'] or next(iter(by_name), '')
        if view == 'data' and not by_name:
            out['table'] = _table(name or 'dbo.Table_1')
            return
        if name not in by_name:
            raise ValueError('--node must select an existing table')
        out['selected'] = name
        out['table'] = by_name[name]
        if view == 'designer':
            names = list(columns[name])
            if not names:
                raise ValueError('designer requires table columns')
            column = data['column'] if not data['table'] or name == data['table'] else ''
            if column and column not in names:
                raise ValueError('selected column not found')
            out['selectedColumn'] = names.index(column) if column else 0
    elif view == 'explorer':
        if node and node not in possible:
            raise ValueError('--node must select an existing object')
        out['selected'] = node or out['database']


def _dialog(data, view):
    if view == 'database':
        files = [record(item, 'file', name='', kind='data', filegroup='PRIMARY', size=8,
                        growth='', path='', filename='') for item in _list(data['files'], 'files')]
        unique(files, 'name', 'file')
        for f in files:
            _choice(f['kind'], 'file.kind', ('data', 'log'))
            if f['kind'] == 'log':
                f['filegroup'] = ''
        return dict(files=files, owner=data['owner'], collation=data['collation'],
                    recovery=_choice(data['recovery'], 'recovery', ('full', 'simple', 'bulk')))
    if view == 'security':
        sec = record(data['security'], 'security', name='', user='', login='', schema='dbo',
                     auth='windows', roles=[], membership=[], object='', objectType='', permissions=[])
        _choice(sec['auth'], 'security.auth', _AUTH)
        _names(sec['roles'], 'roles')
        _names(sec['membership'], 'membership')
        kinds = ('view', 'procedure', 'function')
        if not sec['objectType']:
            sec['objectType'] = next((kind for kind in kinds if sec['object'] in data[kind + 's']), 'table')
        _choice(sec['objectType'], 'security.objectType', ('table', *kinds))
        perms = [record(p, 'permission', name='', grant=False, withGrant=False, deny=False)
                 for p in _list(sec['permissions'], 'permissions')]
        unique(perms, 'name', 'permission')
        for perm in perms:
            if (perm['withGrant'] and not perm['grant']) or (perm['deny'] and perm['grant']):
                raise ValueError('inconsistent permission grant and deny')
        sec['permissions'] = perms
        return dict(security=sec)
    if view in ('backup', 'restore'):
        b = record(data['backup'], 'backup', path='', name='', kind='full', copyOnly=False,
                   source=data['database'], destination=data['database'], sets=[])
        b['sets'] = [record(s, 'backup set', name='', kind='full', server='', database='', start='',
                            finish='', size='', selected=False) for s in _list(b['sets'], 'backup sets')]
        for item in (b, *b['sets']):
            _choice(item['kind'], 'backup.kind', _BACKUPS)
        return dict(backup=b, recovery=_choice(data['recovery'], 'recovery', ('full', 'simple', 'bulk')))
    return dict(auth=_choice(data['auth'], 'auth', _AUTH), encrypt=data['encrypt'], trust=data['trust'])


def _plan(raw, data, node, statement):
    from .showplan import parse_showplan, validate_plan

    if raw.lstrip().startswith('<') or not data['plan']:
        plan = parse_showplan(raw, statement)
    else:
        if statement != 1:
            raise ValueError('--query-id selects a statement in a .sqlplan file')
        plan = validate_plan(data['plan'])
    if node is not None:
        stack = [plan['root']]
        while stack:
            op = stack.pop()
            if op['id'] == node:
                break
            stack.extend(op['children'])
        else:
            raise ValueError('--node must select an existing operator id')
    return dict(plan=plan, selected=node or '', queryId=statement)


def snapshot(raw, view, *, panel=None, node=None, connection=None, database=None, tables=None, statement=1,
             catalog=None, suffix=''):
    """Separate a scene from literal SQL, grids, transcripts and ShowPlan XML."""
    raw = raw.removeprefix('\ufeff')
    source = raw.lstrip()
    data = {}
    # A delimited file can start with a bracketed identifier or a literal brace.
    delimited = view in ('result', 'data') and suffix.lower() in ('.csv', '.tsv')
    if source.startswith('{') and not delimited:
        try:
            data = json.loads(source, parse_float=_DecimalText if view in ('query', 'result', 'data') else float)
        except RecursionError:
            raise ValueError('SSMS JSON nesting is too deep') from None
        if view in ('result', 'data') and 'columns' in data and 'rows' in data:
            # The grid decoder preserves numeric spelling such as 92.00.
            data = {'results': [raw]}
        if view == 'plan' and ('root' in data or 'operator' in data):
            data = {}  # Parse the original document with ShowPlan's stricter checks.
    elif view == 'query':
        data = {'sql': raw}
    elif view == 'messages':
        data = {'messages': raw}
    elif view in ('result', 'data'):
        data = {'results': [raw]}
    elif source and not (view == 'plan' and source.startswith('<')):
        raise ValueError(f'SSMS {view} requires a JSON object')
    if catalog is not None:
        if not isinstance(catalog, dict) or catalog.keys() & {'sql', 'results', 'messages', 'elapsed', 'plan'}:
            raise ValueError('--catalog-file requires a JSON database snapshot without query output')
        data = catalog | data
    data = record(data, 'ssms', connection='(local)', database='master', login='', connected=True,
                  serverVersion='', auth='windows', encrypt=False, trust=False, databases=[], tables=[],
                  expanded=[], views=[], procedures=[], functions=[], users=[], logins=[], relations=[],
                  owner='', collation='', recovery='full', files=[], security={}, backup={}, plan={},
                  sql='', results=[], messages='', elapsed='', table='', column='', lineNumbers=False)
    if tables is not None:
        data.update(tables=tables, relations=[])
    data.update(connection=connection or data['connection'], database=database or data['database'])
    if panel is not None:
        _choice(panel, 'panel', PANELS.get(view, ()))
    out = {k: data[k] for k in ('connection', 'database', 'login', 'connected', 'serverVersion')}
    out.update(selected='', panel=panel or PANELS.get(view, (None,))[0])
    if view in DIALOGS:
        out.update(_dialog(data, view))
    else:
        _catalog(data, out, view, node)
        if view == 'plan':
            out.update(_plan(raw, data, node, statement))
        if view in ('query', 'result', 'messages', 'data'):
            out.update(sql=data['sql'], messages=data['messages'], elapsed=data['elapsed'],
                       lineNumbers=data['lineNumbers'], results=_list(data['results'], 'results', 32))
            if delimited:
                out['resultSuffix'] = suffix
    return out


def selection(value, count):
    if value is None:
        return None
    if not re.fullmatch(r'[1-9][0-9]*(?:-[1-9][0-9]*)?', value):
        raise ValueError('--highlight-lines expects FIRST-LAST or one line number')
    indices = list(map(int, value.split('-')))
    if not 1 <= indices[0] <= indices[-1] <= count:
        raise ValueError('--highlight-lines outside the query')
    return [indices[0], indices[-1]]
