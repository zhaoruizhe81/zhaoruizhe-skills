"""Offline discovery and lifecycle of optional, independently distributed cases."""

from pathlib import Path

from .command_registry import add_command
from .validation import read_json, require

ROOT = Path(__file__).resolve().parents[1]
OPERATIONS = {
    'list': '列出可用案例和安装状态', 'search': '按编号、描述、器件、标签和能力检索',
    'info': '查看版本、依赖和来源', 'install': '从可信发行清单安装一个独立 ZIP',
    'verify': '核对已装案例和配套 Core', 'review': '校验后离线复判',
    'doctor': '逐项检查安装状态和 Core 匹配情况', 'remove': '将已校验的案例移到备份目录',
    'outdated': '列出需要更新或检查的本地案例', 'update': '从可信本地发行更新 ID 或 --all',
    'rollback': '使用对应 Core 恢复所选备份，默认最近一次', 'versions': '核对当前安装和历史备份',
    'recover': '检查并撤销意外中断的整批案例切换',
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
        if name not in ('remove', 'recover'):
            cmd.add_argument('--core', type=Path, default=ROOT, help='解压后的配套 Core，默认当前包')
        if name not in ('remove', 'versions', 'recover'):
            cmd.add_argument('--release', type=Path, required=name in ('install', 'update'), help='可信本地 release.json')
        if name == 'search':
            cmd.add_argument('query', nargs='+', help='所有关键词均须匹配，忽略大小写')
        elif name == 'update':
            group = cmd.add_mutually_exclusive_group(required=True)
            group.add_argument('id', nargs='?')
            group.add_argument('--all', action='store_true', help='更新发行清单收录的所有已装案例')
        elif name not in ('list', 'outdated', 'recover'):
            cmd.add_argument('id', nargs='?' if name == 'doctor' else None)
        if name in ('install', 'update'):
            cmd.add_argument('--archive', type=Path, help='默认取发行清单旁的 archives/编号.zip')
        if name == 'rollback':
            cmd.add_argument('--backup', help='versions 中的 backupId，默认最近一次')
        if name == 'review':
            cmd.add_argument('--pixels', action='store_true', help='对支持的案例额外检查原图，需 Pillow')


def _metadata(name, row):
    require(isinstance(row, dict) and row.get('id', name) == name, f'{name} 案例声明不符')
    data = {'id': name, 'order': row.get('order', 1000)}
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


def _index(core):
    from . import case_store as storage

    manifest = core / 'manifest.json'
    signature = None
    if manifest.is_file() or core.resolve() != ROOT:
        doc, signature = storage.read_manifest(manifest)
        index = doc.get('caseIndex', {'formatVersion': 1, 'cases': {}})
        require(isinstance(index, dict) and index.get('formatVersion') == 1, '案例索引版本不符')
        rows = index.get('cases')
    else:
        rows = {p.parent.name: read_json(p) for p in (ROOT / 'cases').glob('*/case.json')}
    require(isinstance(rows, dict), '案例目录格式不符')
    return rows, signature


def _describe(key, base, offer, store, core, signature, release):
    from . import case_store as storage

    data = _metadata(key, base)
    receipt = check = error = None
    if store is not None:
        try:
            receipt = storage._managed(store / key)
            data = _metadata(key, {**data, **receipt})
            check = storage.inspect(store, key)
        except (OSError, ValueError) as exc:
            error = str(exc)
    if offer is not None:
        data = _metadata(key, {**data, **offer})
    installed = check['manifest'] if check else receipt or {}
    target = release['coreManifestSha256'] if release else signature
    data.update(installed=receipt is not None, available=offer is not None,
                installedVersion=installed.get('version'), availableVersion=(offer or {}).get('version'),
                installedManifestSha256=(receipt or {}).get('manifestSha256'),
                availableManifestSha256=(offer or {}).get('manifestSha256'),
                installedCoreManifestSha256=installed.get('coreManifestSha256'),
                availableCoreManifestSha256=target if offer is not None else None,
                incompatible=False, outdated=False, damaged=error is not None)
    if error:
        data.update(state='damaged', error=error)
    elif not check:
        data['state'] = 'not-installed'
    else:
        if offer is not None:
            if release:
                data['outdated'] = not storage.matches(check, release)
            else:
                data['outdated'] = (signature is not None and signature != check['coreManifestSha256']) or any(
                    k in offer and offer[k] != installed.get(k) for k in ('version', 'publishedSha256'))
        data['state'] = 'outdated' if data['outdated'] else 'current'
        if release and offer is None:
            data['state'] = 'unavailable'
        try:
            storage._check_core(core, installed)
            require(not release or signature == target, '发行清单绑定的 Core 不匹配')
        except (OSError, ValueError) as exc:
            data.update(incompatible=True, state='incompatible', error=str(exc))
    return data


def _catalog(core, release, store, *, diagnosis=None):
    from . import case_store as storage

    try:
        rows, signature = _index(core)
    except (OSError, ValueError):
        if diagnosis is None:
            raise
        # doctor 即使找不到 Core 也应逐个检查本地包，区分损坏与缺少配套核心。
        rows, signature = {}, None
    local = set(storage.candidates(store))
    available = release['cases'] if release is not None else rows
    names = rows.keys() | local | available.keys() if diagnosis is None else diagnosis
    return {key: _describe(storage.validate_id(key), rows.get(key, {}), available.get(key),
                           store if key in local else None, core, signature, release) for key in sorted(names)}


def _release(path, report):
    from .case_store import read_release
    doc, report['inputs']['release'] = read_release(path)
    for key, row in doc['cases'].items():
        _metadata(key, row)
    return doc


def _checked(store, name, core, release):
    from .case_store import matches, verify

    result = verify(store, name, core)
    if release is not None:
        require(release['coreManifestSha256'] == result['coreManifestSha256'], '发行清单绑定的 Core 不匹配')
        require(matches(result, release), f'{name} 与指定发行清单不符')
    return result


def _paths(args):
    from .case_store import _root

    store = (args.store or Path.home() / '.local/share/proteus-compose/cases').expanduser().absolute()
    core = getattr(args, 'core', ROOT).expanduser().absolute()
    return _root(core), _root(store)


def check_output(args):
    from .case_store import _root

    core, store = _paths(args)
    dest = _root(args.output.parent) / args.output.name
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
    with storage.store_lock(store, recovery=op == 'recover'):
        return _execute(args, report, core, store, name, release)


def _execute(args, report, core, store, name, release):
    from . import case_store as storage

    op = args.operation
    if op in ('list', 'search', 'info', 'outdated'):
        catalog = _catalog(core, release, store)
        if op == 'info':
            require(name in catalog, f'未知案例 {name}')
            result = catalog[name]
            if result['installed']:
                result['installation'] = storage._managed(store / name)
            if release and result['available']:
                result['release'] = release['cases'][name]
        else:
            terms = ' '.join(getattr(args, 'query', [])).casefold().split()
            require(op != 'search' or terms, '请输入非空关键词')
            matches = []
            for item in sorted(catalog.values(), key=lambda r: (r['order'], r['id'])):
                if op == 'outdated' and item['state'] not in ('outdated', 'incompatible', 'damaged'):
                    continue
                text = ' '.join([item['id'], item['title'], item['description'],
                                 *(v for k in GROUPS for v in item[k])]).casefold()
                if all(term in text for term in terms):
                    matches.append(item)
            result = {'total': len(matches), 'cases': matches}
    elif op == 'install':
        require(name in release['cases'], f'发行清单未收录 {name}')
        require(release['coreManifestSha256'] == storage.read_manifest(core / 'manifest.json')[1],
                '发行清单绑定的 Core 不匹配')
        archive = args.archive or args.release.parent / 'archives' / f'{name}.zip'
        result = storage.install(store, name, archive, release['cases'][name], core,
                                 expected_core=release['coreManifestSha256'])
    elif op in ('update', 'rollback', 'versions', 'recover'):
        from . import case_upgrade
        if op == 'update':
            result = case_upgrade.update(store, name, core, release, args.release.parent / 'archives', args.archive)
        elif op == 'rollback':
            result = case_upgrade.rollback(store, name, core, release, args.backup)
        elif op == 'recover':
            result = case_upgrade.recover(store)
        else:
            result = case_upgrade.versions(store, name)
    elif op == 'remove':
        result = storage.remove(store, name)
    elif op == 'doctor':
        keys = [name] if name else storage.candidates(store)
        records = list(_catalog(core, release, store, diagnosis=keys).values())
        for item in records:
            item['status'] = 'pass' if item['state'] == 'current' else 'fail'
            item['manifestSha256'] = item['installedManifestSha256']
            if item['status'] == 'fail':
                item.setdefault('error', f"{item['id']} 状态为 {item['state']}")
        result = {'store': str(store), 'total': len(records), 'cases': records}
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
