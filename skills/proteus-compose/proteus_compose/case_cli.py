"""Offline discovery and lifecycle of optional, independently distributed cases."""

from pathlib import Path

from .command_registry import add_command
from .validation import read_json, require
from .evidence_io import digest

ROOT = Path(__file__).resolve().parents[1]
OPERATIONS = {
    'list': '列出可用案例和安装状态', 'search': '按编号、描述、器件、标签和能力检索',
    'info': '查看版本、依赖和来源', 'install': '从可信发行清单安装一个独立 ZIP',
    'verify': '核对已装案例和配套 Core', 'review': '校验后离线复判',
    'doctor': '逐项检查安装状态和 Core 匹配情况', 'remove': '将已校验的案例移到备份目录',
}
TEXT = ('title', 'description', 'version', 'publishedRevision', 'publishedSha256')
GROUPS = ('tags', 'devices', 'capabilities', 'modules')


def register(sub):
    parent = add_command(sub, 'case')
    operations = parent.add_subparsers(dest='operation', required=True)
    for name, help_text in OPERATIONS.items():
        cmd = operations.add_parser(name, help=help_text, description=help_text)
        cmd.add_argument('--store', type=Path, help='独立案例存储目录')
        cmd.add_argument('-o', '--output', type=Path, help='新建 JSON 回执')
        if name != 'remove':
            cmd.add_argument('--core', type=Path, default=ROOT, help='解压后的配套 Core，默认当前包')
            cmd.add_argument('--release', type=Path, required=name == 'install', help='可信本地 release.json')
        if name == 'search':
            cmd.add_argument('query', nargs='+', help='所有关键词均须匹配，忽略大小写')
        elif name != 'list':
            cmd.add_argument('id', nargs='?' if name == 'doctor' else None)
        if name == 'install':
            cmd.add_argument('--archive', type=Path, help='默认取发行清单旁的 archives/编号.zip')
        if name == 'review':
            cmd.add_argument('--pixels', action='store_true', help='对支持的案例额外检查原图，需 Pillow')


def _metadata(name, row):
    require(isinstance(row, dict) and row.get('id', name) == name, f'{name} 案例声明不符')
    data = dict(id=name, order=row.get('order', 1000))
    require(type(data['order']) is int, f'{name} 排序字段不符')
    for field in TEXT:
        value = row.get(field, '')
        require(isinstance(value, str), f'{name} {field} 须为字符串')
        data[field] = value
    for field in GROUPS:
        values = row.get(field, [])
        require(isinstance(values, list) and all(isinstance(v, str) for v in values), f'{name} {field} 格式不符')
        data[field] = values
    for field in ('legacy', 'pixels', 'bundle'):
        data[field] = row.get(field, False)
        require(type(data[field]) is bool, f'{name} {field} 须为布尔值')
    return data


def _catalog(core, release, store):
    from .case_store import validate_id

    manifest = core / 'manifest.json'
    if manifest.is_file() or core.resolve() != ROOT:
        doc = read_json(manifest)
        require(isinstance(doc, dict), 'Core 清单格式不符')
        index = doc.get('caseIndex', {'formatVersion': 1, 'cases': {}})
        require(isinstance(index, dict) and index.get('formatVersion') == 1, '案例索引版本不符')
        rows = index.get('cases')
    else:
        rows = {p.parent.name: read_json(p) for p in (ROOT / 'cases').glob('*/case.json')}
    require(isinstance(rows, dict), '案例目录格式不符')
    catalog = {validate_id(key): _metadata(key, row) for key, row in rows.items()}
    from .case_store import installed
    local = set(installed(store))
    for key in local:
        row = read_json(store / key / 'receipt.json')['row']
        catalog[key] = _metadata(key, {**catalog.get(key, {}), **row})
    if release is not None:
        # An independent release may introduce new cases without rebuilding Core.
        for key, row in release['cases'].items():
            validate_id(key)
            require(isinstance(row, dict), f'{key} 发行条目格式不符')
            base = catalog.get(key, {})
            catalog[key] = _metadata(key, {**base, **row})
    for key, row in catalog.items():
        row['installed'] = key in local
        if release is not None:
            row['available'] = key in release['cases']
    return catalog


