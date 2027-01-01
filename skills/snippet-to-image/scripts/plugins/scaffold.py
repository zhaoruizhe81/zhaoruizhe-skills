"""Develop trusted local plugins without publishing them to the user's plugin home."""
import json
import shutil
import tempfile
import zipfile
from dataclasses import replace
from pathlib import Path

from scripts.core.artifacts import atomic_writer
from scripts.plugins import discovery, manager


EXAMPLE = Path(__file__).resolve().parents[2] / 'references/lab-log'
_REGISTRATION = '''

def register(registry):
    from scripts.apps.registry import Template, ViewSpec

    template = Template({name!r}, {name!r}, 'renderWorkspace', configure, lambda request: (900, 14))
    registry.add(ViewSpec({name!r}, 'events', template, ('workspace',), ('width', {caption!r})))
    registry.application({name!r}, default='events')
'''
_SURFACE = '''from scripts.apps.surface import surface

SURFACES = {{{name!r}: surface({{'events': '#events'}})}}
'''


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


def manifest(source, *, check=False):
    """Rebuild only generated fields, using the same registration contract as the host."""
    from .declarations import GENERATED
    from .runtime import describe_external
    from .schema import validate_one

    root = manager._local_source(source)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('生成清单需要插件源码目录')
    target = _destination(root / 'plugin.json')
    plugin = discovery.read_plugin(root.resolve(), draft=True)
    if plugin.data.get('provider') != 'registry':
        raise ValueError('仅 registry 插件需要编译清单，configure 插件请使用 validate')
    if 'document' in plugin.data:
        raise ValueError('外接插件只支持窗口模板')
    data = {k: v for k, v in plugin.data.items() if k not in GENERATED}
    data.update(describe_external(plugin))
    validate_one(replace(plugin, data=data), [], {})
    changed = data != plugin.data
    if changed and check:
        raise ValueError(f'{plugin.id} 清单与注册信息不一致，请运行 snip plugin manifest "{source}"')
    if changed:
        content = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        if len(content) > 1024 * 1024:
            raise ValueError('插件清单超过 1 MiB')
        if discovery.read_plugin(root.resolve(), draft=True).data != plugin.data:
            raise ValueError(f'生成期间清单已变化 {target}')
        with atomic_writer(target) as stream:
            stream.write(content)
    return dict(id=plugin.id, path=str(target), changed=changed, views=len(data['views']))


def create(name, output=None, *, provider='registry'):
    if not discovery._valid_id(name):
        raise ValueError('插件 ID 应以小写字母开头，只含小写字母、数字、短横线或下划线，'
                         '最多 64 个字符，不能使用 components 或 vendor')
    if (discovery.GUI_ROOT / name / 'plugin.json').exists():
        raise ValueError(f'{name} 是内置插件，请使用其他 ID')
    target = Path(output or name).expanduser()
    if target.exists() or target.is_symlink():
        raise ValueError(f'目标已存在 {target}')
    target = _destination(target)
    data = discovery.read_plugin(EXAMPLE).data
    prefix = name.replace('-', '_')
    caption = prefix + '_caption'
    data.update(id=name, name=name, provider=provider)
    data['views'][0]['options'] = ['width', caption]
    data['option_groups'][0].update(name=f'Plugin_{prefix}', heading=name,
                                    fields=[dict(name=caption, help='记录标题')])
    entry = (EXAMPLE / 'plugin.py').read_text(encoding='utf-8')
    entry = entry.replace('log_caption', caption).replace('实验记录', name)
    if provider == 'registry':
        for key in ('views', 'components', 'default', 'targets'):
            data.pop(key)
        entry += _REGISTRATION.format(name=name, caption=caption)
    elif provider != 'configure':
        raise ValueError('provider must be registry or configure')
    target.mkdir(parents=True)
    try:
        (target / 'plugin.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        (target / 'plugin.py').write_text(entry, encoding='utf-8')
        shutil.copyfile(EXAMPLE / 'index.html', target / 'index.html')
        if provider == 'registry':
            (target / 'surface.py').write_text(_SURFACE.format(name=name), encoding='utf-8')
            manifest(target)
    except BaseException:
        shutil.rmtree(target)
        raise
    return dict(id=name, version=data['version'], path=str(target), provider=provider)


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
        _, after = manager._candidate(candidate, disabled)
        if command != 'validate':
            suffix = '.png' if command == 'build' else '.zip'
            default = f'{name}-preview.png' if command == 'build' else f'{name}.zip'
            target = _destination(output or default, source)
            if target.suffix.lower() != suffix:
                raise ValueError(f'输出文件名应以 {suffix} 结尾')

        # The child sees a second copy, so import-time side effects never enter the archive.
        preview = work / 'preview.png' if command == 'build' else None
        report = manager._preflight(work, after, name, isolated=True, preview=preview)
        result = dict(id=name, version=candidate.version, path=str(source), views=report['views'])
        if command == 'validate':
            return result
        with atomic_writer(_destination(target, source)) as stream:
            if command == 'build':
                with preview.open('rb') as image:
                    shutil.copyfileobj(image, stream)
                result.update(width=report['width'], height=report['height'])
            else:
                _archive(candidate.path, stream)
        return {**result, 'output': str(target)}


def preview(name, output):
    target = _destination(output)
    if target.suffix.lower() != '.png':
        raise ValueError('输出文件名应以 .png 结尾')
    report = manager.check(name, render=True, preview=target)
    return {**report, 'output': str(target)}
