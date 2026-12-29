"""读取本项目使用的 TMDL 子集。以声明缩进分块，DAX 与 M 只比对源码。"""
import re

from .model import TMDL_TYPE, m_expression, partition_source


_ID = r"(?:'(?:[^']|'')+'|\w+)"
_DECL = re.compile(rf'(\w+) +({_ID})(?: *= *(.*))?')
_ENDPOINT = re.compile(rf'({_ID})\.({_ID})')


def _name(token):
    if not re.fullmatch(_ID, token):
        raise ValueError(f'标识符无法解析 {token!r}')
    return token[1:-1].replace("''", "'") if token.startswith("'") else token


def _blocks(lines):
    """每次去掉一级制表符，保留表达式中的空行和相对缩进。"""
    head, body = None, []
    for line in lines:
        if not line.strip() or line.startswith('\t'):
            if head is None and line.strip():
                raise ValueError(f'意外缩进 {line[:80]!r}')
            if head is not None:
                body.append(line.removeprefix('\t'))
        else:
            if head is not None:
                yield head, body
            head, body = line, []
    if head is not None:
        yield head, body


def _declare(line):
    match = _DECL.fullmatch(line)
    if not match:
        raise ValueError(f'无法解析声明 {line[:100]!r}')
    return match[1], _name(match[2]), match[3]


def _put(obj, key, value):
    if key in obj:
        raise ValueError(f'重复声明 {key}')
    obj[key] = value


def _property(props, line, *, include_tags=False):
    key, sep, value = line.partition(':')
    value = value.strip()
    if not sep or not value or not key.isidentifier():
        raise ValueError(f'无法解析属性 {line[:100]!r}')
    if key == 'lineageTag' and not include_tags:
        return
    if key in ('fromColumn', 'toColumn'):
        parts = _ENDPOINT.fullmatch(value)
        if not parts:
            raise ValueError(f'{key} 端点无法解析 {value!r}')
        value = (_name(parts[1]), _name(parts[2]))
    elif key in ('sourceColumn', 'column'):
        value = _name(value)
    elif key in ('isKey', 'isActive'):
        if value not in ('true', 'false'):
            raise ValueError(f'{key} 无效 {value!r}')
        value = value == 'true'
    _put(props, key, value)


def _expression(inline, lines, indent):
    if inline is None:
        raise ValueError('缺少表达式赋值')
    if inline and any(s.strip() for s in lines):
        raise ValueError('行内表达式后存在未知内容')
    value = inline or '\n'.join(s.removeprefix('\t' * indent) for s in lines)
    if not value.strip():
        raise ValueError('表达式为空')
    return value.strip()


def _member(kind, inline, body, include_tags):
    props = {'kind': kind}
    if inline is not None or kind == 'measure':
        end = next((i for i, s in enumerate(body) if s.strip() and not s.startswith('\t')), len(body))
        props['dax'] = _expression(inline, body[:end], 1)
        body = body[end:]
    for line in body:
        if line.strip():
            _property(props, line, include_tags=include_tags)
    if kind == 'column':
        if props.get('dataType') not in TMDL_TYPE.values():
            raise ValueError(f'列 dataType 缺失或无效 {props.get("dataType")!r}')
        if inline is None and 'sourceColumn' not in props:
            raise ValueError('物理列缺少 sourceColumn')
        props.setdefault('isKey', False)
    return props


def _partition(inline, body):
    if inline != 'm':
        raise ValueError(f'不支持的分区类型 {inline!r}')
    props = {}
    for line, sub in _blocks(body):
        if match := re.fullmatch('source *= *(.*)', line):
            _put(props, 'source', _expression(match[1], sub, 1))
        elif any(s.strip() for s in sub):
            raise ValueError(f'无法解析分区属性 {line!r}')
        else:
            _property(props, line)
    source = props.get('source', '')
    if not source:
        raise ValueError('缺少分区 source')
    if ('Source = Csv.Document(' in source and 'Promoted = Table.PromoteHeaders(Source,' in source
            and 'Table.TransformColumnTypes(' not in source):
        raise ValueError('CSV 分区没有类型转换')
    return props


def _hierarchy(body):
    levels = []
    for line, sub in _blocks(body):
        kind, name, inline = _declare(line)
        props = {}
        for item in sub:
            if item.strip():
                _property(props, item)
        if kind != 'level' or inline is not None or set(props) != {'column'}:
            raise ValueError(f'无法解析层次 {line!r}')
        levels.append((name, props['column']))
    return levels