def _release(path, report):
    doc = read_json(path)
    require(isinstance(doc, dict) and type(doc.get('formatVersion')) is int and doc['formatVersion'] == 1
            and isinstance(doc.get('cases'), dict) and isinstance(doc.get('coreManifestSha256'), str),
            '请提供配套的 release.json')
    report['inputs']['release'] = digest(path)
    return doc


def _checked(store, name, core, release):
    from .case_store import verify

    result = verify(store, name, core)
    if release is not None:
        require(release['coreManifestSha256'] == result['coreManifestSha256'], '发行清单绑定的 Core 不匹配')
        row = release['cases'].get(name)
        require(isinstance(row, dict) and all(row.get(k) == result[k] for k in
                ('manifestSha256', 'zipSha256', 'publishedSha256')), f'{name} 与指定发行清单不符')
    return result


def _paths(args):
    store = (args.store or Path.home() / '.local/share/proteus-compose/cases').expanduser().absolute()
    core = getattr(args, 'core', ROOT).expanduser().absolute()
    return core, store


def check_output(args):
    core, store = _paths(args)
    dest = args.output.resolve()
    require(not dest.is_relative_to(store.resolve()), '回执须写到案例存储目录外')
    for package in (core, ROOT):
        if (package / 'manifest.json').is_file():
            require(not dest.is_relative_to(package.resolve()), '回执须写到 Core 外')


def execute(args, report):
    from . import case_store as storage

    op = args.operation
    report.update(operation=op, stage='input')
    core, store = _paths(args)
    for package in (core, ROOT):
        if (package / 'manifest.json').is_file():
            require(not store.resolve().is_relative_to(package.resolve()), '案例存储目录须在 Core 外')
    name = getattr(args, 'id', None)
    if name is not None:
        storage.validate_id(name)
    release = _release(args.release, report) if getattr(args, 'release', None) else None
    report['stage'] = op
    if op in ('list', 'search', 'info'):
        catalog = _catalog(core, release, store)
        if op == 'info':
            require(name in catalog, f'未知案例 {name}')
            result = catalog[name]
            if result['installed']:
                result['installation'] = _checked(store, name, core, release)['row']
            if release and result['available']:
                result['release'] = release['cases'][name]
        else:
            terms = ' '.join(getattr(args, 'query', [])).casefold().split()
            require(op == 'list' or terms, '请输入非空关键词')
            matches = []
            for item in sorted(catalog.values(), key=lambda r: (r['order'], r['id'])):
                text = ' '.join([item['id'], item['title'], item['description'],
                                 *(v for k in GROUPS for v in item[k])]).casefold()
                if all(term in text for term in terms):
                    matches.append(item)
            result = dict(total=len(matches), cases=matches)
    elif op == 'install':
        require(name in release['cases'], f'发行清单未收录 {name}')
        require(release['coreManifestSha256'] == digest(core / 'manifest.json'), '发行清单绑定的 Core 不匹配')
        archive = args.archive or args.release.parent / 'archives' / f'{name}.zip'
        result = storage.install(store, name, archive, release['cases'][name], core)
    elif op == 'remove':
        result = storage.remove(store, name)
    elif op == 'doctor':
        records = []
        for key in ([name] if name else storage.candidates(store)):
            try:
                check = _checked(store, key, core, release)
                records.append(dict(id=key, status='pass', manifestSha256=check['manifestSha256']))
            except (ValueError, OSError) as exc:
                records.append(dict(id=key, status='fail', error=str(exc)))
        result = dict(store=str(store), total=len(records), cases=records)
        if any(r['status'] != 'pass' for r in records):
            report.update(result=result, error='存在缺失、损坏或版本不匹配的案例')
            return 1
    else:
        report['stage'] = 'verify'
        result = _checked(store, name, core, release)
        report['checks']['integrity'] = 'pass'
        result.pop('manifest')
        if op == 'review':
            from .case_review import review
            report.update(stage='review', source='replay')
            report['inputs'].update(case=result['manifestSha256'], core=result['coreManifestSha256'])
            result = review(storage.case_dir(store, name), core, pixels=args.pixels)
    report['checks'][op] = 'pass'
    report.update(stage='complete', result=result)
