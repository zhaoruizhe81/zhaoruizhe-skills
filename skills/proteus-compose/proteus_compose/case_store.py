"""独立案例的离线存储。只读取和校验文件，不导入或启动案例代码。

安装时由调用方提供可信发行记录。收据检测本地改动，不替代外部发行信任源。
每个案例独占一个目录，收据放在包外，移除时保留整个目录供恢复。
"""

import json
import os
import re
import stat
import sys
import zlib
from contextlib import contextmanager
from functools import wraps
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import local
from unicodedata import normalize
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from . import __version__
from .project_transaction import process_lock

JOURNAL = '.case-transaction.json'
_owner = local()

_MAX_ZIP = 64 << 20
_MAX_TOTAL = 128 << 20
_MAX_MEMBER = 32 << 20
_MAX_MANIFEST = 2 << 20
_MAX_RECEIPT = 64 << 10
_MAX_FILES = 2048
_DEVICE = re.compile(r'(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³]) *(?:\..*)?', re.IGNORECASE)
_ID = re.compile(r'[a-z][a-z0-9_-]*')
_CORE_FILES = {
    'prq.py', 'proteus_compose/__init__.py', 'proteus_compose/cli.py',
    'proteus_compose/decoder_utils.py', 'vendor/proteus-auto/core/__init__.py',
    'profiles/stm32f401.json', 'proteus_compose/resources/vsm/PRQ_WAVE.DLL',
    'proteus_compose/resources/vsm/PRQ_RUN.DLL',
}


def validate_id(name: str) -> str:
    if not isinstance(name, str) or not _ID.fullmatch(name) or _DEVICE.fullmatch(name):
        raise ValueError(f'无效案例编号 {name!r}')
    return name


def case_dir(store: Path, name: str) -> Path:
    return store / validate_id(name) / 'package'


def _relative(path):
    if (not isinstance(path, str) or path != path.strip() or len(path) > 512
            or path.count('/') > 31 or not path.isprintable()
            or re.search(r'[\\:<>"|?*]', path)
            or any(not part or part.endswith((' ', '.')) or _DEVICE.fullmatch(part) for part in path.split('/'))):
        raise ValueError(f'无效包内路径 {path!r}')
    return path


def _stat(path, directory=False):
    info = path.lstat()
    valid = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not valid or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f'路径类型不符或含链接 {path}')
    return info


def _root(path):
    path = path.absolute()
    part = Path(path.anchor)
    for name in path.parts[1:]:
        if name == '..':
            part = part.parent
            continue
        part /= name
        # macOS 的系统临时目录经 /var 或 /tmp 指向 /private。
        if sys.platform == 'darwin' and str(part) in ('/var', '/tmp') and part.resolve() == Path('/private') / part.name:
            continue
        try:
            _stat(part, directory=True)
        except FileNotFoundError:
            continue
    return part.resolve()


@contextmanager
def store_lock(store, *, recovery=False):
    """同一线程可在整批切换和复判期间调用单项检查。"""
    store = _root(store)
    key = os.getpid(), store
    held = getattr(_owner, 'held', set())
    if key in held:
        yield store
        return
    with process_lock(store):
        if not recovery and os.path.lexists(store / JOURNAL):
            raise ValueError(f'案例事务未完成，请运行 case recover --store "{store}"')
        _owner.held = held | {key}
        try:
            yield store
        finally:
            _owner.held = held


def locked(function):
    @wraps(function)
    def wrapped(store, *args, **kwargs):
        with store_lock(store) as root:
            return function(root, *args, **kwargs)
    return wrapped


def _read(path, limit):
    if _stat(path).st_size > limit:
        raise ValueError(f'文件过大 {path}')
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f'文件过大 {path}')
    return raw


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('JSON 键重复')
    return obj