def read_table(path, *, include_tags=False):
    blocks = list(_blocks(path.read_text(encoding='utf-8-sig').split('\n')))
    if len(blocks) != 1 or _declare(blocks[0][0]) != ('table', path.stem, None):
        raise ValueError(f'期望 table {path.stem}，实际声明 {[h for h, _ in blocks]}')
    table = {'members': {}, 'partitions': {}, 'hierarchies': {}}
    for line, sub in _blocks(blocks[0][1]):
        if line == 'annotation PBI_ResultType = Table' and not any(s.strip() for s in sub):
            continue
        if re.match(r'\w+:', line) and not any(s.strip() for s in sub):
            _property(table, line, include_tags=include_tags)
            continue
        kind, name, inline = _declare(line)
        try:
            if kind in ('measure', 'column'):
                _put(table['members'], f'{path.stem}[{name}]', _member(kind, inline, sub, include_tags))
            elif kind == 'partition':
                _put(table['partitions'], name, _partition(inline, sub))
            elif kind == 'hierarchy' and inline is None:
                _put(table['hierarchies'], name, _hierarchy(sub))
            else:
                raise ValueError(f'不支持的表声明 {line!r}')
        except ValueError as exc:
            raise ValueError(f'{path.stem}[{name}]: {exc}') from exc
    if not table['partitions']:
        raise ValueError('缺 M partition')
    return table


def read_model(path):
    model = {'relationships': {}, 'expressions': {}}
    for line, body in _blocks(path.read_text(encoding='utf-8-sig').split('\n')):
        kind, name, inline = _declare(line)
        if kind == 'model' and inline is None:
            _put(model, 'model', name)
            for head, sub in _blocks(body):
                if head.startswith('expression '):
                    _, label, expr = _declare(head)
                    _put(model['expressions'], label, _expression(expr, sub, 0))
                elif any(s.strip() for s in sub):
                    raise ValueError(f'无法解析模型属性 {head!r}')
                else:
                    _property(model, head)
        elif kind == 'relationship' and inline is None:
            props = {}
            for attr in body:
                if attr.strip():
                    _property(props, attr)
            if not {'fromColumn', 'toColumn'} <= props.keys():
                raise ValueError(f'{name} 缺少关系端点')
            props.setdefault('isActive', True)
            _put(model['relationships'], name, props)
        else:
            raise ValueError(f'不支持的模型声明 {line!r}')
    if 'model' not in model or 'culture' not in model:
        raise ValueError('缺少 model 或 culture 声明')
    return model


def expected_table(table):
    name = table['name']
    members = {}
    for group in ('columns', 'calc', 'measures'):
        for field in table.get(group, []):
            props = {'kind': 'measure' if group == 'measures' else 'column'}
            if group != 'measures':
                dtype = TMDL_TYPE[field.get('type', 'text').lower()]
                numeric = dtype in ('int64', 'decimal', 'double') and group == 'columns'
                props.update(dataType=dtype, isKey=field.get('isKey', False),
                             summarizeBy=field.get('summarize', 'sum' if numeric else 'none'))
            if group == 'columns':
                props['sourceColumn'] = field['name']
            else:
                from .model import _dax
                dax = _dax(field).replace('\r\n', '\n')
                if group == 'measures' and dax.startswith('\t'):
                    dax = '\n'.join(s.removeprefix('\t\t\t') for s in dax.split('\n'))
                props['dax'] = dax.strip()
            if field.get('format'):
                props['formatString'] = field['format']
            if group == 'measures' and field.get('displayFolder'):
                props['displayFolder'] = field['displayFolder']
            _put(members, f"{name}[{field['name']}]", props)
    source = partition_source(table).replace('\r\n', '\n').strip()
    result = {'members': members, 'partitions': {name: {'mode': 'import', 'source': source}},
              'hierarchies': {h['name']: [(v, v) for v in h['levels']] for h in table.get('hierarchies', [])}}
    if table.get('dataCategory'):
        result['dataCategory'] = table['dataCategory']
    return result


def expected_model(spec):
    model = {'model': 'Model', 'culture': spec.get('culture', 'zh-CN'),
             'defaultPowerBIDataSourceVersion': 'powerBI_V3', 'expressions': {}, 'relationships': {}}
    for item in spec.get('expressions', []):
        if item.get('isParameter'):
            _, _, value = _declare(m_expression(item).lstrip())
        else:
            value = item['value'].replace('\r\n', '\n').strip()
        _put(model['expressions'], item['name'], value)
    for i, rel in enumerate(spec.get('relationships', [])):
        props = {'fromCardinality': 'many', 'toCardinality': 'one', 'isActive': not rel.get('inactive')}
        for side in ('from', 'to'):
            props[side + 'Column'] = (rel[side]['table'], rel[side]['column'])
        _put(model['relationships'], rel.get('name') or f'rel{i}', props)
    return model
