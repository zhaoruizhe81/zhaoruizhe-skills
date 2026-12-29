"""在一份专用目录中运行。历史报告只约束输入，不提供本轮结论。"""

import json
import sys
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile

from .desktop import OBSERVER, observe_example as _observe, probe_desktop, run_desktop
from .fingerprints import fingerprint, snapshot, spec_files
from .pbix import inspect_pbix
from .project import publish_validated
from .readback import check, unique_keys
from .requirements import prepare_requirements
from .spec import _load_spec
from .validation import validate
from .verify import _load_checks, verify_model
from . import native


def _now():
    return datetime.now(timezone.utc).isoformat()


def _reserve(out):
    if out.is_symlink():
        raise ValueError(f'输出目录不能是符号链接 {out}')
    out.mkdir(parents=True, exist_ok=True)
    item = next(out.iterdir(), None)
    if item is not None:
        raise ValueError(f'输出目录非空，已有 {item.name}，请为本轮另选新目录 {out}')
    path = out / 'run.json'
    path.touch(exist_ok=False)
    return path


def _save(path, report):
    # 只替换本轮日志。中途退出时，上一份完整日志仍指出正在执行的阶段。
    temp = path.with_suffix('.tmp')
    with temp.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    temp.replace(path)


def _same_inputs(paths, expected):
    current = snapshot(paths)
    changed = [k for k in current if current[k] != expected.get(k)]
    if changed:
        raise ValueError('本轮输入或产物指纹变化，结果作废 ' + ', '.join(changed))


def _retry(path, report):
    old = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_keys)
    if (not isinstance(old, dict) or old.get('runVersion') != 1 or not old.get('endedAt')
            or old.get('inputs') != report['inputs'] or not isinstance(old.get('files'), dict)
            or any(old['files'].get(k) != v for k, v in report['files'].items())
            or old.get('mode') != report['mode'] or old.get('observeExample') != report['observeExample']):
        raise ValueError('重试需要已结束且输入路径、指纹和模式一致的 run.json，修改输入后请开始新一轮')


def _checks(config, source, spec, observe):
    data = _load_checks(config)
    if 'spec' in data and (config.parent / data['spec']).resolve() != source:
        raise ValueError('checks.json 的 spec 未指向本轮规格')
    plan = prepare_requirements(data, spec if 'spec' in data else None, None, None, digest=None)
    if observe:
        if spec['name'] not in ('FinanceDemo', 'SalesDemo', 'MultiTableDemo') or not any(
                row['type'] == 'interaction' for row in plan):
            raise ValueError('--observe-example 仅用于含页面操作需求的三个仓库示例')
        if not OBSERVER.is_file():
            raise ValueError(f'缺少示例采集脚本 {OBSERVER}')


def _verdict(result, report):
    for key in ('summary', 'pending', 'allPassed'):
        if key in result:
            report[key] = result[key]
    if result['passed']:
        return
    errors = [result['error']] if result.get('error') else []
    errors.extend(result.get('pages', {}).get('errors', []))
    errors.extend(result.get('modelErrors', []))
    for row in result['checks']:
        if not row['passed']:
            errors.append(f"{row['name']} {row['errors'][0]}")
    for row in result.get('requirements', []):
        if row['required'] and row['status'] != '通过':
            errors.append(f"{row['id']} {row['status']}")
    raise ValueError('，'.join(errors) or '验收未通过')


