"""Develop trusted local plugins without publishing them to the user's plugin home."""
import json
import shutil
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.core.artifacts import atomic_writer
from scripts.plugins import discovery, manager


EXAMPLE = Path(__file__).resolve().parents[2] / 'references/lab-log'


def _destination(path, source=None):
    path = Path(path).expanduser()
    if path.is_symlink():
        raise ValueError(f'输出路径是符号链接 {path}')
    path = path.resolve()
    for root in (discovery.GUI_ROOT, discovery.home() / 'plugins', source):
        if root is None:
            continue
        # On case-insensitive volumes an alternate spelling can still select the source.
        if path.is_relative_to(root.resolve()) or (root.exists() and any(
                ancestor.exists() and ancestor.samefile(root) for ancestor in (path, *path.parents))):
            raise ValueError(f'输出路径与插件源或安装目录重叠，请用 -o 指定其他位置 {path}')
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError(f'输出路径需要独立的普通文件 {path}')
    return path


def create(name, output=None):
    if not discovery._valid_id(name):
        raise ValueError('插件 ID 应以小写字母开头，只含小写字母、数字、短横线或下划线，'
                         '最多 64 个字符，不能使用 components 或 vendor')
    if (discovery.GUI_ROOT / name / 'plugin.json').exists():
        raise ValueError(f'{name} 是内置插件，请使用其他 ID')
    target = Path(output or name).expanduser()
    if target.exists() or target.is_symlink():
        raise ValueError(f'目标已存在 {target}')
    target = _destination(target)
    manifest = discovery.read_plugin(EXAMPLE).data
    prefix = name.replace('-', '_')
    caption = prefix + '_caption'
    manifest.update(id=name, name=name)
    manifest['views'][0]['options'] = ['width', caption]
    manifest['option_groups'][0].update(name=f'Plugin_{prefix}', heading=name,
                                        fields=[dict(name=caption, help='记录标题')])
    entry = (EXAMPLE / 'plugin.py').read_text(encoding='utf-8')
    entry = entry.replace('log_caption', caption).replace('实验记录', name)
    target.mkdir(parents=True)
    try:
        (target / 'plugin.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        (target / 'plugin.py').write_text(entry, encoding='utf-8')
        shutil.copyfile(EXAMPLE / 'index.html', target / 'index.html')
    except BaseException:
        shutil.rmtree(target)
        raise
    return dict(id=name, version=manifest['version'], path=str(target))


def _exclude(parts):
    return (any(part.startswith('.') or part in ('__MACOSX', '__pycache__') for part in parts)
            or parts[-1].lower().endswith(('~', '.tmp', '.swp', '.bak', '.zip', '-preview.png')))


def _archive(root, stream):
    with zipfile.ZipFile(stream, 'w') as archive:
        for path in sorted(root.rglob('*')):
            if path.is_dir():
                continue
            # Fixed timestamps and permissions keep archives independent of the checkout.
            item = zipfile.ZipInfo(path.relative_to(root).as_posix(), (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            with path.open('rb') as source, archive.open(item, 'w') as output:
                shutil.copyfileobj(source, output)
    if stream.tell() > manager.MAX_INPUT_BYTES:
        raise ValueError('插件压缩包过大')


def prepare(command, source, output=None):
    source = manager._local_source(source).absolute()
    disabled = discovery.disabled_ids()
    with tempfile.TemporaryDirectory(prefix='snip-plugin-') as folder:
        work = Path(folder).resolve()
        if work.is_relative_to(source.resolve()):
            raise ValueError('插件源与临时目录重叠')
        candidate = manager._stage(source, work / 'package', exclude=_exclude if command == 'pack' else None)
        name = candidate.id
        manager._upgrade(candidate, discovery.home() / 'plugins' / name, disabled)
        checking = disabled - {name}
        plugins = discovery.discover(extra=candidate, disabled=checking)
        discovery.validate_enabled(plugins, checking)
        if command != 'validate':
            suffix = '.png' if command == 'build' else '.zip'
            default = f'{name}-preview.png' if command == 'build' else f'{name}.zip'
            target = _destination(output or default, source)
            if target.suffix.lower() != suffix:
                raise ValueError(f'输出文件名应以 {suffix} 结尾')

        # The child sees a second copy, so import-time side effects never enter the archive.
        probe = [Path(__file__).resolve(), name] if command == 'build' else None
        report = manager._preflight(work, plugins, checking, name, isolated=True, command=probe)
        result = dict(id=name, version=candidate.version, path=str(source), views=report['views'])
        if command == 'validate':
            return result
        with atomic_writer(_destination(target, source)) as stream:
            if command == 'build':
                with (work / 'preview.png').open('rb') as preview:
                    shutil.copyfileobj(preview, stream)
                result.update(width=report['width'], height=report['height'])
            else:
                _archive(candidate.path, stream)
        return {**result, 'output': str(target)}


def _preview(name):
    try:
        with redirect_stdout(sys.stderr):
            from scripts.plugins.runtime import check_plugin
            report = check_plugin(name, render=True, preview=Path.cwd() / 'preview.png')
    except (Exception, SystemExit) as exc:
        print(json.dumps(dict(ok=False, error=f'{name} 试绘失败，{str(exc) or type(exc).__name__}')))
        return 2
    print(json.dumps(dict(ok=True, **report)))
    return 0


if __name__ == '__main__':
    raise SystemExit(_preview(sys.argv[1]))
