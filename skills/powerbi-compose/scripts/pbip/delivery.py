"""打包时不扫描用户工作区。解包和复验仅使用包内相对路径。"""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from .fingerprints import fingerprint, spec_files
from .inspection import inspect_structure
from .package_io import check_inventory, extract, relative, write_package
from .publish import _kind
from .readback import _json
from .relocate import data_files, project_files, relocate
from .spec import _load_spec
from .verify import verify_model


def _single(paths, suffix):
    items = [v for k, v in paths.items() if k.lower().endswith(suffix)]
    if len(items) > 1:
        raise ValueError(f'多个 {suffix} 入口')
    return items[0] if items else None


def _attachments(checks):
    config = _json(checks)
    for key, suffixes in [('workbook', ('.xlsx', '.xlsm')), ('pagePlan', ('.json',))]:
        if key not in config:
            continue
        value = config[key]
        if not isinstance(value, str) or not value.lower().endswith(suffixes):
            raise ValueError(f'checks.{key} 文件类型错误')
        yield key, 'inputs/' + key + Path(value).suffix.lower(), checks.parent / value


def _inputs(paths):
    spec = paths.get('inputs/spec.json')
    checks = paths.get('inputs/checks.json')
    capture = paths.get('evidence/capture.json')
    obs = paths.get('evidence/observations.json')
    pbix = _single(paths, '.pbix')
    project = _single(paths, '.pbip')
    if not (pbix or project or spec):
        raise ValueError('至少需要 PBIX、PBIP 或规格之一')
    if bool(checks) != bool(capture) or (checks or obs) and not (pbix and checks):
        raise ValueError('验收需要 PBIX、checks 和 capture，操作记录可选')
    if checks:
        config = _json(checks)
        if 'spec' in config and (config['spec'] != 'spec.json' or not spec):
            raise ValueError('为保留原始验收指纹，checks 的 spec 必须为 spec.json 且随包提供')
    return spec, checks, capture, obs, pbix, project


def _require_data(spec, paths, errors):
    data = data_files(spec) if spec else {}
    for rel, tables in data.items():
        name = f'inputs/{rel}'
        if name not in paths or any(e.startswith(name + ' ') for e in errors):
            errors.append(f'{rel} 缺失或已更改，影响刷新表 {"、".join(tables)}')
    return data


def _verify_payload(paths, data, inputs, result):
    spec, checks, capture, obs, pbix, project = inputs
    expected = {'README.md', *('inputs/' + name for name in data)}
    if spec:
        expected.add('inputs/spec.json')
    if pbix:
        expected.add('report/' + pbix.name)
        with ZipFile(pbix) as z:
            if z.testzip() or 'DataModel' not in z.namelist() or not z.getinfo('DataModel').file_size:
                raise ValueError('PBIX 条目损坏或缺少本地模型')
        report = inspect_structure(pbix, spec)
        if report['errors']:
            raise ValueError('\n'.join(report['errors']))
        result['pbix'] = {'file': pbix.name, 'warnings': report['warnings'], 'refresh': '保留原缓存和原数据源路径'}
    if project:
        expected.update('project/' + p for p in project_files(project))
    if checks:
        expected.update(('inputs/checks.json', 'evidence/capture.json'))
        if obs:
            expected.add('evidence/observations.json')
            expected.update(_images(obs))
        bundled = {}
        for key, name, _ in _attachments(checks):
            expected.add(name)
            bundled[key] = paths[name]
        replay = verify_model(pbix, checks, observations=obs, evidence=capture, bundled=bundled)
        result['recheck'] = {'passed': replay['passed'], 'summary': replay.get('summary'),
                             'queries': len(replay['checks'])}
        if not replay['passed']:
            raise ValueError(replay.get('error') or 'PBIX 离线复判失败，请逐项检查采集行、绑定及页面证据')
    if paths.keys() != expected:
        raise ValueError(f'交付内容与用途不一致 {sorted(paths.keys() ^ expected)}')


def _images(obs):
    evidence = _json(obs).get('pageEvidence', {})
    if not isinstance(evidence, dict) or not isinstance(evidence.get('frames', []), list):
        raise ValueError('页面证据 frames 必须是数组')
    frames = evidence.get('frames', [])
    return {f'evidence/{i:03d}.png': obs.parent / f'{i:03d}.png' for i in range(1, len(frames) + 1)}


def _check_credentials(paths):
    # 常见 M 头部和连接串。仅输出文件名，不回显疑似凭据的内容。
    assignment = re.compile(r'''(?ix)\b(password|pwd|authorization|api[_-]?key|access[_-]?token|client[_-]?secret|accountkey|sharedaccesssignature)\b["']?\s*[:=]\s*["']?[^\s"';,}\]]''')
    for name, path in paths.items():
        if path.suffix.lower() in ('.json', '.tmdl', '.pbir', '.pbism'):
            text = path.read_text(encoding='utf-8-sig').replace(r'\"', '"').replace('""', '"')
            if assignment.search(text):
                raise ValueError(f'{name} 疑似含明文凭据，请移除后重新验收')


