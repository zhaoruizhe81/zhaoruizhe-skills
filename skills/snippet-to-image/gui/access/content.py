"""Normalize a saved Access catalog, a single grid or a query without running SQL."""
import json
import re

from scripts.grid_data import parse_grid, selected_cell
from . import access_native
from scripts.content.cluster import record, unique
from scripts.content.scene import strings
from scripts.content.source import read_source_text
from scripts.apps.sql_selection import selection


PANELS = {'explorer': (), 'datasheet': (), 'designer': ('general', 'lookup'),
          'relationships': ('diagram', 'edit'), 'query': ('design', 'sql', 'result', 'parameter'),
          'form': ('view', 'design', 'layout'), 'report': ('preview', 'design', 'layout')}
_GROUPS = {'tables': 'table', 'queries': 'query', 'forms': 'form', 'reports': 'report'}
_SHEET = dict(sort='', descending=False, filtered=False, totals=[])
_FIELD = dict(name='', type='Short Text', key=False, required=False, size='', description='',
              format='', caption='', defaultValue='', validationRule='', validationText='', indexed='',
              mask='', lookupSource='', lookupType='', displayControl='')
_RELATION = {'from': '', 'field': '', 'to': '', 'foreign': '', 'integrity': False,
             'cascadeUpdate': False, 'cascadeDelete': False, 'oneToOne': False}
_COLUMN = {'field': '', 'table': '', 'total': '', 'sort': '', 'criteria': '', 'or': '', 'show': True}


def _objects(data):
    groups, objects = {}, []
    for key, kind in _GROUPS.items():
        rows = data.get(key, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get('name'), str)
                                             for row in rows):
            raise ValueError(f'Access {key} expects an array of named objects')
        groups[kind] = unique(rows, 'name', kind)
        objects.extend(dict(name=name, kind=kind) for name in groups[kind])
    if len(objects) > 512:
        raise ValueError('Access expects at most 512 objects')
    return groups, objects


def _fields(items):
    if not isinstance(items, list) or len(items) > 255:
        raise ValueError('Access expects at most 255 fields')
    fields = [record({'name': item} if isinstance(item, str) else item, 'field', **_FIELD) for item in items]
    unique(fields, 'name', 'field')
    return fields


def _grid(value, suffix='', fields=None):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False)
    headers, rows, numeric = parse_grid(text, suffix, sql_nulls=False)
    if len(headers) > 255 or len(rows) > 2000 or len(headers) * len(rows) > 50000:
        raise ValueError('Access expects an extract up to 255 fields, 2000 rows and 50000 cells')
    if fields and headers != [f['name'] for f in fields]:
        raise ValueError('Access grid columns do not match the table fields')
    fields = fields or _fields(headers)
    return dict(headers=headers, rows=rows, numeric=numeric, fields=fields)


def _source(name, groups, native):
    if name in groups['table']:
        table = groups['table'][name]
        fields = _fields(table.get('fields', []))
        if native:
            return _grid(access_native.export(native, name), '.csv', fields)
        rows = table.get('rows', [])
        if rows and isinstance(rows, list) and isinstance(rows[0], dict):
            return _grid(rows, fields=fields)
        return _grid(dict(columns=[f['name'] for f in fields], rows=rows), fields=fields)
    if name in groups['query']:
        query = groups['query'][name]
        if 'result' not in query:
            raise ValueError('Access requires a saved query result. Queries are never executed')
        return _grid(query['result'])
    if not name or not (groups['table'] or groups['query']):
        raise ValueError('Access needs a record source. Supply --input with a table or --catalog-file with a database')
    raise ValueError(f'unknown Access record source: {name}')


def _sheet(config, obj, data, cell):
    options = {k: data.get(k, obj.get(k, v)) for k, v in _SHEET.items()}
    config.update(record(options, 'sheet', **_SHEET))
    if config['sort'] and config['sort'] not in config['headers']:
        raise ValueError('unknown Access sort field')
    totals = config['totals']
    if totals and (len(totals) != len(config['headers']) or any(not isinstance(t, str) for t in totals)):
        raise ValueError('Access totals requires a string for each column')
    if cell is not None and not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', cell):
        raise ValueError('--select-cell expects ROW,COL starting at 1')
    selected = selected_cell(cell, config['headers'], config['rows'])
    config['selected'] = [v - 1 for v in selected] if selected else None