def _document(raw):
    text = raw.decode('utf-8')
    try:
        data = json.loads(text, object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError('JSON 嵌套过深') from exc
    if not isinstance(data, dict):
        raise json.JSONDecodeError('需要 JSON 对象', text, 0)
    return data


def read_manifest(path: Path) -> tuple[dict, str]:
    """一次读取本地清单，解析与摘要覆盖同一份字节。"""
    raw = _read(_root(path.parent) / path.name, _MAX_MANIFEST)
    return _document(raw), sha256(raw).hexdigest()


def _digest(value, label):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError(f'无效 SHA-256 {label}')
    return value


def _release(row):
    if not isinstance(row, dict) or type(row.get('zipBytes')) is not int or not 0 < row['zipBytes'] <= _MAX_ZIP:
        raise ValueError('发行记录缺失或 zipBytes 越界')
    for key in ('zipSha256', 'manifestSha256', 'publishedSha256'):
        _digest(row.get(key), key)
    for key in ('files', 'bytes'):
        if key in row and type(row[key]) is not int:
            raise ValueError(f'发行记录 {key} 无效')
    return row


def read_release(path: Path) -> tuple[dict, str]:
    doc, signature = read_manifest(path)
    if (type(doc.get('formatVersion')) is not int or doc['formatVersion'] != 1
            or not isinstance(doc.get('cases'), dict)):
        raise ValueError('请提供配套的 release.json')
    core = _digest(doc.get('coreManifestSha256'), 'coreManifestSha256')
    for name, row in doc['cases'].items():
        validate_id(name)
        _release(row)
        if row.get('id', name) != name or row.get('case', name) != name or row.get('coreManifestSha256', core) != core:
            raise ValueError(f'{name} 发行条目的编号或 Core 不匹配')
    return doc, signature


def matches(check, release):
    row = release['cases'].get(check['case'])
    if not row or release['coreManifestSha256'] != check['coreManifestSha256']:
        return False
    actual = {**check['manifest'], **check, 'zipBytes': check['row']['zipBytes']}
    return all(row[k] == actual.get(k) for k in (
        'manifestSha256', 'zipSha256', 'zipBytes', 'publishedSha256', 'files', 'bytes', 'version',
        'engineVersion', 'publishedRevision', 'modules', 'entry', 'legacy', 'pixels') if k in row)


def _manifest(raw, expected, *, engine=__version__):
    if sha256(raw).hexdigest() != expected:
        raise ValueError('manifest.json SHA-256 不符')
    doc = _document(raw)
    version = doc.get('engineVersion')
    if (type(doc.get('formatVersion')) is not int or doc['formatVersion'] != 1
            or not isinstance(version, str) or not version.strip() or (engine is not None and version != engine)):
        raise ValueError(f'清单版本不符，需要 formatVersion=1、engineVersion={engine or "非空字符串"}')
    rows = doc.get('files')
    if not isinstance(rows, list) or not 0 < len(rows) < _MAX_FILES:
        raise ValueError('清单文件数量无效')
    files = {}
    aliases = {'manifest.json': 'manifest.json'}
    total = len(raw)
    for item in rows:
        if not isinstance(item, dict) or type(item.get('bytes')) is not int or not 0 <= item['bytes'] <= _MAX_MEMBER:
            raise ValueError('清单文件记录或大小无效')
        path = _relative(item.get('path'))
        _digest(item.get('sha256'), path)
        # 同时检查上级目录的拼写和文件/目录冲突，避免大小写不敏感文件系统合并路径。
        for parent in Path(path).parents[:-1]:
            folder = parent.as_posix()
            key = normalize('NFC', folder).casefold()
            if aliases.setdefault(key, folder + '/') != folder + '/':
                raise ValueError(f'目录名称冲突 {folder}')
        key = normalize('NFC', path).casefold()
        if key in aliases:
            raise ValueError(f'清单路径重复或冲突 {path}')
        aliases[key] = path
        files[path] = item
        total += item['bytes']
    if total > _MAX_TOTAL:
        raise ValueError('清单总大小越界')
    return doc, files, total


def _check_tree(root, files):
    pending = set(files) | {'manifest.json'}
    folders = {p.as_posix() for path in files for p in Path(path).parents[:-1]}
    todo = [root]
    while todo:
        for path in todo.pop().iterdir():
            key = path.relative_to(root).as_posix()
            if key in folders:
                _stat(path, directory=True)
                todo.append(path)
            elif key in pending:
                pending.remove(key)
                if key == 'manifest.json':
                    continue  # 已按外部摘要核对原始字节。
                item = files[key]
                if _stat(path).st_size != item['bytes']:
                    raise ValueError(f'文件大小不符 {path}')
                digest = sha256()
                with path.open('rb') as stream:
                    for block in iter(lambda: stream.read(256 * 1024), b''):
                        digest.update(block)
                if digest.hexdigest() != item['sha256']:
                    raise ValueError(f'文件 SHA-256 不符 {path}')
            else:
                raise ValueError(f'未登记的文件或目录 {path}')
    if pending:
        raise ValueError(f'清单文件缺失 {min(pending)}')


def _check_core(core, doc, *, engine=__version__):
    raw = _read(core / 'manifest.json', _MAX_MANIFEST)
    meta, files, _ = _manifest(raw, doc['coreManifestSha256'], engine=engine)
    if doc['engineVersion'] != meta['engineVersion']:
        raise ValueError('案例与 Core 的引擎版本不匹配')
    protocol = meta.get('protocolVersion', 1)
    if type(protocol) is not int or protocol != 1 or _CORE_FILES - files.keys():
        raise ValueError('核心包协议不符或缺少运行文件')
    for module in doc['modules']:
        prefix = f'proteus_compose/{module}'.lower()
        if any(path.lower() == prefix + '.py' or path.lower().startswith(prefix + '/') for path in files):
            raise ValueError(f'核心包与案例模块同名 {module}')
    _check_tree(core, files)


def _module(name):
    return isinstance(name, str) and name != '__init__' and re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]*', name)


