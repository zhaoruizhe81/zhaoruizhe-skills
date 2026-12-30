"""Install the runtime files of snippet-to-image, or restore a verified backup."""
import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAME = 'snippet-to-image'
FILES = {'SKILL.md', 'requirements.txt', 'requirements-gui.txt'}
DIRECTORIES = {'agents', 'references', 'scripts', 'gui'}
CACHES = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.DS_Store'}
REGISTRIES = {'skill', 'skills'}


def default_target():
    return Path.home() / '.config/opencode/skills' / NAME


def checked(path):
    path = path.expanduser().absolute()
    if '..' in path.parts:
        raise ValueError(f'请使用不含 .. 的路径 {path}')
    # macOS supplies TMPDIR under /var, a system alias for /private/var.
    if sys.platform == 'darwin' and len(path.parts) > 2 and path.parts[1] in {'var', 'tmp'}:
        path = Path('/private', *path.parts[1:])
    for part in (*reversed(path.parents), path):
        if part.is_symlink():
            raise ValueError(f'路径含符号链接 {part}')
    return path


def inside(path, parent):
    # macOS volumes commonly treat differently cased names as the same path.
    return Path(str(path).casefold()).is_relative_to(str(parent).casefold())


def work_parent(target):
    if (target.name.casefold() in REGISTRIES or inside(target, ROOT) or target.is_mount() or
            any(inside(p, target) for p in (default_target().parent, Path.cwd(), ROOT))):
        raise ValueError(f'危险目标 {target}')
    # Keep every backup and staging SKILL.md outside recursive skill discovery.
    for parent in reversed(target.parents):
        if parent.name.casefold() in REGISTRIES:
            return parent.parent
    return target.parent


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def inventory(root, *, development=False):
    """Include empty directories and caches, never follow links or open devices."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError(f'需要普通目录 {root}')
    entries = {}

    def visit(folder):
        for item in folder.iterdir():
            if development and folder == root and item.name not in FILES | DIRECTORIES:
                continue
            key = item.relative_to(root).as_posix()
            mode = item.lstat().st_mode
            if stat.S_ISDIR(mode):
                entries[key] = None
                visit(item)
            elif stat.S_ISREG(mode):
                entries[key] = digest(item)
            else:
                raise ValueError(f'发现符号链接或特殊文件 {item}')

    visit(root)
    return entries


def runtime(entries):
    return {key: value for key, value in entries.items()
            if CACHES.isdisjoint(key.split('/')) and not key.endswith(('.pyc', '.pyo'))}


def validate_names(entries):
    extra = {key for key in entries if '/' not in key} - FILES - DIRECTORIES
    if extra:
        raise ValueError(f'存在未知顶层内容 {sorted(extra)}')


def validate_skill(root, entries, *, development=False):
    validate_names(entries)
    if not entries.get('SKILL.md') or not entries.get('scripts/render_snippet.py'):
        raise ValueError(f'缺少技能说明或渲染入口 {root}')
    lines = (root / 'SKILL.md').read_text(encoding='utf-8-sig').splitlines()
    if lines[:1] != ['---'] or '---' not in lines[1:] or f'name: {NAME}' not in lines[1:lines.index('---', 1)]:
        raise ValueError(f'技能名称与 {NAME} 不符 {root}')
    for key in FILES | DIRECTORIES:
        if development or key in entries:
            if key not in entries or (entries[key] is None) != (key in DIRECTORIES):
                raise ValueError(f'发布文件缺失或类型不符 {root / key}')


def release(restore):
    if restore is None:
        source = ROOT
        files = runtime(inventory(source, development=True))
        known = set(files)
    else:
        source = checked(restore / 'original')
        manifest = checked(restore / 'backup.json')
        if not manifest.is_file():
            raise ValueError(f'缺少备份清单 {manifest}')
        saved = json.loads(manifest.read_text(encoding='utf-8'))
        original = inventory(source)
        if (not isinstance(saved, dict) or saved.get('original') != original or
                not isinstance(saved.get('installed'), list) or not all(isinstance(k, str) for k in saved['installed'])):
            raise ValueError(f'备份清单或内容已变化 {restore}')
        files = runtime(original)
        known = set(saved['installed']) | files.keys()
    validate_skill(source, files, development=restore is None)
    return source, files, known


def copy_release(source, files, stage):
    stage.mkdir(mode=0o700)
    directories = ['.']
    for key, value in sorted(files.items()):
        if value is None:
            (stage / key).mkdir(mode=0o700)
            directories.append(key)
        else:
            shutil.copy2(source / key, stage / key, follow_symlinks=False)
    if inventory(stage) != files:
        raise ValueError(f'复制校验失败，源文件可能已变化 {source}')
    # Finish children first so creating them cannot reset their parent's mtime.
    for key in reversed(directories):
        info = (source / key).lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f'源目录已变化 {source / key}')
        folder = stage / key
        folder.chmod(info.st_mode & 0o777)
        os.utime(folder, ns=(info.st_atime_ns, info.st_mtime_ns))


def restrict_directories(stage, previous, before, files):
    # Respect local restrictions even if permissions changed during backup.
    common = {k for k in before.keys() & files.keys() if before[k] is None and files[k] is None}
    for key in [*sorted(common, reverse=True), '.']:
        folder = stage / key
        mode = folder.lstat().st_mode & 0o777
        restricted = mode & (previous / key).lstat().st_mode
        if restricted != mode:
            folder.chmod(restricted)


def save_backup(target, before, files, backup_dir):
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-'), dir=backup_dir))
    try:
        shutil.copytree(target, backup / 'original', symlinks=True)
        if inventory(backup / 'original') != before:
            raise ValueError('备份校验失败，目标可能已变化')
        data = {'original': before, 'installed': sorted(files)}
        (backup / 'backup.json').write_text(json.dumps(data, sort_keys=True), encoding='utf-8')
    except BaseException:
        shutil.rmtree(backup)
        raise
    print(f'备份目录（--restore） {backup}', flush=True)
    return backup


def current(target, *, checking=False):
    checked(target)
    if not target.exists():
        return None
    if not checking:
        # Reject unrelated directories before traversing or reading their files.
        validate_names(runtime({p.name: None for p in target.iterdir()}))
    return inventory(target)


def publish(source, files, target, before, parent, backup_dir):
    target.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=f'.{NAME}-', dir=parent))
    stage, old = scratch / 'new', scratch / 'old'
    try:
        copy_release(source, files, stage)
        if before:
            save_backup(target, before, files, backup_dir)
        if current(target) != before:
            raise ValueError(f'切换前目标已变化 {target}')
        if before:
            os.rename(target, old)
        try:
            # Catch writes made after the preflight read, including during rename.
            if before and inventory(old) != before:
                raise ValueError(f'切换时目标已变化 {target}')
            if before is not None:
                restrict_directories(stage, old if before else target, before, files)
            os.rename(stage, target)
        except BaseException:
            if before:
                try:
                    os.rename(old, target)
                except OSError as error:
                    raise ValueError(f'自动恢复失败，原目录保留在 {old}，{error}') from error
            raise
        if before:
            shutil.rmtree(old)
    finally:
        # Never remove a displaced original if rollback itself failed.
        if not os.path.lexists(old):
            shutil.rmtree(scratch)


def run(args):
    target = checked(args.target)
    parent = work_parent(target)
    for path in (args.expect, args.restore):
        if path and (inside(checked(path), target) or inside(target, checked(path))):
            raise ValueError(f'副本与目标重叠 {path}')
    source, files, known = release(args.restore)
    before = current(target, checking=args.check)
    present = runtime(before or {})
    changed = sorted(k for k in files.keys() & present.keys() if files[k] != present[k])
    missing = sorted(files.keys() - present.keys())
    extra = sorted(present.keys() - files.keys())
    print(f'目标 {target}')
    for label, paths in [('缺少', missing), ('变化', changed), ('多余', extra)]:
        if paths:
            print(f'{label} {len(paths)} 项  {", ".join(paths)}')
    if args.check:
        if files == present:
            print('文件一致')
        return int(files != present)
    if before:
        validate_skill(target, present)
    if args.expect:
        expected = current(checked(args.expect))
        if before is None or expected is None or runtime(expected) != present:
            raise ValueError('目标与 --expect 旧副本不一致，已停止')
    elif present.keys() - known:
        raise ValueError('目标含未知文件，如确认是旧版文件，请用 --expect 指定旧副本')
    if files == present:
        print('文件一致，无需操作')
        return 0
    backup_dir = checked(args.backup_dir or parent / f'{NAME}-backups')
    if (any(p.casefold() in REGISTRIES for p in backup_dir.parts) or
            any(p and inside(backup_dir, checked(p)) for p in (target, ROOT, args.expect, args.restore))):
        raise ValueError(f'备份目录须位于技能注册目录、目标及源目录之外 {backup_dir}')
    if not args.apply:
        if before:
            print(f'备份将写入 {backup_dir}')
        print('仅预演，添加 --apply 执行')
        return 0
    publish(source, files, target, before, parent, backup_dir)
    print(f'{"已回退" if args.restore else "已安装"} {target}')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='发布 snippet-to-image 运行文件。默认仅预演，不联网，不安装依赖。',
        allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''在开发目录运行，按需替换目标和旧副本路径。每次更新或回退会打印独立备份路径。
  target="$HOME/.config/opencode/skills/snippet-to-image"
  python3 -B tools/install.py --target "$target"
  python3 -B tools/install.py --target "$target" --expect /path/to/old-copy --apply
  python3 -B tools/install.py --target "$target" --check
  python3 -B tools/install.py --target "$target" --restore /path/to/backup --apply
备份内 original/ 保留原目录及缓存。安装、对比和回退均忽略缓存。''')
    parser.add_argument('--target', type=Path, default=default_target(),
                        help='目标目录，默认 %(default)s')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true', help='执行安装或回退')
    mode.add_argument('--check', action='store_true', help='只读核对发布文件，存在差异时退出码为 1')
    parser.add_argument('--restore', type=Path, help='从工具打印的备份目录回退，默认预演')
    parser.add_argument('--backup-dir', type=Path, help='备份父目录，默认在 skills 同级的 snippet-to-image-backups 下')
    parser.add_argument('--expect', type=Path, help='仅当目标与指定的独立旧副本一致时更新，允许移除该副本中的旧版文件')
    args = parser.parse_args(argv)
    if args.check and (args.expect or args.restore):
        parser.error('--check 只对照开发目录，请单独使用')
    try:
        return run(args)
    except (OSError, ValueError) as error:
        print(f'错误 {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
