"""只读 PBIR 快照。原始定义用于比较，投影索引仅用于查找，避免同一变化计数两次。"""

import json
from pathlib import Path
from zipfile import ZipFile

from .fingerprints import digest_stream
from .layout import check_layout
from .model import build_index
from .pbix import _spec_visuals
from .readback import _json, check_bindings, model_entry, report_entry, unique_keys
from .spec import _load_spec
from .tmdl_reader import read_model, read_table


def _logical_id(folder):
    file = folder / '.platform'
    if file.exists():
        if file.resolve() != file:
            raise ValueError(f'{file} 路径重定向')
        return _json(file).get('config', {}).get('logicalId')


def _model(base, report, ids):
    try:
        _, _, folder = model_entry(base, report)
        ids['model'] = _logical_id(folder)
        root = folder / 'definition'
        files = set(root.rglob('*.tmdl'))
        tables = sorted((root / 'tables').glob('*.tmdl'))
        if not tables:
            raise ValueError('缺少可读取的表 TMDL')
        extra = files - {root / 'model.tmdl', *tables}
        if extra:
            raise ValueError(f'未支持的 TMDL 文件 {sorted(str(f.relative_to(root)) for f in extra)}')
        if any(f.resolve() != f for f in [*files, folder / 'definition.pbism']):
            raise ValueError('模型文件存在路径重定向')
        model = read_model(root / 'model.tmdl')
        model['settings'] = _json(folder / 'definition.pbism')
        model['tables'] = {}
        tags = {}
        for file in tables:
            table = read_table(file, include_tags=True)
            model['tables'][file.stem] = table
            tags[file.stem] = {
                'table': table.pop('lineageTag', None),
                'members': {k: v.pop('lineageTag') for k, v in table['members'].items() if 'lineageTag' in v},
            }
        ids['lineageTags'] = tags
        return dict(status='read', definition=model, binary=None)
    except (ValueError, OSError) as exc:
        return dict(status='unknown', definition=None, binary=None, reason=str(exc))


def _binary(archive):
    binary = None
    reason = '缺少 DataModel，模型定义未知'
    if 'DataModel' in archive.namelist():
        with archive.open('DataModel') as stream:
            binary = dict(size=archive.getinfo('DataModel').file_size, sha256=digest_stream(stream))
        reason = 'DataModel 为二进制，仅核对字节，未解析模型定义' if binary['size'] else 'DataModel 为空'
    return dict(status='unknown', definition=None, binary=binary, reason=reason)


def _report(files, read, spec, result):
    meta = read('pages/pages.json')
    order = meta.get('pageOrder')
    if (not isinstance(order, list) or not order or not all(isinstance(p, str) and p for p in order)
            or len(order) != len(set(order))):
        raise ValueError('pages/pages.json 的 pageOrder 缺失、重复或无效')
    pages = {}
    extra = {}
    for path in sorted(files):
        if path in ('report.json', 'pages/pages.json'):
            continue
        parts = path.split('/')
        if parts[0] != 'pages':
            extra[path] = read(path)
            continue
        page = parts[1]
        if parts[2:] == ['page.json']:
            node = read(path)
            pages.setdefault(page, {'visuals': {}})['definition'] = node
            name = page
        elif len(parts) == 5 and parts[2] == 'visuals' and parts[4] == 'visual.json':
            node = read(path)
            name = parts[3]
            pages.setdefault(page, {'visuals': {}})['visuals'][name] = node
        else:
            extra[path] = read(path)
            continue
        if not name or node.get('name') != name:
            raise ValueError(f'{path} 内部名与路径不一致')
    if set(pages) != set(order) or any('definition' not in p for p in pages.values()):
        raise ValueError(f'pageOrder {order} 与页面定义 {sorted(pages)} 不一致或缺 page.json')

    wanted = _spec_visuals(spec) if spec is not None else {}
    index = build_index(spec) if spec is not None else {}
    errors, warnings = result['errors'], result['warnings']
    if 'activePageName' in meta and meta['activePageName'] not in pages:
        errors.append('activePageName 不在 pageOrder 中')
    for page in order:
        canvas, visuals = pages[page]['definition'], pages[page]['visuals']
        for name, node in visuals.items():
            key = page, name
            if not isinstance(node.get('visual'), dict):
                raise ValueError(f'{page}/{name} 缺少视觉定义')
            if spec is not None and key not in wanted:
                errors.append(f'多余视觉 {page}/{name}')
            native = result['format'] == 'pbix'
            rows = check_bindings(errors, f'{page}/{name}', page, name, node['visual'], wanted.get(key), index,
                                  native=native)
            if native and node['visual'].get('visualType') == 'tableEx' and any(r['active'] is None for r in rows):
                warnings.append(f'{page}/{name} 原生表格省略 active，需核对实际可见列')
            result['bindings'].extend(rows)
        specs = {v: item for (p, v), item in wanted.items() if p == page}
        check_layout(page, canvas.get('width'), canvas.get('height'), visuals, specs, errors, warnings)
    for p, v in sorted(wanted):
        if p not in pages or v not in pages[p]['visuals']:
            errors.append(f'缺失视觉 {p}/{v}')
    result.update(report=read('report.json'), pagesMetadata=meta, pages=pages, otherDefinitions=extra)


def _archive(archive, spec, result):
    names = archive.namelist()
    if len(names) != len(set(names)):
        raise ValueError('PBIX 有重复归档路径')
    prefix = 'Report/definition/'
    files = {n[len(prefix):] for n in names if n.startswith(prefix) and n.endswith('.json')}

    def read(path):
        if path not in files:
            raise ValueError(f'缺少 {prefix}{path}，仅支持 PBIR 格式的报表')
        node = json.loads(archive.read(prefix + path), object_pairs_hook=unique_keys)
        if not isinstance(node, dict):
            raise ValueError(f'{path} 应为 JSON 对象')
        return node

    result['model'] = _binary(archive)
    _report(files, read, spec, result)


def inspect_structure(path, spec=None):
    path = Path(path)
    fmt = path.suffix.lower().lstrip('.')
    result = dict(schemaVersion=1, project=path.stem, format=fmt, identifiers={},
                  errors=[], warnings=[], bindings=[])
    try:
        expected = _load_spec(spec)[1] if spec is not None else None
        if fmt == 'pbip':
            base = path.parent.resolve() / path.stem
            _, _, report = report_entry(base)
            result['identifiers']['report'] = _logical_id(report)
            result['model'] = _model(base, report, result['identifiers'])
            root = report / 'definition'
            files = {f.relative_to(root).as_posix() for f in root.rglob('*.json')}

            def read(relative):
                file = root / relative
                if file.resolve() != file:
                    raise ValueError(f'{file} 路径重定向')
                return _json(file)

            _report(files, read, expected, result)
        elif fmt == 'pbix':
            with ZipFile(path) as archive:
                _archive(archive, expected, result)
        else:
            raise ValueError('请选择 .pbip 或 .pbix 文件')
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError, RuntimeError) as exc:
        raise ValueError(f'{path} 结构解析失败 {exc}') from exc
    return result
