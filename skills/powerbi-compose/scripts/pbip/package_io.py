"""交付 ZIP 的路径、清单、流式读写及新目录保护。"""
from __future__ import annotations

import json
import shutil
import stat
import tempfile
from pathlib import Path
from unicodedata import normalize
from zipfile import ZIP_DEFLATED, ZipFile

from .fingerprints import fingerprint
from .publish import _kind
from .readback import _json
from .validation import _name


def relative(name):
    if not isinstance(name, str):
        raise ValueError('需要包内相对路径')
    for part in name.split('/'):
        _name(part, '包内路径', path=True)
        if part.lower() == '.pbi' or part.lower().endswith('.work'):
            raise ValueError(f'禁止打包缓存或工作目录 {name}')
    return name


def _paths(names):
    seen, folders = {}, {}
    for name in names:
        parts = relative(name).split('/')
        for i in range(1, len(parts) + 1):
            path = '/'.join(parts[:i])
            key = normalize('NFC', path).casefold()
            if key in seen or (key in folders and (path != folders[key] or i == len(parts))):
                raise ValueError(f'重复名称或路径冲突 {name}')
            (seen if i == len(parts) else folders)[key] = path


def inventory(root):
    files = {}
    for path in sorted(root.rglob('*')):
        if _kind(path) == 'file':
            files[path.relative_to(root).as_posix()] = path
    _paths(files)
    return files


def check_inventory(root):
    if _kind(root) != 'dir':
        raise ValueError(f'需要解包目录 {root}')
    paths = inventory(root)
    if 'manifest.json' not in paths:
        raise ValueError('缺少 manifest.json')
    manifest = _json(paths.pop('manifest.json'))
    files = manifest.get('files')
    if manifest.get('version') != 1 or not isinstance(files, dict) or 'README.md' not in files:
        raise ValueError('交付清单格式错误')
    _paths(files)
    errors = []
    for name in sorted(paths.keys() | files.keys()):
        if name not in files:
            errors.append(f'未登记文件 {name}')
        elif name not in paths or files[name] != fingerprint(paths[name]):
            reason = '缺失' if name not in paths else '字节数或 SHA-256 不符'
            errors.append(f'{name} {reason}')
    return paths, errors


def extract(archive, out):
    with ZipFile(archive) as z:
        entries = z.infolist()
        _paths(item.orig_filename for item in entries)
        for item in entries:
            mode = item.external_attr >> 16
            if (item.filename != item.orig_filename or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
                    or item.flag_bits & 1 or item.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError(f'不支持的 ZIP 条目 {item.filename}')
        if 'manifest.json' not in z.namelist():
            raise ValueError('缺少 manifest.json')
        out.mkdir(parents=True, exist_ok=False)
        try:
            for item in entries:
                target = out / item.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
        except Exception:
            shutil.rmtree(out)
            raise


def write_package(out, files, readme, inspect):
    if out.suffix.lower() != '.zip' or out.exists() or out.is_symlink():
        raise ValueError('交付包必须使用新的 .zip 路径')
    _paths([*files, 'README.md', 'manifest.json'])
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        note = folder / 'README.md'
        note.write_text(readme, encoding='utf-8')
        files = {**files, note.name: note}
        manifest = {'version': 1, 'files': {k: fingerprint(v) for k, v in files.items()}}
        archive = folder / 'bundle.zip'
        with ZipFile(archive, 'x', compression=ZIP_DEFLATED) as z:
            for name, path in sorted(files.items()):
                z.write(path, name)
            z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        extracted = folder / '异地 复验.1'
        extract(archive, extracted)
        result = inspect(extracted)
        if result['passed']:
            out.hardlink_to(archive)
        return result