def _diagram(config, data, groups, node, query=None):
    tables = groups['table']
    names = query.get('tables', list(tables)) if query is not None else list(tables)
    if not isinstance(names, list):
        raise ValueError('Access query tables must be an array')
    strings(names, 'query.tables')
    if len(names) != len(set(names)) or len(names) > 64 or not set(names) <= tables.keys():
        raise ValueError('Access diagram requires up to 64 distinct known tables')
    boxes, columns = [], {}
    for name in names:
        table = tables[name]
        coords = [table.get(axis) for axis in ('x', 'y')]
        if coords != [None, None] and not all(type(v) is int and 0 <= v <= 8192 for v in coords):
            raise ValueError(f'{name}: set both x and y within 0–8192')
        fields = _fields(table.get('fields', []))
        columns[name] = {field['name'] for field in fields}
        boxes.append(dict(name=name, fields=fields, x=coords[0], y=coords[1]))
    links = []
    relations = data.get('relations', [])
    if not isinstance(relations, list) or len(relations) > 512:
        raise ValueError('Access expects an array of at most 512 relations')
    for entry in relations:
        link = record(entry, 'relation', **_RELATION)
        a, b = link['from'], link['to']
        if a not in tables or b not in tables:
            raise ValueError('unknown Access relationship table')
        if a not in columns or b not in columns:
            continue
        if link['field'] not in columns[a] or link['foreign'] not in columns[b]:
            raise ValueError('unknown Access relationship field')
        links.append(link)
    index = data.get('relation', 1)
    if type(index) is not int or not 1 <= index <= max(1, len(links)):
        raise ValueError('Access relation index outside the diagram')
    if config['panel'] == 'edit' and not links:
        raise ValueError('Access edit requires a relationship')
    if node and node not in names:
        raise ValueError(f'unknown Access diagram table: {node}')
    config.update(tables=boxes, relations=links, relation=index - 1)


def _query(config, data, groups, query, native, result, highlight, cell):
    panel = config['panel']
    if panel == 'result':
        if result:
            config.update(_grid(read_source_text(result), result.suffix))
        elif 'result' in data:
            config.update(_grid(data['result']))
        else:
            config.update(_source(config['object'], groups, native))
        _sheet(config, query, data, cell)
        return
    if panel == 'sql':
        sql = data.get('sql', query.get('sql', ''))
        if native and 'sql' not in data and config['object'] in groups['query']:
            sql = access_native.query_text(native, config['object'])
        if not isinstance(sql, str) or not sql.strip():
            raise ValueError('Access SQL view requires saved SQL text')
        sql = sql.replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')
        config.update(sql=sql, selection=selection(highlight, len(sql.split('\n'))))
        return
    _diagram(config, data, groups, None, query)
    columns = query.get('columns', [])
    if not isinstance(columns, list) or len(columns) > 255:
        raise ValueError('Access query expects an array of up to 255 columns')
    config['columns'] = [record(item, 'query column', **_COLUMN) for item in columns]
    if any(col['table'] and col['table'] not in {t['name'] for t in config['tables']} for col in config['columns']):
        raise ValueError('unknown Access query column table')
    param = data.get('parameter', query.get('parameter', {}))
    config['parameter'] = record(param, 'parameter', prompt='', value='')
    if panel == 'parameter' and not config['parameter']['prompt']:
        raise ValueError('Access parameter panel requires a prompt')


def _document(config, data, groups, obj, native, current, direct):
    defaults = dict(title=config['object'], source='', group='', control='', footer='', date='', page=1, pages=1,
                    record=1, subform={})
    opts = record({k: data.get(k, obj.get(k, v)) for k, v in defaults.items()}, 'document', **defaults)
    source = opts['source'] or ('' if direct else next(iter(groups['table']), ''))
    grid = direct or _source(source, groups, native)
    names = grid['headers']
    for key in ('group', 'control'):
        if opts[key] and opts[key] not in names:
            raise ValueError(f'unknown Access {key} field: {opts[key]}')
    number = current if current is not None else opts['record']
    if not 1 <= number <= max(1, len(grid['rows'])) or (current is not None and not grid['rows']):
        raise ValueError('--record outside the Access form')
    if not 1 <= opts['page'] <= opts['pages']:
        raise ValueError('Access page outside the report')
    sub = opts['subform']
    if sub:
        title = sub.get('title', '')
        if not isinstance(title, str):
            raise ValueError('subform title requires a string')
        detail = _grid(sub)
        master, child = sub.get('master'), sub.get('child')
        if master is not None or child is not None:
            if master not in names or child not in detail['headers']:
                raise ValueError('Access subform requires valid master and child columns')
            key = grid['rows'][number - 1][names.index(master)] if grid['rows'] else None
            detail['rows'] = [row for row in detail['rows'] if key is not None and row[detail['headers'].index(child)] == key]
        sub = dict(detail, title=title)
    opts.update(record=number - 1, source=source, subform=sub or None)
    config.update(grid, **opts)