def _entry(doc, files):
    entry = doc.get('entry')
    common = 'scripts/review_case.py'
    legacy = doc.get('legacy', entry != common)
    if (files.get('review.py', {}).get('source') != 'generated' or not isinstance(entry, str)
            or entry not in files or type(legacy) is not bool or type(doc.get('pixels', False)) is not bool):
        raise ValueError('案例复判入口缺失或无效')
    if legacy:
        if (entry != f"scripts/review_{doc['case']}.py" or entry == common or 'reviewer' in doc
                or files[entry].get('source') != 'published'):
            raise ValueError('独立复判入口未登记为原件')
    else:
        reviewer = doc.get('reviewer')
        if (entry != common or doc.get('pixels') or not _module(reviewer) or reviewer == 'review_case'
                or f'scripts/{reviewer}.py' not in files):
            raise ValueError('未登记的复判模块')
    modules = doc.get('modules')
    if (not isinstance(modules, list) or not all(map(_module, modules))
            or len(set(modules)) != len(modules)
            or {f'proteus_compose/{m}.py' for m in modules} != {
                p for p in files if p.casefold().startswith('proteus_compose/')}):
        raise ValueError('案例模块登记不符')


def _published(doc, files):
    # 本地案例把判据移入 scripts/，锁定摘要仍按组装前的原始路径排序。
    originals = {}
    for path, item in files.items():
        source = item.get('source')
        if source not in ('published', 'development', 'generated'):
            raise ValueError(f'未知文件来源 {path}')
        if 'sourcePath' in item and (source != 'published' or 'reviewer' not in doc
                                     or item['sourcePath'] != f"{doc['reviewer']}.py"
                                     or path != 'scripts/' + item['sourcePath']):
            raise ValueError(f'案例原始路径映射错误 {path}')
        if source == 'published':
            original = item.get('sourcePath', path)
            if original in originals:
                raise ValueError(f'案例原始路径重复 {original}')
            originals[original] = item['sha256']
    text = ''.join(f'{originals[key]}  {key}\n' for key in sorted(originals))
    if not text or sha256(text.encode()).hexdigest() != doc['publishedSha256']:
        raise ValueError('案例原件清单 SHA-256 不符')


