"""本地规划模板与逐实例离线构建。"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
import tempfile

from . import build, catalog, plan


_VAR = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')


def _fill(value, variables, names):
    if isinstance(value, dict):
        if any('${' in key for key in value):
            raise ValueError('模板只允许在 JSON 值中使用变量')
        return {key: _fill(v, variables, names) for key, v in value.items()}
    if isinstance(value, list):
        return [_fill(item, variables, names) for item in value]
    if not isinstance(value, str) or '${' not in value:
        return value
    if '${' in _VAR.sub('', value):
        raise ValueError('模板变量须写成 ${name}，不支持表达式')

    def get(match):
        names.add(match[1])
        return variables.get(match[1], match[0])

    def text(match):
        item = get(match)
        if type(item) not in (str, int):
            raise ValueError(f'{match[0]} 嵌入文本时需要字符串或整数')
        return str(item)

    # 单个占位符保留 JSON 类型。变量值只插入一次，各使用处也不共享可变对象。
    whole = _VAR.fullmatch(value)
    return deepcopy(get(whole)) if whole else _VAR.sub(text, value)


def _template(path):
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != '.json':
        raise ValueError(f'需要本地 JSON 模板 {path}')
    data = plan.read_json(path)
    plan._fields(data, plan.ROOT | {'design'}, 'template')
    plan._identifier(data.get('id'), 'template.id')
    if type(data.get('schema')) is not int or data['schema'] != 1:
        raise ValueError('template.schema 需要整数 1')
    if not isinstance(data.get('target'), str) or not _VAR.fullmatch(data['target']):
        catalog.require_target(data.get('target'))
    return data


def templates(directory: Path) -> dict:
    """列出目录及其一级子目录中的规划和参数模板，不展开变量、不运行构建。"""
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f'模板库需要本地目录 {directory}')
    result = []
    try:
        folders = [directory] + sorted(p for p in directory.iterdir() if not p.is_symlink() and p.is_dir())
        for folder in folders:
            for filename in ('plan.json', 'template.json'):
                path = folder / filename
                if path.is_symlink() or not path.is_file():
                    continue
                data = _template(path)
                names = set()
                _fill(data, {}, names)
                result.append({'id': data['id'], 'target': data['target'], 'path': str(path),
                               'variables': sorted(names)})
    except OSError as exc:
        raise ValueError(f'模板库读取失败 {exc}') from exc
    return {'ok': True, 'templates': result}


def _instances(spec):
    doc = plan.read_json(spec)
    plan._fields(doc, {'schema', 'template', 'instances'}, 'batch')
    if type(doc.get('schema')) is not int or doc['schema'] != 1:
        raise ValueError('batch.schema 需要整数 1')
    name = doc.get('template')
    if not isinstance(name, str) or ':' in name or '\\' in name or '\0' in name:
        raise ValueError('template 需要相对于批次清单的 JSON 路径')
    path = spec.parent
    for part in name.split('/'):
        path = path / part
        if part in ('', '.', '..') or path.is_symlink():
            raise ValueError('template 须位于批次清单目录内，路径不得包含链接或跳转')
    if not path.resolve().is_relative_to(spec.parent.resolve()):
        raise ValueError('template 指向批次清单目录以外')
    template = _template(path)
    if not doc.get('instances'):
        raise ValueError('instances 需要非空数组')
    for row in plan._rows(doc, 'instances', {'id', 'vars'}):
        key, values = row['id'], row.get('vars', {})
        if not isinstance(values, dict):
            raise ValueError(f'{key}.vars 需要对象')
        names = set()
        try:
            raw = _fill(template, values, names)
            if names != values.keys():
                raise ValueError(f'缺少变量 {sorted(names - values.keys())}，多余变量 {sorted(values.keys() - names)}')
            raw['id'] = key
            yield plan.expand(raw)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'实例 {key} 展开失败，{exc}') from exc


def build_batch(spec: Path, out: Path) -> dict:
    """全部实例回读通过后一次发布，每份验收记录独立且初始待验。"""
    spec, out = Path(spec), Path(out).absolute()
    if spec.is_symlink() or not spec.is_file() or spec.suffix.lower() != '.json':
        raise ValueError('批次清单须为本地 JSON 文件')
    if out.exists() or out.is_symlink():
        raise ValueError(f'批次输出目录已存在，请另选新目录 {out}')
    results = []
    try:
        instances = list(_instances(spec))
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.batch-', dir=out.parent) as tmp:
            stage = Path(tmp) / 'batch'
            for expanded in instances:
                key = expanded['id']
                folder = stage / key
                report = build.build(expanded, folder)
                if not report['ok']:
                    return {'ok': False, 'status': 'FAIL', 'delivery_ready': False, 'failed_id': key,
                            'strict_gate': report['strict_gate'],
                            'differences': [d['path'] for d in report['differences']]}
                packet = Path(report['packet']).name
                state = {'id': key, 'target': expanded['target'], 'status': 'UNKNOWN',
                         'delivery_ready': False, 'sha256': report['sha256']}
                build.write_json(folder / 'acceptance.json', dict(
                    state, schema=1, packet=packet, expanded_sha256=build.digest(folder / 'expanded.json'),
                    rounds=[], rows=[{'id': f['id'], 'status': 'UNKNOWN'} for f in expanded['flows']]))
                results.append(dict(state, output=str(out / key), packet=str(out / key / packet),
                                    acceptance=str(out / key / 'acceptance.json')))
            stage.rename(out)
    except OSError as exc:
        raise ValueError(f'批次读写失败 {exc}') from exc
    return {'ok': True, 'delivery_ready': False, 'output': str(out), 'instances': results}
