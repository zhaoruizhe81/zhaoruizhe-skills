"""按上次发布的文件清单重建单个 PBIP 工程。"""

import hashlib
import json
import re
import stat
from pathlib import Path
from shutil import rmtree
from unicodedata import normalize

from .fingerprints import digest_file as _digest
from .validation import IDENT_RE, _name


def _kind(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f'符号链接或重解析点 {path}')
    if stat.S_ISDIR(info.st_mode):
        return 'dir'
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f'非常规文件或硬链接 {path}')
    return 'file'


def _current(out, rel):
    path = out
    for part in Path(rel).parts[:-1]:
        path /= part
        kind = _kind(path)
        if kind is None:
            return None
        if kind != 'dir':
            raise ValueError(f'父路径被文件占用 {path}')
    kind = _kind(out / rel)
    if kind == 'dir':
        raise ValueError('文件路径已被目录占用')
    return _digest(out / rel) if kind else None


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('清单存在重复键或重复路径')
    return obj


def _inventory_digest(files):
    canonical = json.dumps(files, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _validate_files(name, files):
    rep, sem = f'{name}.Report', f'{name}.SemanticModel'
    pages, tables = f'{rep}/definition/pages', f'{sem}/definition/tables'
    required = {f'{name}.pbip', f'{rep}/.platform', f'{rep}/definition.pbir',
                f'{rep}/definition/report.json', f'{rep}/definition/version.json',
                f'{pages}/pages.json', f'{sem}/.platform', f'{sem}/definition.pbism',
                f'{sem}/definition/model.tmdl'}
    if not isinstance(files, dict) or not required.issubset(files):
        raise ValueError('清单缺少必要的工程文件')
    seen = set()
    for rel, digest in files.items():
        key = normalize('NFC', rel).casefold()
        if key in seen:
            raise ValueError(f'重复路径 {rel}')
        seen.add(key)
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError(f'SHA-256 无效 {rel}')
        if rel in required:
            continue
        # 只接受渲染器实际输出的路径形状，先按 POSIX 字符串检查，再交给本机 Path。
        if rel.startswith(tables + '/') and rel.endswith('.tmdl'):
            _name(rel[len(tables) + 1:-5], '表', path=True)
            continue
        if rel.startswith(pages + '/'):
            page, *tail = rel[len(pages) + 1:].split('/')
            if IDENT_RE.fullmatch(page) and tail == ['page.json']:
                continue
            if (len(tail) == 3 and tail[0] == 'visuals' and tail[2] == 'visual.json'
                    and f'{pages}/{page}/page.json' in files and IDENT_RE.fullmatch(page)):
                _name(tail[1], '视觉', path=True)
                continue
        raise ValueError(f'非本工程生成路径 {rel!r}')


def _previous(out, name, manifest):
    try:
        kind = _kind(out / manifest)
        if kind == 'dir':
            raise ValueError('清单路径被目录占用')
        if not kind:
            collisions = [s for s in (f'{name}.pbip', f'{name}.Report', f'{name}.SemanticModel')
                          if _kind(out / s)]
            if collisions:
                raise ValueError('同名工程没有清单，保留原件 ' + '、'.join(collisions))
            return {}, None
        raw = (out / manifest).read_bytes()
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or set(data) != {'version', 'project', 'files', 'filesSha256'}:
            raise ValueError('清单格式无效')
        if type(data['version']) is not int or data['version'] != 1 or data['project'] != name:
            raise ValueError('清单版本或项目名不符')
        _validate_files(name, data['files'])
        if data['filesSha256'] != _inventory_digest(data['files']):
            raise ValueError('文件列表校验失败')
        return data['files'], hashlib.sha256(raw).hexdigest()
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'清单 {manifest} 无法确认文件归属，{exc}。请用 --out 生成到新目录') from exc


def _page_conflicts(out, name, old, new):
    pages = f'{name}.Report/definition/pages'
    index = f'{pages}/pages.json'
    if not old or new[index] == old[index] or _current(out, index) is None:
        return
    for directory in (out / pages).iterdir():
        rel = directory.relative_to(out).as_posix()
        if _kind(directory) != 'dir':
            continue
        page = f'{rel}/page.json'
        if page not in old and _kind(directory / 'page.json'):
            yield f'{page} 为手工页，页面索引将变更'
        visuals = directory / 'visuals'
        if page in old and page not in new and _kind(visuals) == 'dir':
            for visual in visuals.iterdir():
                item = visual / 'visual.json'
                path = item.relative_to(out).as_posix()
                if path not in old and _kind(visual) == 'dir' and _kind(item):
                    yield f'{path} 为手工视觉，所属页面将删除'


