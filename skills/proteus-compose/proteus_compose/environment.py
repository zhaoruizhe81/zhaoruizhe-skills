"""Compare machine-independent input names and actual host/tool identities. No installation."""

import hashlib
from importlib import metadata
import os
from pathlib import Path
import platform
import re
import sys

from .command_registry import add_command, desktop_arg
from .evidence_io import ROOT, canonical, digest, fingerprint
from .validation import read_json, require


def register(sub):
    p = add_command(sub, 'environment')
    p.add_argument('--lock', type=Path, help='与已有的环境回执逐项核对')
    p.add_argument('--compiler', type=Path, help='编译器可执行文件')
    p.add_argument('--sim', type=Path, help='uCsim 文件，默认读取 UCSIM_51')
    desktop_arg(p)
    p.add_argument('--library', type=Path, help='器件库目录，默认 PROTEUS_HOME/DATA/LIBRARY')
    p.add_argument('--package', action='append', default=[], help='必须存在的 Python 发行包，可重复')
    p.add_argument('--file', action='append', default=[], metavar='NAME=PATH', help='额外输入，如链接脚本，可重复')
    p.add_argument('-o', '--output', type=Path, help='新 JSON 文件')


def identity(path):
    # A lock is also useful for DLLs, static libraries and large compiler binaries.
    h = hashlib.sha256()
    with path.open('rb') as f:
        before = os.fstat(f.fileno())
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
        after = path.stat()
    require(os.path.samestat(before, after) and before.st_mtime_ns == after.st_mtime_ns and
            before.st_size == after.st_size, f'读取期间文件改变 {path.name}')
    return dict(sha256=h.hexdigest(), bytes=after.st_size)


def _binary_version(path):
    if sys.platform == 'win32':
        try:
            import win32api
        except ImportError:
            return None
        try:
            info = win32api.GetFileVersionInfo(str(path), '\\')
        except win32api.error:
            return None
        words = [info['FileVersionMS'], info['FileVersionLS']]
        return '.'.join(str(n) for word in words for n in (word >> 16, word & 65535))
    return None


def _files(args):
    yield 'python', Path(sys.executable)
    if (ROOT / 'manifest.json').is_file():
        yield 'core', ROOT / 'manifest.json'
    home = Path(os.environ['PROTEUS_HOME']) if os.environ.get('PROTEUS_HOME') else None
    pds = args.pds or (home / 'BIN/PDS.EXE' if home else None)
    sim = args.sim or os.getenv('UCSIM_51')
    for key, value in (('proteus', pds), ('compiler', args.compiler), ('ucsim', sim)):
        if value:
            yield key, Path(value)
    library = args.library or (home / 'DATA/LIBRARY' if home else None)
    if library:
        files = sorted(p for p in library.iterdir() if p.suffix.lower() in ('.lib', '.idx'))
        if not any(p.suffix.lower() == '.lib' for p in files):
            raise FileNotFoundError('未发现 .LIB 器件库')
        for path in files:
            yield 'library/' + path.name.casefold(), path
    for entry in args.file:
        key, eq, name = entry.partition('=')
        require(eq and name and re.fullmatch(r'[a-zA-Z0-9_.-]+', key), '--file 需要 NAME=PATH')
        yield 'file/' + key, Path(name)


def collect(args):
    items = {'system': dict(os=platform.system(), release=platform.release(), arch=platform.machine()),
             'interpreter': dict(implementation=sys.implementation.name, version=platform.python_version(),
                                 abi=sys.implementation.cache_tag)}
    for key, path in _files(args):
        require(key not in items, f'重复环境标识 {key}')
        if not path.is_file():
            raise FileNotFoundError(str(path))
        items[key] = identity(path)
        if key in ('proteus', 'compiler', 'ucsim'):
            items[key]['version'] = _binary_version(path)
    required = set()
    for name in args.package:
        require(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*', name), f'发行包名称无效 {name}')
        required.add(re.sub('[-_.]+', '-', name).lower())
    for name in sorted(required | {'pillow', 'unicorn', 'pywin32'}):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if name in required:
                raise FileNotFoundError('缺少 Python 发行包 ' + name)
            items['package/' + name] = None
        else:
            record = dist.read_text('RECORD')
            items['package/' + name] = dict(version=dist.version,
                                             recordSha256=hashlib.sha256(record.encode()).hexdigest() if record else None)
    return dict(schemaVersion=1, items=items, sha256=fingerprint(items))


def compare(doc, lock):
    require(isinstance(doc, dict) and doc.get('protocolVersion') == 1 and doc.get('command') == 'environment'
            and doc.get('exitCode') == 0 and doc.get('status') == 'pass', '需要通过验收的 environment 回执')
    result = doc.get('result')
    ref = result.get('lock') if isinstance(result, dict) else None
    require(isinstance(ref, dict) and ref.get('schemaVersion') == 1 and isinstance(ref.get('items'), dict)
            and ref.get('sha256') == fingerprint(ref['items']), '基准环境记录不完整或摘要不符')
    before, after = ref['items'], lock['items']
    return [dict(name=k, expected=before.get(k), actual=after.get(k),
                 change='added' if k not in before else 'removed' if k not in after else 'changed')
            for k in sorted(before.keys() | after.keys())
            if k not in before or k not in after or canonical(before[k]) != canonical(after[k])]


def execute(args, report):
    report['stage'] = 'environment'
    lock = collect(args)
    changes = []
    if args.lock:
        report['inputs']['lock'] = digest(args.lock)
        changes = compare(read_json(args.lock), lock)
        require(report['inputs']['lock'] == digest(args.lock), '读取期间基准发生改变')
    report['result'] = dict(lock=lock, differences=changes, compared=bool(args.lock))
    report['checks'].update(inventory='pass', comparison=('fail' if changes else 'pass') if args.lock else 'untested',
                            execution='untested')
    if changes:
        report.update(stage='compare', error=f"环境不同，共 {len(changes)} 项，首项 {changes[0]['name']}")
        return 1
    report['stage'] = 'complete'
    return 0