def audit(folder, *, local=None):
    root = folder.resolve()
    result = {'passed': False, 'errors': []}
    errors = result['errors']
    try:
        paths, issues = check_inventory(root)
        errors.extend(issues)
        result['files'] = len(paths)
        data = _require_data(paths.get('inputs/spec.json'), paths, errors)
        result['csv'] = data
        if errors:
            return result
        _check_credentials(paths)
        inputs = _inputs(paths)
        _verify_payload(paths, data, inputs, result)
        spec, project = inputs[0], inputs[-1]
        if spec or project:
            if local:
                if local.resolve().is_relative_to(root):
                    raise ValueError('本地工作副本须放在交付目录以外')
                local.mkdir(parents=True, exist_ok=False)
                try:
                    result['project'] = relocate(project, spec, local)
                except Exception:
                    shutil.rmtree(local)
                    raise
                result['local'] = str(local.resolve() / result['project']['entry'])
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    result['project'] = relocate(project, spec, Path(tmp))
        elif local:
            raise ValueError('仅有 PBIX 缓存，缺少可迁移的工程或规格')
        result['passed'] = True
    except (ValueError, OSError, KeyError, AttributeError, IndexError, TypeError, RuntimeError, BadZipFile) as exc:
        errors.append(str(exc))
    return result


def unpack(archive, *, out, local=None):
    extract(archive, out)
    result = audit(out, local=local)
    if not result['passed']:
        shutil.rmtree(out)
    return result


def _from_run(run, spec, checks):
    row = _json(run)
    if (row.get('runVersion') != 1 or not row.get('endedAt') or row.get('mode') != 'verify'
            or not checks or not isinstance(row.get('files'), dict)):
        raise ValueError('--run 需要完整验收的 run.json 和 --checks')
    inputs = {}
    base = run.parent
    if spec:
        _, model = _load_spec(spec)
        inputs = spec_files(spec, model)
        name = relative(model.get('name'))
        if '/' in name:
            raise ValueError('项目名不能含路径')
        pbix = base / (name + '.pbix')
    else:
        pbix = _single({p.name:p for p in base.iterdir()}, '.pbix')
        if not pbix:
            raise ValueError('--run 目录缺少已验收的 PBIX，生成工程请传 --spec')
    for key, _, path in _attachments(checks):
        inputs['checksWorkbook' if key == 'workbook' else key] = path
    capture = base / 'capture.json'
    inputs.update(pbix=pbix, checks=checks, verify=capture)
    obs = None
    if 'observations' in row['files']:
        obs = (base / 'pages' if 'pagePlan' in row['files'] else base) / 'observations.json'
        inputs['observations'] = obs
    for key, path in inputs.items():
        if fingerprint(path) != row['files'].get(key):
            raise ValueError(f'run.json 指纹不匹配 {key}')
    return pbix, capture, obs


def pack(out, *, pbix=None, project=None, spec=None, include_data=False, checks=None,
         capture=None, observations=None, run=None):
    files = {}
    if spec:
        files['inputs/spec.json'] = spec
        data = data_files(spec)
        if data and not include_data:
            raise ValueError('规格引用 CSV，确认可分发后加 --include-data，或仅交付 --pbix')
        for name, tables in data.items():
            src = spec.parent / name
            if src.resolve() != spec.parent.resolve() / name or _kind(src) != 'file':
                raise ValueError(f'{name} 缺失或重定向，影响刷新表 {"、".join(tables)}')
            files['inputs/' + name] = src
    if run:
        if pbix or capture or observations:
            raise ValueError('--run 已指定报表和证据，不能重复指定')
        pbix, capture, observations = _from_run(run, spec, checks)
    if pbix:
        if pbix.suffix.lower() != '.pbix':
            raise ValueError('需要 .pbix 文件')
        files['report/' + pbix.name] = pbix
    if project:
        files.update({'project/' + key: path for key, path in project_files(project).items()})
    if checks:
        files['inputs/checks.json'] = checks
        for key, name, path in _attachments(checks):
            if key == 'workbook' and not include_data:
                raise ValueError('分发工作簿请加 --include-data')
            if key == 'pagePlan':
                from .pages import load_plan
                load_plan(path)
            files[name] = path
    if capture:
        files['evidence/capture.json'] = capture
    if observations:
        files['evidence/observations.json'] = observations
        files.update(_images(observations))
    _inputs(files)
    for path in files.values():
        if _kind(path) != 'file':
            raise ValueError(f'缺少交付文件 {path}')
    note = '# Power BI 交付说明\n\n解包后保留原目录。用 pbipgen.py audit 解包目录 重新检查文件和证据。\n'
    if pbix:
        note += f'\n直接查看 report/{pbix.name} 的原有缓存。原 PBIX 的刷新位置未变。\n'
    if project or spec:
        note += ('\n用 pbipgen.py audit 解包目录 --local 新目录 创建工作副本，打开副本的 .pbip。'
                 '保留解包目录内的数据文件。检查外部数据源和凭据，在 Desktop 刷新并另存，再重新验收。\n')
    if not capture:
        note += '\n未提供原始采集报告，只检查文件及结构，未验证模型数字和交互。\n'
    return write_package(out, files, note, audit)