def _case(raw, name, row, *, engine=__version__):
    doc, files, total = _manifest(raw, row['manifestSha256'], engine=engine)
    _digest(doc.get('coreManifestSha256'), 'coreManifestSha256')
    if doc.get('case') != name or row.get('id', name) != name or doc.get('publishedSha256') != row['publishedSha256']:
        raise ValueError('案例编号或原件摘要与发行记录不符')
    if 'version' in doc and (not isinstance(doc['version'], str) or not doc['version'].strip()):
        raise ValueError('案例版本无效')
    for key in ('coreManifestSha256', 'publishedRevision', 'engineVersion', 'case', 'entry', 'version', 'modules',
                'legacy', 'pixels'):
        if key in row and row[key] != doc.get(key):
            raise ValueError(f'发行记录 {key} 不符')
    if row.get('files', len(files) + 1) != len(files) + 1 or row.get('bytes', total) != total:
        raise ValueError('发行文件数量或大小不符')
    _entry(doc, files)
    _published(doc, files)
    return doc, files, total


def _receipt(name, row):
    record = {'kind': 'proteus-compose.case', 'formatVersion': 1, 'case': name, 'row': row}
    body = json.dumps(record, sort_keys=True, allow_nan=False).encode()
    record['sha256'] = sha256(body).hexdigest()
    raw = (json.dumps(record, sort_keys=True, allow_nan=False, indent=2) + '\n').encode()
    if len(raw) > _MAX_RECEIPT:
        raise ValueError('安装收据过大')
    return raw


def _managed(slot):
    _stat(slot, directory=True)
    raw = _read(slot / 'receipt.json', _MAX_RECEIPT)
    row = _release(_document(raw).get('row'))
    if _receipt(slot.name, row) != raw:
        raise ValueError(f'非受管案例或收据已变动 {slot}')
    _stat(slot / 'package', directory=True)
    return row


@locked
def candidates(store: Path) -> list[str]:
    """枚举占用合法编号的槽位，包括缺收据、非目录和断链，供逐项诊断。"""
    root = _root(store)
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir() if _ID.fullmatch(p.name) and not _DEVICE.fullmatch(p.name))


@locked
def installed(store: Path) -> list[str]:
    """仅列出有有效收据和包目录的案例，完整性由 verify 单独检查。"""
    names = []
    for name in candidates(store):
        try:
            _managed(store / name)
        except (ValueError, OSError):
            continue
        names.append(name)
    return names


def _separate(store, name, core):
    slot = store / validate_id(name)
    if store.is_relative_to(core) or core.is_relative_to(slot):
        raise ValueError('案例存储必须与核心目录分开')
    return slot


def _result(slot, row, doc, total):
    return {'case': slot.name, 'path': str(slot / 'package'), 'row': row, 'files': len(doc['files']) + 1,
            'bytes': total, 'coreManifestSha256': doc['coreManifestSha256'], 'manifestSha256': row['manifestSha256'],
            'publishedSha256': row['publishedSha256'], 'zipSha256': row['zipSha256']}


def _inspect(slot, core=None):
    row = _managed(slot)
    if {p.name for p in slot.iterdir()} != {'receipt.json', 'package'}:
        raise ValueError(f'安装目录含未登记内容 {slot}')
    package = slot / 'package'
    # 旧安装可脱离旧引擎核对收据、入口、原件与完整文件树。执行和新装仍要求当前引擎。
    doc, files, total = _case(_read(package / 'manifest.json', _MAX_MANIFEST), slot.name, row,
                              engine=__version__ if core is not None else None)
    if core is not None:
        _check_core(core, doc)
    _check_tree(package, files)
    return dict(_result(slot, row, doc, total), manifest=doc)


@locked
def inspect(store: Path, name: str) -> dict:
    """只检查本地安装的内容，结果不代表当前 Core 可执行该案例。"""
    return _inspect(_root(store) / validate_id(name))