def _plan(out, name, old, new):
    changes, conflicts = [], []
    entry = f'{name}.pbip'
    for rel in sorted(old.keys() | new.keys()):
        try:
            actual = _current(out, rel)
        except (ValueError, OSError) as exc:
            conflicts.append(f'{rel} {exc}')
            continue
        if actual is None and rel not in new:
            continue
        if actual != old.get(rel):
            reason = ('未登记的同名文件' if rel not in old else
                      '上次生成的文件缺失' if actual is None else '上次生成后已修改')
            conflicts.append(f'{rel} {reason}')
        elif actual != new.get(rel):
            changes.append(rel)
    try:
        conflicts.extend(_page_conflicts(out, name, old, new))
    except (ValueError, OSError) as exc:
        conflicts.append(f'检查手工页失败 {exc}')
    if conflicts:
        raise ValueError('重建冲突，未写入工程。请用 --out 生成到新目录并对照合并，'
                         '或从备份恢复上版后重试。\n' + '\n'.join(conflicts))
    # 入口最后重新发布，即使内容未变也要验证它没有被 Desktop 锁定。
    if entry in changes:
        changes.remove(entry)
    return changes + [entry]


def _apply(work, changes, old, new):
    out, backup = work.parent, work / 'previous'
    saved, written, created = [], [], []
    try:
        for rel in changes:
            if _current(out, rel) != old.get(rel):
                raise ValueError(f'发布期间文件发生变化 {rel}')
            if rel in old:
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                (out / rel).replace(backup / rel)
                saved.append(rel)
                if _current(backup, rel) != old[rel]:
                    raise ValueError(f'备份期间文件发生变化 {rel}')
        for rel in changes:
            if rel not in new:
                continue
            if _current(out, rel) is not None:
                raise ValueError(f'发布期间出现同名文件 {rel}')
            parent = out
            for part in Path(rel).parts[:-1]:
                parent /= part
                if not parent.exists():
                    parent.mkdir()
                    created.append(parent)
            (work / 'new' / rel).replace(out / rel)
            written.append(rel)
    except BaseException as failure:
        errors = []
        for rel in reversed(written):
            try:
                if _current(out, rel) != new[rel]:
                    raise ValueError('新文件已变化')
                (out / rel).unlink()
            except Exception as exc:
                errors.append(f'{rel} {exc}')
        for rel in reversed(saved):
            try:
                if _current(out, rel) is not None:
                    raise ValueError('恢复位置已占用')
                (backup / rel).replace(out / rel)
            except Exception as exc:
                errors.append(f'{rel} {exc}')
        for directory in reversed(created):
            try:
                directory.rmdir()
            except OSError:
                pass
        if errors:
            raise RecoveryNeeded(f'发布失败 {failure}，回滚未完成。备份 {backup}，待处理文件\n'
                                 + '\n'.join(errors)) from failure
        raise


class RecoveryNeeded(OSError):
    """必须保留工作目录以供人工恢复。"""


def publish(out: Path, name: str, render) -> None:
    _name(name, '项目', path=True)
    out.mkdir(parents=True, exist_ok=True)
    _kind(out)
    manifest = f'.{name}.pbipgen.json'
    # 独占目录同时充当发布锁和中断标记。旧备份永远不由新一轮发布清除。
    work = out / f'.pbipgen-{name}.work'
    try:
        work.mkdir()
    except FileExistsError as exc:
        raise ValueError(f'项目正在生成或上次发布中断，请核对 {work} 和其中的 previous 备份，'
                         '或用 --out 生成到新目录') from exc
    try:
        old, previous_digest = _previous(out, name, manifest)
        staged = work / 'new'
        render(staged)
        new = {p.relative_to(staged).as_posix(): _digest(p)
               for p in sorted(staged.rglob('*')) if p.is_file()}
        _validate_files(name, new)
        changes = _plan(out, name, old, new)
        data = {'version': 1, 'project': name, 'files': new, 'filesSha256': _inventory_digest(new)}
        text = json.dumps(data, ensure_ascii=False, indent=2)
        (staged / manifest).write_text(text + '\n', encoding='utf-8')
        if previous_digest:
            old[manifest] = previous_digest
        new[manifest] = _digest(staged / manifest)
        _apply(work, changes + [manifest], old, new)
    except RecoveryNeeded:
        raise
    except Exception as failure:
        # 遇到未预期的恢复错误，宁可保留工作目录也不要清除尚未回迁的原件。
        backup = work / 'previous'
        if backup.exists() and any(p.is_file() for p in backup.rglob('*')):
            raise RecoveryNeeded(f'请检查未恢复的备份 {backup}，发布失败 {failure}') from failure
        rmtree(work)
        raise
    pages = out / f'{name}.Report/definition/pages'
    for rel in set(changes) - new.keys():
        parent = (out / rel).parent
        while pages in parent.parents:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    rmtree(work)