def run(spec, out, *, export=False, checks=None, observe_example=False, page_plan=None, source_file=None,
        preflight_only=False, retry_from=None):
    """返回与 run.json 一致的结果。输出目录被占用时仅向调用方返回诊断。"""
    source, out = spec.resolve(), out.absolute()
    project = source.suffix.lower() == '.pbip'
    cached = source.suffix.lower() == '.pbix'
    existing = project or cached
    export = export or checks is not None or page_plan is not None
    paths = {'source' if existing else 'spec': source}
    if source_file:
        paths['workbook'] = source_file.resolve()
    if page_plan:
        paths['pagePlan'] = page_plan.resolve()
    if checks is not None:
        checks = checks.resolve()
        paths['checks'] = checks
    stages = {'preflight': True, 'validate': True, 'generate': True, 'readback': True,
              'export': export and not cached, 'inspect': export, 'observe': observe_example or bool(page_plan),
              'verify': checks is not None, 'recheck': checks is not None}
    report = {'runVersion': 1, 'startedAt': _now(), 'endedAt': None, 'passed': False,
              'mode': 'verify' if checks else 'export' if export else 'offline',
              'preflightOnly': preflight_only, 'observeExample': observe_example,
              'directory': str(out), 'environment': {'python': sys.version.split()[0]},
              'inputs': {k: str(v) for k, v in paths.items()}, 'files': {},
              'stages': {k: {'status': '未执行', 'reason': '等待前序步骤' if enabled and (
                  not preflight_only or k in ('preflight', 'validate')) else '未请求'} for k, enabled in stages.items()}}
    log = None

    @contextmanager
    def stage(name, inputs, outputs=()):
        row = report['stages'][name]
        row.update(status='执行中', reason='', startedAt=_now(), inputs=list(map(str, inputs)),
                   outputs=list(map(str, outputs)))
        try:
            if log:
                _save(log, report)
            yield row
            row.update(status='通过', reason='完成')
        except (OSError, ValueError, BadZipFile, RuntimeError) as exc:
            row.update(status='失败', reason=str(exc))
            if name == 'preflight' and source_file and not source_file.is_file():
                row['categories'] = ['数据源']
            report.update(failedStep=name, error=str(exc))
            for other in report['stages'].values():
                if other['reason'] == '等待前序步骤':
                    other['reason'] = f'{name} 失败'
            raise
        finally:
            row['endedAt'] = _now()

    try:
        with stage('preflight', paths.values(), [out]) as row:
            # 输出可能在源工程目录内，先拒绝，避免连 run.json 都写回原件。
            if project:
                paths.update(native.project_files(source, out))
            log = _reserve(out)
            if sys.version_info < (3, 10):
                raise ValueError('生成需要 Python 3.10 或以上版本')
            if observe_example and not checks:
                raise ValueError('--observe-example 需要 --checks')
            if page_plan and observe_example:
                raise ValueError('--page-plan 与 --observe-example 只能选择一个')
            if source_file and not project:
                raise ValueError('--source-file 只适用于 PBIP')
            if existing and (observe_example or not export or (cached and not (checks or page_plan))):
                raise ValueError('PBIP 需要 --export 或验收计划，PBIX 仅支持 --checks 或 --page-plan 重开验收')
            if checks:
                config = _load_checks(checks)
                if 'workbook' in config:
                    paths['checksWorkbook'] = (checks.parent / config['workbook']).resolve()
                if 'pagePlan' in config:
                    expected_plan = checks.parent / config['pagePlan']
                    if not page_plan or fingerprint(page_plan) != fingerprint(expected_plan):
                        raise ValueError('必须提供与 checks.pagePlan 一致的 --page-plan')
            files = report['files']
            files.update(snapshot(paths))
            if not existing:
                _, model = _load_spec(source)
                paths.update(spec_files(source, model))
            report['inputs'] = {k: str(v) for k, v in paths.items()}
            row['inputs'] = list(report['inputs'].values())
            for key, path in paths.items():
                if key not in files:
                    files[key] = fingerprint(path)
            if retry_from:
                report['retryFrom'] = str(retry_from.resolve())
                _retry(retry_from, report)
            if export:
                report['environment'].update(probe_desktop(source, query=checks is not None))
            if page_plan:
                from .page_driver import probe_driver, VERSION
                probe_driver()
                report['environment']['pbidriver'] = VERSION

        with stage('validate', paths.values()) as row:
            row['pending'] = []
            errors, warnings = ([],[]) if existing else validate(model, pending=row['pending'])
            if errors or warnings:
                raise ValueError('\n'.join(errors + warnings))
            if checks:
                if existing:
                    if source_file and 'workbook' in config and files['checksWorkbook'] != files['workbook']:
                        raise ValueError('工作簿与验收配置不一致')
                else:
                    _checks(checks, source, model, observe_example)
            if page_plan:
                from .pages import load_plan
                load_plan(page_plan)
            _same_inputs(paths, files)
        if preflight_only:
            report['passed'] = True
            return report

        pbip = out / (source.name if existing else model['name'] + '.pbip')
        pbix = pbip.with_suffix('.pbix')
        with stage('generate', paths.values(), [pbip]):
            if existing:
                native.copy_project(source, out, paths, source_file)
            else:
                publish_validated(model, out)
        with stage('readback', [pbip, source]) as row:
            issues = []
            if existing:
                errors = []
                if project:
                    row['declared'] = native.declared(pbip)
                    row['sourceIssues'] = list(native.diagnostics(pbip))
                elif fingerprint(pbix) != files['source']:
                    raise ValueError('PBIX 副本指纹不一致')
            else:
                errors, row['visuals'] = check(pbip, source, warnings=issues)
            if errors or issues:
                raise ValueError('\n'.join(errors + issues))
            _same_inputs(paths, files)

        if export and not cached:
            with stage('export', [pbip], [pbix]) as row:
                if pbix.exists() or pbix.is_symlink():
                    raise ValueError(f'导出目标已存在 {pbix}')
                try:
                    run_desktop(pbip, 'export', timeout=840)
                except ValueError as exc:
                    issues = report['stages']['readback'].get('sourceIssues', [])[:6]
                    model_file = Path(str(pbip)+'.model.json')
                    if model_file.is_file():
                        row['modelErrors'] = native.model_errors(native._read(model_file),report['stages']['readback'].get('declared',{}))
                        issues += row['modelErrors'][:4]
                    row['categories'] = sorted({native.category(str(exc)), *(native.category(v) for v in issues)})
                    raise ValueError('\n'.join([str(exc),*issues])) from exc
                finally:
                    row['diagnostics'] = sorted(str(f) for f in out.glob('*.pbip.refresh-*/error.json'))
                    tom = Path(str(pbip)+'.model.json')
                    if tom.exists():
                        row['diagnostics'].append(str(tom))
                if project and not tom.exists():
                    raise ValueError('缺少刷新后的 TOM 模型证据')
                if tom.exists():
                    issues = native.model_errors(native._read(tom), report['stages']['readback'].get('declared',{}))
                    if issues:
                        row['modelErrors'] = issues
                        row['categories'] = sorted({native.category(v) for v in issues})
                        raise ValueError('，'.join(issues))
                if pbix.is_symlink() or not pbix.is_file():
                    raise ValueError(f'未找到本轮导出的 PBIX {pbix}')
                paths['pbix'] = pbix
                files['pbix'] = fingerprint(pbix)
                _same_inputs(paths, files)
        if cached:
            report['stages']['export']['reason'] = '仅重开原缓存，不刷新'
            paths['pbix'] = pbix
            files['pbix'] = files['source']
        if export:
            listing = out / 'inspect.txt'
            with stage('inspect', [pbix, source], [listing]):
                with listing.open('x', encoding='utf-8') as stream, redirect_stdout(stream):
                    inspect_pbix(pbix, None if existing else source)
                _same_inputs(paths, files)

        observations = None
        if observe_example or page_plan:
            observations = (out / 'pages' if page_plan else out) / 'observations.json'
            with stage('observe', [pbix, page_plan] if page_plan else [pbix], [observations]) as row:
                if page_plan:
                    from .pages import capture_pages
                    doc = capture_pages(pbix, observations.parent, plan=page_plan, spec=None if existing else source)
                    evidence = doc['pageEvidence']
                    row['outputs'].extend(str(p) for p in sorted(observations.parent.glob('*.png')))
                    row['diagnostics'] = evidence['errors']
                    if evidence['errors'] and not checks:
                        raise ValueError('，'.join(evidence['errors']))
                else:
                    _observe(pbix)
                paths['observations'] = observations
                files['observations'] = fingerprint(observations)
                _same_inputs(paths, files)
            if row.get('diagnostics'):
                row.update(status='待验', reason='，'.join(row['diagnostics']))

        if checks:
            capture = out / 'capture.json'
            for name, target, evidence in [('verify', capture, None), ('recheck', out / 'recheck.json', capture)]:
                with stage(name, paths.values(), [target]):
                    result = verify_model(pbix, checks, target, observations=observations, evidence=evidence)
                    _same_inputs(paths, files)
                    files[name] = fingerprint(target)
                    paths[name] = target
                    _verdict(result, report)
        report['passed'] = True
    except (OSError, ValueError, BadZipFile, RuntimeError):
        if 'failedStep' not in report:
            raise
        categories = report['stages'][report['failedStep']].get('categories', [])
        report['category'] = next((c for c in categories if c != '加载或刷新'), native.category(report['error']))
    finally:
        report['endedAt'] = _now()
        if log:
            _save(log, report)
    return report
