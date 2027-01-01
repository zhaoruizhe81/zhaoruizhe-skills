"""Stable CLI envelope. Keep the original evidence and section verdicts intact."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from . import __version__
from .command_registry import add_command
from .evidence_io import digest

_STATUSES = ('pass', 'fail', 'untested', 'untested')
_FIELDS = {'code', 'stage', 'severity', 'object', 'message', 'expected', 'actual', 'evidence'}


class ArgumentError(ValueError):
    pass


def new_report(command):
    stages = ('syntax', 'firmware', 'library', 'expand', 'route', 'generate', 'readback',
              'publish', 'open', 'sdf', 'erc', 'execution', 'function')
    return {'runId': uuid4().hex, 'version': __version__, 'command': command, 'inputs': {}, 'published': [],
            'checks': {k: {'status': 'untested', 'reason': '未执行'} for k in stages}}


def _stage(report, code):
    if report.get('stage'):
        return report['stage']
    if code:
        for name, item in report.get('checks', {}).items():
            if (item.get('status') if isinstance(item, dict) else item) == 'fail':
                return name
        if report.get('evaluation'):
            return 'offlineFunction'
        if report.get('offlineErc'):
            return 'offlineErc'
    return 'complete' if not code else 'input'


def _status(code):
    if type(code) is not int or code not in range(len(_STATUSES)):
        raise ValueError('未知退出码')
    return _STATUSES[code]


def _fallback(command, stage, code):
    if code == 2:
        return 'LIBRARY.UNAVAILABLE' if stage == 'library' else 'ENVIRONMENT.ERROR'
    if code == 3:
        return 'EVIDENCE.MISSING'
    if stage in ('binding', 'replay'):
        return 'EVIDENCE.MISMATCH'
    if stage in ('sdf', 'erc', 'compare', 'readback', 'offlineFunction'):
        return 'CHECK.' + stage.upper()
    return 'PROJECT.INVALID' if command in ('inspect', 'extract') else 'INPUT.INVALID'


def normalize_diagnostics(report):
    """Add per-item guidance in place, including for commands with custom diagnostics."""
    if report['diagnostics']:
        from .diagnostic_codes import metadata
        for item in report['diagnostics']:
            item.update(metadata(item, report['exitCode']))
    return report


def finish(report, code=None, *, target=None, error_code=None):
    """Add versioned diagnostics to a current report, also used on legacy results."""
    if code is None:
        code = report['exitCode']
    status = _status(code)
    stage = _stage(report, code)
    report.update(protocolVersion=1, exitCode=code, stage=stage, status=status)
    items = report['diagnostics'] = []
    evidence = {k: report[k] for k in ('reportPath', 'traceSha256', 'inputs', 'binding') if report.get(k)}

    def add(key, message, *, obj=None, expected=None, actual=None, level='error', proof=None):
        items.append({'code': key, 'stage': stage, 'severity': level, 'object': obj or target or report['command'],
                      'message': message, 'expected': expected, 'actual': actual, 'evidence': proof or evidence})

    result = report.get('result') or {}
    if not isinstance(result, dict):
        result = {}
    if report['command'] == 'diagnose' and report.get('sourceCommand') and not error_code:
        # Keep the archived v1 receipt under result untouched.
        report['diagnostics'] = [item.copy() for item in result['diagnostics']]
        return normalize_diagnostics(report)
    if code and report['command'] in ('inspect', 'extract'):
        for gap in result.get('omissions', []):
            add('PROJECT.' + gap['code'], gap['reason'], obj=gap['source'], actual={'offset': gap['offset']})
    if code and stage == 'lookup' and report['command'] == 'device' and 'total' in result:
        add('DEVICE.NOT_FOUND' if not result['total'] else 'DEVICE.AMBIGUOUS', report.get('error', '型号须唯一'),
            obj=result['name'], expected=1, actual=result['total'])
    if code and stage == 'compare' and result.get('comparison', {}).get('matched') is False:
        cmp = result['comparison']
        add('INSTRUMENT.MISMATCH', '仪表、器件或网络与清单不一致',
            expected={k: cmp[k] for k in ('missingParts', 'missingNets')},
            actual={k: cmp[k] for k in ('extraParts', 'extraNets', 'errors')})
    for issue in report.get('offlineErc', {}).get('issues', []):
        if not issue.get('waived'):
            add(issue['rule'], issue['message'], obj=issue.get('pins') or issue.get('refs'),
                level=issue['severity'], actual=issue.get('evidence'), proof={'fingerprint': issue['fingerprint']})
    diff = (report.get('evaluation') or {}).get('firstDifference')
    if code and isinstance(diff, dict) and diff:
        add('ASSERT.MISMATCH' if code == 1 else 'ASSERT.INCOMPLETE',
            diff.get('reason') or diff.get('message') or '首个不一致的观测',
            obj=diff.get('signal') or diff.get('peripheral'), expected=diff.get('expected'),
            actual=diff.get('actual', diff), proof=dict(evidence, firstDifference=diff))
    for field, key in [('mismatches', 'ASSERT.MISMATCH'), ('gaps', 'EVIDENCE.MISSING')]:
        for text in report.get(field, []):
            add(key, str(text))
    if code and (error_code or not any(d['severity'] == 'error' for d in items)):
        reason = report.get('error') or report.get('reason') or report.get('reportError')
        reason = reason or result.get('error') or result.get('reason')
        key = error_code or _fallback(report['command'], stage, code)
        add(key, reason or ('', '检查未通过', '执行环境异常', '观测证据不完整')[code],
            actual=reason or result.get('comparison'))
    return normalize_diagnostics(report)


def write_new(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        try:
            stream.write(data)
            stream.flush()
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise


def register(sub):
    cmd = add_command(sub, 'diagnose')
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument('report', type=Path, nargs='?')
    mode.add_argument('--codes', action='store_true', help='列出已登记诊断码和默认处置建议')
    mode.add_argument('--code', type=str, help='精确查询一个诊断码')
    cmd.add_argument('-o', '--output', type=Path)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_item(item):
    return (isinstance(item, dict) and _FIELDS <= item.keys()
            and all(_text(item[k]) for k in ('code', 'stage', 'message'))
            and item['severity'] in ('error', 'warning', 'info', 'untested')
            and isinstance(item['evidence'], dict))


def execute(args, report):
    if args.report is None:
        from .diagnostic_codes import catalog
        report['stage'] = 'lookup'
        report['result'] = {'codes': catalog(args.code)}
        return 0

    from .validation import read_json
    before = digest(args.report)
    source = read_json(args.report)
    if (isinstance(source, dict) and 'command' not in source and 'planSha256' in source
            and 'sourceSha256' in source and source.get('status') in ('pass', 'fail', 'error')):
        source = dict(source, command='instrument', exitCode={'pass': 0, 'fail': 1, 'error': 2}[source['status']])
    if not isinstance(source, dict) or not isinstance(source.get('command'), str) or 'exitCode' not in source:
        raise ValueError('需要包含 command 和 exitCode 的执行报告')
    if (type(source.get('protocolVersion', 1)) is not int or source.get('protocolVersion', 1) != 1
            or not isinstance(source.get('checks', {}), dict) or not source['command'].strip()):
        raise ValueError('报告协议版本或检查字段无效')
    if digest(args.report) != before:
        raise ValueError('源报告已变化')
    report['inputs']['report'] = before
    status = _status(source['exitCode'])
    if 'protocolVersion' not in source:
        try:
            finish(source, target=str(args.report))
        except (TypeError, AttributeError, KeyError) as exc:
            raise ValueError(f'诊断报告结构无效 {exc}') from exc
    items = source.get('diagnostics')
    if (source.get('status') != status or not _text(source.get('stage')) or not isinstance(items, list)
            or not all(_valid_item(item) for item in items)
            or (source['exitCode'] and not any(d['severity'] in ('error', 'untested') for d in items))
            or (not source['exitCode'] and any(d['severity'] == 'error' for d in items))):
        raise ValueError('报告状态、退出码或诊断字段不一致')
    json.dumps(source, allow_nan=False)
    report['result'] = source
    report.update(stage='normalize', sourceCommand=source['command'])
    return source['exitCode']
