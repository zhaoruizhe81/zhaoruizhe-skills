"""在归档工程的每个网络上试注入示波器，逐批严格回读临时副本。"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose import injection, instrument_cli
from proteus_compose.instruments import read_json, require
from proteus_compose.net_targets import check_sdf
from proteus_compose.pipeline import digest


INDEX = ROOT / 'build/execution-tools/inspection-audit.json'
OUTPUT = ROOT / 'build/wave/injection-audit.json'
SCOPE = dict(kind='oscilloscope', ref='AUDIT', config={'HORIZVAL': '0.001'})


def _trial(project, source, rows, *, unbonded=False):
    """每组从原件开始。execute 会以 _read 重新打开写好的 ZIP，再运行 _readback。"""
    ids = [n['id'] for n in rows]
    pins = dict.fromkeys('ABCD')
    pins.update(zip('ABCD', (n['rail'] or n['id'] for n in rows)))
    with TemporaryDirectory() as folder:
        plan = Path(folder) / 'plan.json'
        plan.write_text(json.dumps(dict(schemaVersion=1, instruments=[dict(SCOPE, pins=pins)])), encoding='utf-8')
        args = SimpleNamespace(command='instrument', operation='inject', project=project, plan=plan,
                               out=Path(folder) / 'copy', verify=False, sdf=None, pds=None)
        report = dict(command=args.command, checks={})
        try:
            code = instrument_cli.execute(args, report)
        except ValueError as exc:
            if (unbonded and report['stage'] == 'plan' and ids[0] in str(exc)
                    and '无可见引脚或端子' in str(exc) and not args.out.exists()):
                return None
            raise ValueError(f'{report["stage"]} {exc}') from exc
        require(not unbonded, f'{ids[0]} 未引出脚意外通过目标选择')
        result = report['result']
        require(code == 0 and report['checks']['readback'] == 'pass' and result['comparison']['matched'],
                '副本未通过严格回读')
        require(result['originalsUnchanged'] and result['sourceSha256'] == source['source']['sha256']
                and result['before'] == source['counts'], '注入来源不符')
        require(digest(args.out / project.name) == result['projectSha256'], '副本摘要不符')
        inst, = result['instruments']
        resolved = [inst['targets'][ch]['sourceNet'] for ch in 'ABCD']
        require(resolved == ids + [None] * (4 - len(ids)), f'通道目标不符 {resolved}')
        added = result['comparison']['addedTerminals']
        expected = {n['rail'] for n in rows if n['rail'] and not n['terminals'] and not n['wireOffsets']}
        require(set(added) == expected, f'新增端子与隐藏轨不符 {added}')
        batch = dict(nets=ids, sdfRef=inst['sdfRef'], position=inst['position'], sha256=result['projectSha256'])
        if added:
            batch['addedTerminals'] = added
        return batch


def _exercise(project, source):
    # 用封装角色独立给出应拒绝的集合，避免把一次选择或布线失败当成未引出脚。
    roles = defaultdict(set)
    for obj in source['components'] + source['terminals'] + source['generators']:
        for pin in obj['pins']:
            roles[pin['net']].add(pin['role'])
    eligible, rejected, hidden = [], {}, {}
    batches, retries, failures = [], [], []
    for net in source['nets']:
        key = net['id']
        if roles[key] == {'unbonded'}:
            try:
                _trial(project, source, [net], unbonded=True)
                rejected[key] = net['pins']
            except Exception as exc:
                failures.append(dict(net=key, pins=net['pins'], expected='rejectUnbonded', error=str(exc)))
            continue
        if net['rail'] and 'visible' not in roles[key]:
            hidden[key] = net['rail']
        eligible.append(net)

    def attempt(rows):
        try:
            batches.append(_trial(project, source, rows))
            return
        except Exception as exc:
            if len(rows) == 1:
                net, = rows
                failures.append(dict(net=net['id'], pins=net['pins'], rail=net['rail'], expected='inject',
                                     error=str(exc) or type(exc).__name__))
                return
            retries.append(dict(nets=[n['id'] for n in rows], error=str(exc) or type(exc).__name__))
        for net in rows:
            attempt([net])

    for start in range(0, len(eligible), 4):
        attempt(eligible[start:start+4])
    passed = [key for batch in batches for key in batch['nets']]
    failed = [f['net'] for f in failures]
    require(Counter([*passed, *rejected, *failed]) == Counter(n['id'] for n in source['nets']),
            '审计网络有遗漏或重复')
    return dict(connectable=len(eligible), injected=len(passed), unbondedRejected=len(rejected),
                hiddenRails=hidden, hiddenInjected=len(hidden.keys() & set(passed)), failed=len(failures),
                evidence=dict(batches=batches, rejected=rejected, retries=retries, failures=failures))


def _baseline_sdf(project, item, source):
    path = ROOT / item['file'] if item else project.with_suffix('.SDF')
    if not item and not path.exists():
        return None
    signature = digest(path)
    require(not item or item['sha256'] == signature, f'基准 SDF 与归档摘要不同 {path}')
    check_sdf(path, project.name, source)
    require(digest(path) == signature, f'基准 SDF 读取期间变化 {path}')
    return dict(file=path.relative_to(ROOT).as_posix(), sha256=signature, matched=True)


def audit():
    signature = digest(INDEX)
    index = read_json(INDEX)
    entries = index['projects']
    require(len({e['file'] for e in entries}) == len(entries) == index['totals']['projects'] == 72,
            '归档清单应有 72 个独立文件路径')
    rows, cache = [], {}
    for entry in entries:
        project = ROOT / entry['file']
        row = dict(file=entry['file'], sha256=entry['sha256'], nets=entry['counts']['nets'], unchanged=False)
        rows.append(row)
        try:
            source, _ = injection._read(project, row['sha256'])
            require(source['counts'] == entry['counts'], '工程计数与归档不符')
            try:
                row['sdf'] = _baseline_sdf(project, entry['sdf'], source)
            except Exception as exc:
                row['sdf'] = dict(matched=False, error=str(exc))
            # 逐个核对原件和基准 SDF，只复用字节完全相同的工程的注入运算。
            if row['sha256'] in cache:
                origin = cache[row['sha256']]
                row['reusedFrom'] = origin['file']
                for key in ('connectable', 'injected', 'unbondedRejected', 'hiddenRails', 'hiddenInjected', 'failed'):
                    row[key] = origin[key]
            else:
                row.update(_exercise(project, source))
                cache[row['sha256']] = row
                print(f'{len(cache):2} {project.name} {row["injected"]}/{row["connectable"]} '
                      f'重试 {len(row["evidence"]["retries"])} 组，失败 {row["failed"]} 网', flush=True)
        except Exception as exc:
            row['error'] = str(exc) or type(exc).__name__
    for row in rows:
        project = ROOT / row['file']
        row['unchanged'] = project.is_file() and digest(project) == row['sha256']
        row['passed'] = bool(row['unchanged'] and not row.get('error') and not row.get('failed')
                             and (not row.get('sdf') or row['sdf']['matched'])
                             and row['nets'] == row['injected'] + row['unbondedRejected']
                             and row['injected'] == row['connectable']
                             and len(row['hiddenRails']) == row['hiddenInjected'])

    def totals(group):
        fields = ('nets', 'connectable', 'injected', 'unbondedRejected', 'hiddenInjected', 'failed')
        return dict(projects=len(group), **{key: sum(r.get(key, 0) for r in group) for key in fields})

    counts = totals(rows)
    counts.update(passedProjects=sum(r['passed'] for r in rows), unchanged=sum(r['unchanged'] for r in rows),
                  sdfPairs=sum(bool(r.get('sdf')) for r in rows),
                  sdfMatched=sum(bool(r.get('sdf') and r['sdf']['matched']) for r in rows))
    unique = totals(cache.values())
    unique.update(copies=sum(len(r['evidence']['batches']) for r in cache.values()),
                  retriedGroups=sum(len(r['evidence']['retries']) for r in cache.values()))
    passed = counts['passedProjects'] == len(entries) and digest(INDEX) == signature
    return dict(schemaVersion=1, status='pass' if passed else 'fail', exitCode=int(not passed),
                source=dict(file=INDEX.relative_to(ROOT).as_posix(), sha256=signature),
                method=dict(instrument=SCOPE, channels='ABCD', target='rail or NET_####', retry='single net',
                            strictReadback=True, reuse='identical project SHA-256', injectedNativeSdf='untested'),
                totals=counts, unique=unique, projects=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-o', '--output', type=Path, default=OUTPUT, help='新的 JSON 审计报告')
    out = parser.parse_args().output
    if out.exists() or out.is_symlink():
        parser.error(f'输出已存在 {out}')
    report = audit()
    raw = json.dumps(report, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8') + b'\n'
    require(len(raw) < 500_000, f'审计报告过大 {len(raw)} 字节')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as stream:
        stream.write(raw)
    print(out, len(raw), 'bytes', report['totals'], report['unique'])
    return report['exitCode']


if __name__ == '__main__':
    raise SystemExit(main())
