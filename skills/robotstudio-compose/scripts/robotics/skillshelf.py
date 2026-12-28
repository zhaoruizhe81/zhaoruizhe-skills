"""Immutable, replayable releases of v3 control abilities."""

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from planning import require

from . import behaviors
from .project import encode, file_digest, put, sha
from .skillshelf_cases import certify
from .skillshelf_plan import Inputs, actions, bind, declaration, fields, read, relative


def _version(value):
    part = r'(?:0|[1-9][0-9]{0,8})'
    require(
        isinstance(value, str) and re.fullmatch(rf'{part}\.{part}\.{part}', value),
        'version 需要精确的 X.Y.Z 字符串，各段 1~9 位且无前导零',
    )
    return value


def _identity(ref):
    key = behaviors.name(ref['name'])
    require(key.lower() not in behaviors.OPS, f'能力名与内置指令冲突 {key}')
    return key.lower() + '@' + _version(ref['version'])


def _inventory(folder):
    require(folder.is_dir() and not folder.is_symlink(), f'能力记录缺失或指向符号链接 {folder}')
    entries = {}
    for path in sorted(folder.rglob('*')):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), f'非法记录成员 {path}')
        key = path.relative_to(folder).as_posix()
        entries[key] = file_digest(path) if path.is_file() else None
    return entries


def _fresh(path):
    require(not path.is_symlink() and not path.exists(), f'目标已存在，禁止覆盖 {path}')


def _install(source, dest, files, check):
    # The staging directory and the final record are on the same filesystem.
    _fresh(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent, prefix='.stage-') as tmp:
        candidate = Path(tmp) / 'candidate'
        shutil.copytree(source, candidate, symlinks=True)
        require(_inventory(candidate) == files, '发布期间文件内容变化')
        check()
        _fresh(dest)
        candidate.rename(dest)


@dataclass
class Release:
    folder: Path
    ref: dict
    lock: dict
    modules: dict
    summary: dict
    files: dict