def snapshot(raw, view, *, panel=None, node=None, catalog=None, native=None, suffix='', locale='zh-CN',
             result=None, cell=None, current=None, highlight=None):
    data = access_native.catalog(native) if native else catalog
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError('Access catalog must be a JSON object')
    direct = None
    if raw.strip():
        if suffix == '.json' or (suffix not in ('.csv', '.tsv', '.sql') and raw.lstrip().startswith(('{', '['))):
            scene = json.loads(raw, parse_float=str)
            if isinstance(scene, dict) and not ('columns' in scene and 'rows' in scene):
                if native and scene.keys() & (_GROUPS.keys() | {'relations'}):
                    raise ValueError('Access: a native catalog only accepts display overrides')
                data = data | scene
            else:
                direct = _grid(raw, '.json')
        elif view == 'query' and suffix not in ('.csv', '.tsv') and (
                panel != 'result' or result or suffix == '.sql' or
                re.match(r'\s*(?:SELECT|PARAMETERS|TRANSFORM|UPDATE|INSERT|DELETE|CREATE|DROP|ALTER)\b', raw, re.I)):
            data = data | {'sql': raw}
        else:
            direct = _grid(raw, suffix)
    groups, objects = _objects(data)
    en = locale == 'en-US'
    database = data.get('database', 'Database1.accdb' if en else '数据库1.accdb')
    if not isinstance(database, str) or not database.strip():
        raise ValueError('Access database must be a nonempty string')
    if view == 'query' and panel is None:
        panel = ('result' if result or direct or 'result' in data else
                 'sql' if native or 'sql' in data or highlight else 'design')
    panel = panel or next(iter(PANELS[view]), '')
    if (cell and view != 'datasheet' and panel != 'result') or (highlight and panel != 'sql'):
        raise ValueError('Access selection requires a visible grid or SQL panel')
    config = dict(database=database, objects=objects, panel=panel)
    if view == 'relationships':
        _diagram(config, data, groups, node)
        return dict(config, object=node or ('Relationships' if en else '关系'))
    if view == 'explorer':
        if node and node not in {item['name'] for item in objects}:
            raise ValueError(f'unknown Access object: {node}')
        return dict(config, object=node or next((item['name'] for item in objects), ''))
    kind = view if view in ('form', 'report', 'query') else 'table'
    collection = groups[kind]
    fallback = {'form': '窗体', 'report': '报表', 'query': '查询', 'table': '表'}[kind]
    name = node or next(iter(collection), (kind.title() if en else fallback) + '1')
    if collection and name not in collection:
        raise ValueError(f'unknown Access {kind}: {name}')
    obj = collection.get(name, {})
    if not collection and kind in ('form', 'report') and node and not direct and 'source' not in data:
        obj = dict(source=node)
    if not collection:
        objects.append(dict(name=name, kind=kind))
    config['object'] = name
    if view == 'query':
        if direct:
            if panel != 'result' or result:
                raise ValueError('Access grid input requires a single result panel')
            config.update(direct)
            _sheet(config, obj, data, cell)
        else:
            _query(config, data, groups, obj, native, result, highlight, cell)
    elif view in ('form', 'report'):
        _document(config, data, groups, obj, native, current, direct)
    elif view == 'designer':
        fields = direct['fields'] if direct else _fields(obj.get('fields', []))
        field = data.get('field', obj.get('field', ''))
        names = [f['name'] for f in fields]
        if field and field not in names:
            raise ValueError(f'unknown Access field: {field}')
        config.update(fields=fields, field=names.index(field) if field else 0)
    else:
        config.update(direct or _source(name, groups, native))
        _sheet(config, obj, data, cell)
    return config
