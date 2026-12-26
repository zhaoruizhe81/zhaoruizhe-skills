"""Independent review of a Windows capture against the caller's expanded plan."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import xml.etree.ElementTree as ET

from PIL import Image
from pkt_core.errors import PacketTracerError
from pkt_image import analyse_image, decoded_size, judge
from . import acceptance
from .build import digest
from .plan import read_json
from .verify import verify


def plan_hash(plan):
    raw = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def job_for(plan, packet_sha256, run_id, cycle, resaved=False):
    """The remote computer needs commands and coordinates, never the entire planning document."""
    cases = acceptance.cases(plan)
    devices = [{k: d[k] for k in ('id', 'kind', 'name', 'x', 'y')} for d in plan['devices']]
    named, ospf = [], []
    for d in plan['devices']:
        for line in d.get('ios', []):
            m = re.fullmatch(r'ip access-list (?:standard|extended) (\S+)', line.strip(), re.I)
            if m:
                named.append({'device': d['id'], 'name': m[1]})
            if re.fullmatch(r'router ospf \d+', line.strip(), re.I) and {'id': d['id']} not in ospf:
                ospf.append({'id': d['id']})
    for case in cases:
        if (case['expect'] == 'deny' and case['protocol'] == 'icmp' and
                case.get('expect_code', 'acl') == 'acl' and len(named) == 1):
            case['acl'] = named[0]
    job = dict(schema=1, run_id=run_id, plan_sha256=plan_hash(plan), packet_sha256=packet_sha256,
                target=plan['target'], cycle=cycle, endpoints=2*len(plan['links']),
                devices=devices, cases=cases, ospf=ospf)
    if resaved:
        job['input_resaved'] = True
    return job


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _date(stamp):
    # .NET 'o' has seven fractional digits. Python 3.10 accepts at most six.
    stamp = re.sub(r'(\.\d{6})\d(?=Z$|[+-]\d\d:\d\d$)', r'\1', stamp)
    value = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    _require(value.utcoffset() == timedelta(0), '采证时间必须为 UTC')
    _require(value <= datetime.now(timezone.utc) + timedelta(minutes=5), '采证时间晚于当前时间')
    return value


def _file(root, name, fingerprint=None):
    # All filenames originate from the schema, never the contents of a record.
    p = root / name
    _require(not p.is_symlink() and p.is_file(), f'{name} 缺失或为链接')
    _require(0 < p.stat().st_size <= 48 * 1024**2, f'{name} 为空或过大')
    if fingerprint is not None:
        _require(digest(p) == fingerprint, f'{name} 与记录的 SHA256 不符')
    return p


def _shot(root, job, sha, entry, name, key='canvas'):
    _require(entry['file'] == name, f'{name} 截图归属不符')
    p = _file(root, name, entry['sha256'])
    expected = '|'.join([job['run_id'], job['plan_sha256'], sha, name, key])
    with Image.open(p) as im:
        _require(im.format == 'PNG' and im.info.get('pt-compose') == expected, f'{name} 非本次工程或用例截图')
        _require(im.width * im.height <= 40_000_000 and min(im.size) >= 120, f'{name} 尺寸异常')
        size = im.size
    if key == 'canvas':
        result = analyse_image(p, box=(0, 0, *size))
        return judge(result, max(1, job['endpoints']))
    decoded_size(p)
    with Image.open(p) as im:
        _require(len(im.convert('L').getcolors(256)) >= 16, f'{name} 无有效窗口图像')


def doctor_report(data, target):
    _require(data['schema'] == 1 and data['target'] == target, '诊断记录版本或目标不符')
    _date(data['checked_at'])
    installed = [item['version'] for item in data['installations'] if
                 re.fullmatch(re.escape(target) + r'\.\d+', item['version'])]
    issues = set(data['issues'])
    if len(installed) != 1:
        issues.add('INSTALLATION')
    if data['interactive'] is not True or data['session'] <= 0:
        issues.add('NO-INTERACTIVE-DESKTOP')
    if data['processes'] or data['windows']:
        issues.add('ALREADY-RUNNING')
    if any(w['dialog'] for w in data['windows']):
        issues.add('DIALOG')
    return dict(data, issues=sorted(issues), ok=not issues, delivery_ready=False)


def _round(root, plan, job, raw, phase, sha, lower, upper):
    _require(raw['phase'] == phase and raw['packet_sha256'] == sha and
             raw['plan_sha256'] == job['plan_sha256'], f'{phase} 轮次、工程或规划不符')
    start, end = _date(raw['captured_at']), _date(raw['completed_at'])
    _require(lower <= start < end <= upper, f'{phase} 轮次时间顺序错误')
    if phase == 'cycle':
        _require(start <= _date(raw['reset_confirmed']) < end, '缺少本轮断电确认')
    elif 'reset_confirmed' in raw:
        raise ValueError(f'{phase} 意外断电')
    project = PureWindowsPath(raw['project'])
    working = 'first' if phase == 'first' else 'reopen'
    _require(project.is_absolute() and project.name == f"{working}-{job['run_id']}.pkt", f'{phase} 窗口工程路径不符')
    top = f'{phase}-topology.png'
    indicator, message = _shot(root, job, sha, raw['topology'], top)
    expected = [(i,c) for i,c in enumerate(job['cases'], 1) if c['command']]
    items = raw['observations']
    _require(isinstance(items, list) and [e['id'] for e in items] == [c['id'] for _,c in expected],
             f'{phase} 实测用例缺失、重复或乱序')
    records, files, last = [], {}, _date(raw['reset_confirmed']) if phase == 'cycle' else start
    for entry, (i,case) in zip(items, expected):
        prefix = f'{phase}-case-{i:03d}'
        _require(entry['record'] == prefix+'.json', f'{prefix} 原文归属不符')
        path = _file(root, entry['record'], entry['sha256'])
        obs = read_json(path)
        _require(obs['id'] == case['id'] and obs['hwnd'] > 0 and obs['hwnd'] != raw['hwnd'], f'{prefix} 用例或设备窗口不符')
        _require(last <= _date(obs['captured_at']) < _date(obs['completed_at']) <= end, f'{prefix} 非本轮实测')
        last = _date(obs['completed_at'])
        _require(isinstance(obs['attempts'], list) and 1 <= len(obs['attempts']) <= 2 and
                 obs['attempts'][-1] == obs['output'], f'{prefix} 最终回显与尝试记录不符')
        if case['dhcp']:
            _require(isinstance(obs['leases'], list) and 1 <= len(obs['leases']) <= 4 and
                     obs['leases'][-1] == obs['ipconfig'], f'{prefix} DHCP 回显不符')
        _shot(root, job, sha, entry['screenshot'], prefix+'.png', entry['sha256'])
        records.append(obs)
        files[case['id']] = dict(screenshot=prefix+'.png', record=entry['record'], attempts=len(obs['attempts']))
    report = acceptance.evaluate(plan, records)
    for row in report['rows']:
        row.update(files.get(row['id'], {}))
    _require([v['id'] for v in raw['protocols']] == [d['id'] for d in job['ospf']], f'{phase} OSPF 采证缺失')
    waiting = []
    for check in raw['protocols']:
        name = check['id']
        samples = check['samples']
        device = next(d for d in plan['devices'] if d['id'] == name)
        host = re.escape(acceptance._hostname(device))
        pattern = rf'^{host}([>#])show ip ospf neighbor\s*\n[\s\S]*?\bFULL\b[\s\S]*?\n{host}\1\s*\Z'
        if (not isinstance(samples, list) or not 1 <= len(samples) <= 4 or
                not re.fullmatch(pattern, samples[-1], re.I) or '--More--' in samples[-1]):
            waiting.append(name)
    status = report['status']
    if indicator == 'FAIL':
        status = 'FAIL'
    elif (indicator != 'PASS' or waiting) and status != 'FAIL':
        status = 'UNKNOWN'
    return dict(phase=phase, version=raw['version'], packet_sha256=sha, plan_sha256=job['plan_sha256'],
                captured_at=raw['captured_at'], seconds=round((end-start).total_seconds(), 2),
                topology=top, indicators=message, ospf_pending=waiting, rows=report['rows'], status=status)


def _review(plan, root, report):
    _require(root.is_dir() and not root.is_symlink(), '缺少运行目录或目录为链接')
    job_path = _file(root, 'job.json')
    job = read_json(job_path)
    _require(re.fullmatch('[a-f0-9]{32}', job['run_id']) and type(job['cycle']) is bool, '实测任务标识或断电选项错误')
    source = _file(root, 'input.pkt', job['packet_sha256'])
    input_resaved = job.get('input_resaved', False)
    _require(type(input_resaved) is bool, '回存件选项错误')
    _require(job == job_for(plan, digest(source), job['run_id'], job['cycle'], input_resaved), '规划、用例或实测工程已变更，证据过期')
    session = read_json(_file(root, 'session.json'))
    _require(session['schema'] == 1 and session['run_id'] == job['run_id'] and
             session['job_sha256'] == digest(job_path), '实测任务摘要不符')
    diagnostics = doctor_report(read_json(_file(root, 'doctor.json')), plan['target'])
    _require(diagnostics['ok'], '实测前桌面检查未通过')
    save = session['save']
    saved = _file(root, 'saved.pkt', save['sha256'])
    _require(save['changed'] is True and save['source'] == job['packet_sha256'], '未确认由原工程保存')
    for path, resaved in ((source, input_resaved), (saved, True)):
        check = verify(plan, path, resaved)
        _require(check['ok'], f"{path.name} 回读不符或严格检查失败 " + ', '.join(d['path'] for d in check['differences'][:5]))
    report.update(packet='saved.pkt', sha256=save['sha256'], source_sha256=job['packet_sha256'],
                  plan_sha256=job['plan_sha256'], run_id=job['run_id'], input_resaved=input_resaved)
    phases = ['first', 'reopen'] + (['cycle'] if job['cycle'] else [])
    data = session['rounds']
    _require([r['phase'] for r in data] == phases, '缺少首次、保存重开或指定的断电轮次')
    start, saving, end = map(_date, [session['started_at'], save['at'], session['finished_at']])
    _require(start <= _date(diagnostics['checked_at']) <= _date(data[0]['captured_at']), '桌面检查非本次执行')
    _require(start < saving < end, '实测起止或保存时间矛盾')
    _require(len({(r['pid'],r['hwnd'],r['version'],PureWindowsPath(r['project']).parent) for r in data}) == 1,
             '实例、工作目录或版本在实测中发生变化')
    first = data[0]
    _require(first['pid'] > 0 and first['hwnd'] > 0 and re.fullmatch(re.escape(plan['target'])+r'\.\d+',first['version']) and
             first['version'] in [x['version'] for x in diagnostics['installations']], '进程、句柄或安装版本不符')
    for i, raw in enumerate(data):
        lower = (start, saving, _date(data[1]['completed_at']))[i]
        entry = _round(root, plan, job, raw, phases[i], save['sha256'] if i else job['packet_sha256'],
                       lower, end if i else saving)
        report['rounds'].append(entry)
    statuses = {r['status'] for r in report['rounds']}
    ok = statuses == {'PASS'}
    report.update(status='PASS' if ok else 'FAIL' if 'FAIL' in statuses else 'UNKNOWN', ok=ok,
                  seconds=round((end-start).total_seconds(), 2), delivery_ready=ok)
    if not ok:
        report['next'] = '按轮次核对端口、OSPF 及未通过的用例，补齐实机证据后重新采集'


def review(plan, run_dir):
    """Never trust previous verdicts, count-only reports or an embedded plan."""
    result = dict(ok=False, status='FAIL', delivery_ready=False, target=plan['target'], rounds=[])
    try:
        _review(plan, Path(run_dir), result)
    except (ValueError, TypeError, OSError, IndexError, KeyError, AttributeError, PacketTracerError, ET.ParseError,
            Image.DecompressionBombError, OverflowError) as exc:
        result.update(reason=f'实机复判未通过，{exc}', next='核对原始规划与本次实测目录，重新采集缺失或不一致的凭据')
    return result