class Shelf:
    """A cache lives for one request. Each visited version is actually re-certified."""

    def __init__(self, store, scratch):
        self.store = store
        self.scratch = scratch
        self.verified = {}

    def unchanged(self):
        for identity, release in self.verified.items():
            require(_inventory(self.store / identity) == release.files, f'复验期间记录变化 {identity}')

    def resolve(self, ref, chain=()):
        fields(ref, 'name version', 'sha256', '能力引用')
        identity = _identity(ref)
        require(identity not in chain and len(chain) < 12, f'依赖递归或过深 {identity}')
        if 'sha256' in ref:
            require(
                isinstance(ref['sha256'], str) and re.fullmatch('[a-f0-9]{64}', ref['sha256']),
                '需要小写 SHA-256 发布指纹',
            )
        if identity not in self.verified:
            original = self.store / identity
            files = _inventory(original)
            require(
                'source/request.json' in files and 'release.json' in files, f'缺少发布记录 {identity}'
            )
            inputs = Inputs(original / 'source' / 'request.json', replay=True)
            require(
                inputs.raw['op'] == 'publish' and _identity(inputs.raw) == identity,
                f'发布原件与版本不一致 {identity}',
            )
            report, release = self.build(inputs, self.scratch / identity, (*chain, identity))
            require(report['ok'], f'重新认证失败 {identity} {report.get("first_unmet")}')
            require(files == release.files, f'原件重放与发布记录不一致 {identity}')
            self.verified[identity] = release
        result = self.verified[identity]
        require(all(result.ref[k] == v for k, v in ref.items()), f'名称、版本或发布指纹不符 {identity}')
        return result

    def dependencies(self, raw, chain):
        refs = raw.get('dependencies', [])
        require(isinstance(refs, list) and len(refs) < 16, 'dependencies 需为至多 15 个引用的数组')
        direct, modules, closure = {}, {}, {}
        for ref in refs:
            child = self.resolve(ref, chain)
            key = child.ref['name']
            require(key not in direct, f'重复依赖 {key}')
            direct[key] = child.ref
            for pin in [child.ref, *child.lock['dependencies']]:
                slug = pin['name'].lower()
                require(
                    slug != raw['name'].lower() and closure.setdefault(slug, pin) == pin,
                    f'依赖名称或版本冲突 {slug}',
                )
            modules.update(child.modules)
            require(len(modules) < 16, '直接和传递依赖合计至多 15 个')
        return modules, [direct[k] for k in sorted(direct)], [closure[k] for k in sorted(closure)]

    def build(self, inputs, folder, chain):
        raw = inputs.raw
        key, version = raw['name'], raw['version']
        backend = raw.get('backend', 'mujoco')
        require(
            backend == 'mujoco' or (raw['op'] == 'test' and backend == 'kinematic'),
            '发布需要 mujoco，仅 test 可选 kinematic',
        )
        modules, direct, closure = self.dependencies(raw, chain)
        modules[key], test = declaration(inputs, modules)
        plan, binding = bind(inputs, key, test, modules)
        report = certify(key, version, plan, binding, modules, folder, backend)
        inputs.save(folder)
        if not report['ok'] or raw['op'] == 'test':
            return report, None
        export = json.loads(modules[key])['exports'][key]
        info = {
            'name': key,
            'version': version,
            'description': raw.get('description', ''),
            'tags': raw.get('tags', []),
            'origin': 'extract' if 'extract' in raw else 'declaration',
            'params': export['params'],
            'operations': sorted({s['op'] for s in actions(export['steps'])}),
            'checks': sorted({c['kind'] for c in export['checks']}),
            'module_sha256': sha(modules[key]),
            'dependencies': direct,
        }
        manifest = dict(format='rsq.ability/1', **info, certification=report, files=_inventory(folder))
        put(folder / 'release.json', manifest)
        ref = {'name': key, 'version': version, 'sha256': sha(encode(manifest))}
        lock = {'format': 'rsq.ability-lock/1', 'root': ref, 'dependencies': closure}
        put(folder / 'lock.json', lock)
        summary = dict(info | report | ref, lock=lock, lock_sha256=sha(encode(lock)))
        return summary, Release(folder, ref, lock, modules, summary, _inventory(folder))

    def discover(self, raw):
        fields(raw, 'op', 'query name version', 'discover')
        query = raw.get('query', '')
        require(isinstance(query, str) and len(query) <= 512, 'query 需要短文本')
        name = behaviors.name(raw['name']) if 'name' in raw else None
        version = _version(raw['version']) if 'version' in raw else None
        items = []
        for folder in sorted(self.store.glob('*@*')):
            slug, _, tag = folder.name.partition('@')
            if (name and name.lower() != slug) or (version and version != tag):
                continue
            require(behaviors.name(slug).lower() == slug, f'非规范能力目录 {folder.name}')
            _version(tag)
            require(not folder.is_symlink(), '能力目录含符号链接')
            source = relative(folder, 'source/request.json')
            request, _ = read(source)
            require(_identity(request) == folder.name, '记录目录与声明不符')
            release = self.resolve({'name': request['name'], 'version': tag})
            item = release.summary
            text = ' '.join(
                [
                    item['name'],
                    item['description'],
                    *item['tags'],
                    *item['params'],
                    *item['operations'],
                    *item['checks'],
                ]
            ).casefold()
            if (not name or name == item['name']) and all(t in text for t in query.casefold().split()):
                items.append(dict(item, status='verified'))
        items.sort(key=lambda r: (r['name'].lower(), tuple(map(int, r['version'].split('.')))))
        return {'ok': True, 'status': 'discovered', 'abilities': items, 'count': len(items)}

    def select(self, inputs):
        raw = inputs.raw
        extra = 'test' if raw['op'] == 'bind' else ''
        if 'lock' not in raw:
            fields(raw, 'op name version ' + extra, 'sha256')
            return self.resolve({k: raw[k] for k in ('name', 'version', 'sha256') if k in raw})
        fields(raw, 'op lock ' + extra, 'lock_sha256')
        lock = inputs.resolve(raw, 'lock')
        if 'lock_sha256' in raw:
            require(sha(encode(lock)) == raw['lock_sha256'], '外部依赖锁指纹不符')
        release = self.resolve(lock['root'])
        require(encode(release.lock) == encode(lock), '依赖锁与完整解析结果不一致')
        return release

    def run(self, inputs, out):
        raw = inputs.raw
        op = raw['op']
        folder = self.scratch / 'attempt'
        publish = None
        if op in ('test', 'publish'):
            identity = _identity(raw)
            if op == 'publish':
                _fresh(self.store / identity)
            result, publish = self.build(inputs, folder, (identity,))
        elif op == 'discover':
            result = self.discover(raw)
            folder.mkdir()
            put(folder / 'discovery.json', result)
        elif op == 'reuse':
            from .mining import reuse

            require(out is not None, 'reuse 需要 --out 新目录')
            result = reuse(inputs, self.store, folder)
        elif op in ('verify', 'bind'):
            release = self.select(inputs)
            if op == 'verify':
                result = dict(release.summary, status='verified', reproduced=True)
                folder = release.folder
            else:
                require(out is not None, 'bind 需要 --out 新目录')
                key, version = release.ref['name'], release.ref['version']
                plan, binding = bind(inputs, key, raw['test'], release.modules)
                result = certify(key, version, plan, binding, release.modules, folder, 'mujoco')
                inputs.save(folder)
                result.update(sha256=release.ref['sha256'], retested=True)
                if result['ok']:
                    put(folder / 'lock.json', release.lock)
                    result.update(
                        status='bound', lock=release.lock, lock_sha256=release.summary['lock_sha256']
                    )
                    put(
                        folder / 'binding.json',
                        {
                            'format': 'rsq.ability-binding/1',
                            'result': result,
                            'files': _inventory(folder),
                        },
                    )
        else:
            raise ValueError('op 应为 test、publish、discover、verify、bind 或 reuse')

        def unchanged():
            self.unchanged()
            inputs.unchanged()

        unchanged()
        if out is not None:
            _install(folder, out, _inventory(folder), unchanged)
            result = dict(result, directory=str(out))
        if publish is not None:
            destination = self.store / identity
            _install(folder, destination, publish.files, unchanged)
            result = dict(result, status='published', record=str(destination))
        return result


def execute(request: Path, store: Path, out: Path | None = None) -> dict:
    """Read one request. Failed trials never create or replace a release."""
    request, store = Path(request), Path(store)
    require(not store.is_symlink() and (not store.exists() or store.is_dir()), 'store 需要独立目录')
    store = store.resolve()
    if out is not None:
        out = Path(out)
        _fresh(out)
        out = out.resolve()
        require(
            not out.is_relative_to(store) and not store.is_relative_to(out), 'out 与 store 应互相独立'
        )
    inputs = Inputs(request)
    with TemporaryDirectory() as tmp:
        try:
            return Shelf(store, Path(tmp)).run(inputs, out)
        except (KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
            raise ValueError(f'无效能力请求或记录 {exc}') from exc