@locked
def verify(store: Path, name: str, core: Path) -> dict:
    core = _root(core)
    return _inspect(_separate(_root(store), name, core), core)


def _members(bundle, name):
    if len(bundle.infolist()) > _MAX_FILES:
        raise ValueError('ZIP 文件数量越界')
    members = {}
    total = 0
    for info in bundle.infolist():
        prefix, _, path = info.filename.partition('/')
        if (prefix != name or info.orig_filename != info.filename or _relative(path) in members
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                or info.external_attr & (0x10 | stat.FILE_ATTRIBUTE_REPARSE_POINT)
                or info.flag_bits & 1 or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
            raise ValueError(f'ZIP 条目无效、重复或含链接 {info.orig_filename!r}')
        total += info.file_size
        if info.file_size > _MAX_MEMBER or total > _MAX_TOTAL:
            raise ValueError('ZIP 解压大小越界')
        members[path] = info
    if 'manifest.json' not in members or members['manifest.json'].file_size > _MAX_MANIFEST:
        raise ValueError('ZIP 缺少有效清单')
    return members


def _vacant(slot):
    try:
        slot.lstat()
    except FileNotFoundError:
        return
    raise FileExistsError(f'已有同名目录或文件，保留原件 {slot}')


def _extract(bundle, members, files, manifest, receipt, slot):
    # 在最近的现有目录内暂存。即使首装时校验失败，也不创建空的存储目录。
    parent = next(p for p in slot.parents if p.exists())
    with TemporaryDirectory(dir=parent, prefix='.install-') as tmp:
        stage = Path(tmp) / slot.name
        package = stage / 'package'
        package.mkdir(parents=True)
        (stage / 'receipt.json').write_bytes(receipt)
        (package / 'manifest.json').write_bytes(manifest)
        for path in files:
            target = package / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(members[path]) as src, target.open('xb') as dest:
                for block in iter(lambda: src.read(256 * 1024), b''):
                    dest.write(block)
        _check_tree(package, files)
        slot.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _vacant(slot)
        stage.rename(slot)


@locked
def install(store: Path, name: str, archive: Path, row: dict, core: Path, *, expected_core=None) -> dict:
    store, core = _root(store), _root(core)
    slot = _separate(store, name, core)
    _vacant(slot)
    receipt = _receipt(name, _release(row))
    # 一次读取有上限的压缩包，校验和解压使用同一份字节。
    raw = _read(_root(archive.parent) / archive.name, row['zipBytes'])
    if len(raw) != row['zipBytes'] or sha256(raw).hexdigest() != row['zipSha256']:
        raise ValueError('ZIP 大小或 SHA-256 与发行记录不符')
    try:
        with ZipFile(BytesIO(raw)) as bundle:
            members = _members(bundle, name)
            manifest = bundle.read(members['manifest.json'])
            doc, files, total = _case(manifest, name, row)
            if expected_core is not None and doc['coreManifestSha256'] != expected_core:
                raise ValueError('案例 ZIP 与发行清单绑定的 Core 不匹配')
            if (members.keys() != files.keys() | {'manifest.json'}
                    or any(members[p].file_size != f['bytes'] for p, f in files.items())):
                raise ValueError('ZIP 文件集合或大小与清单不符')
            _check_core(core, doc)
            _extract(bundle, members, files, manifest, receipt, slot)
    except (BadZipFile, EOFError, NotImplementedError, zlib.error) as exc:
        raise ValueError(f'无效案例 ZIP {exc}') from exc
    return _result(slot, row, doc, total)


@locked
def remove(store: Path, name: str) -> dict:
    """核对整份安装后移出索引。原位置空闲时将 backupPath 改回 restorePath 即可恢复。"""
    slot = _root(store) / validate_id(name)
    _inspect(slot)
    backup = slot.with_name(f'.removed-{name}-{uuid4().hex}')
    _vacant(backup)
    slot.rename(backup)
    return {'case': name, 'removed': True, 'backupPath': str(backup), 'restorePath': str(slot)}
