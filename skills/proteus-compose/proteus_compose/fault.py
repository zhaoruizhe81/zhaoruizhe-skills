"""在隔离的根图副本上执行单一故障，按基线快照恢复，独立核对三组网络。"""

import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import BadZipFile

from . import diagnostics, edit, injection
from .edit_compare import component, diff, network_counts
from .engine import sha
from .instruments import keys, read_json, require
from .net_targets import Targets
from .pipeline import EvidenceMissing, digest, evidence_file, new_report


def register(sub):
    cmd = sub.add_parser('fault', help='在副本上注入单一故障，恢复并核对完整端点和固件')
    cmd.add_argument('project', type=Path, help='未注入的基线工程')
    cmd.add_argument('--plan', type=Path, required=True, help='锁定工程、固件和故障端点的 JSON')
    cmd.add_argument('-o', '--out', '--output', dest='out', type=Path, required=True, help='全新目录')
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument('--recover', type=Path, help='复核旧目录的注入件，在新目录独立恢复')
    mode.add_argument('--review', type=Path, help='只读复核旧目录的基线、注入件和恢复件')
    native = cmd.add_mutually_exclusive_group()
    native.add_argument('--verify', action='store_true', help='Windows 另存并重开注入件和恢复件')
    native.add_argument('--sdf', type=Path, help='离线核对注入件的已有逻辑 SDF')
    cmd.add_argument('--pds', type=Path, help='--verify 使用的 PDS.EXE')


_FIELDS = {
    'open': {'peer'}, 'short': {'to'}, 'sensor': {'peer', 'to', 'rail'},
    'communication': {'peer', 'protocol'}, 'power': {'rail'},
}
_LINES = {'i2c': {'SDA', 'SCL'}, 'uart': {'RX', 'TX', 'RXD', 'TXD'}, 'spi': {'MOSI', 'MISO', 'SCK', 'SCLK'}}


def _pin(data, name):
    require(isinstance(name, str) and '.' in name, f'需要明确的器件引脚 {name!r}')
    ref, label = name.split('.', 1)
    row = component(data, ref)
    matches = [p for p in row['pins'] if p['name'] == label and p['role'] == 'visible' and p['wireOffset']]
    require(ref == row['ref'] and row['kind'] == 'component' and len(matches) == 1,
            f'{name} 必须是已接线的可见器件脚，名称区分大小写')
    return matches[0]


def _group(net, pins):
    return net['rail'] or '', tuple(sorted(pins))


def _compile(data, fault):
    """从基线端点分区独立推导目标分区。编辑器仅接收一条物理操作。"""
    require(isinstance(fault, dict) and isinstance(fault.get('kind'), str) and fault['kind'] in _FIELDS,
            '需要一个 open、short、sensor、communication 或 power 故障')
    kind = fault['kind']
    keys(fault, {'kind', 'pin'} | _FIELDS[kind], set(), 'fault')
    pin = fault['pin']
    source = _pin(data, pin)
    targets = Targets(data)
    old = targets.net(pin)
    if kind == 'power':
        require(source['type'] == 'POWER' and old['rail'] and old['rail'] == fault['rail'],
                f'{pin} 必须是计划所列供电轨上的可见 POWER 脚')
    else:
        require(not old['rail'] and source['type'] != 'POWER' and len(old['pins']) >= 2,
                f'{pin} 需要已连接的非供电信号网')
    if 'peer' in fault:
        peer = fault['peer']
        other = _pin(data, peer)
        require(peer != pin and peer in old['pins'], f'{pin} 与 {peer} 应为同网的不同端点')
        if kind == 'communication':
            protocol = fault['protocol']
            require(isinstance(protocol, str) and protocol in _LINES, 'protocol 需为 i2c、uart 或 spi')
            labels = {part.upper() for p in (source, other) for part in p['name'].split('/')}
            require(labels & _LINES[protocol] and pin.split('.')[0] != peer.split('.')[0]
                    and all(p['type'] not in ('POWER', 'PASSIVE') for p in (source, other)),
                    f'{pin} 与 {peer} 缺少匹配 {protocol} 的通信端点')

    expected = network_counts(data)
    expected[_group(old, old['pins'])] -= 1
    operation = dict(op='disconnect', pin=pin)
    if kind != 'short':
        remaining = [p for p in old['pins'] if p != pin]
        if remaining:
            expected[_group(old, remaining)] += 1
    if kind in ('short', 'sensor'):
        to = fault['to']
        dest = _pin(data, to)
        new = targets.net(to)
        require(old['id'] != new['id'], f'{pin} 与 {to} 已经同网')
        if kind == 'short':
            require(not new['rail'] and dest['type'] != 'POWER' and len(new['pins']) >= 2,
                    '短接只允许两个已接线的非供电信号网')
            operation.update(op='merge', to=to)
            moved = old['pins']
        else:
            require(source['type'] in ('INPUT', 'BIDIR') and new['rail'] and new['rail'] == fault['rail']
                    and peer.split('.')[0] == to.split('.')[0] != pin.split('.')[0],
                    '传感器卡死需将接收脚从信号端改接到同一传感器的指定参考轨端点')
            operation.update(op='rewire', to=to)
            moved = [pin]
        expected[_group(new, new['pins'])] -= 1
        expected[_group(new, new['pins'] + moved)] += 1
    else:
        expected['', (pin,)] += 1
    return operation, +expected


def _edit(out, project, signature, operation, preview, report):
    plan = out / 'edit.plan.json'
    diagnostics.write_new(plan, dict(sourceSha256=signature, operations=[operation]))
    work = out / ('preview' if preview else 'injected')
    args = SimpleNamespace(command='edit', project=project, out=work, plan=plan, sha256=None, firmware=None,
                           preview=preview, verify=False, replay=None, sdf=None, pds=None)
    child = new_report('edit')
    child['checks'] = {}
    try:
        code = edit.execute(args, child) or 0
    finally:
        if 'evaluation' in child:
            report['evaluation'] = child['evaluation']
    require(code == 0, f'edit 退出码 {code}')
    result = child['result']
    require(child['inputs']['project'] == signature and [s['operation'] for s in result['steps']] == [operation]
            and result['changedMembers'] == ['ROOT.DSN'], '编辑超出一个根图接线变量')
    diagnostics.write_new(work / 'edit.report.json', diagnostics.finish(child, code))
    return result


def _copy(project, folder, hashes):
    folder.mkdir()
    # 不与源工程或其他阶段共享可写的工程、固件 inode。
    for name, expected in hashes.items():
        path = project.parent / name
        require(not path.is_symlink(), f'输入为链接 {path}')
        raw = path.read_bytes()
        require(sha(raw) == expected, f'复制前摘要变化 {path}')
        with (folder / name).open('xb') as stream:
            stream.write(raw)


def _read_copy(folder, name, hashes, tracked):
    require(not folder.is_symlink(), f'证据目录为链接 {folder}')
    for filename, expected in hashes.items():
        path = evidence_file(folder, filename, expected)
        tracked[path] = expected
    project = folder / name
    data, files = injection._read(project, hashes[name])
    return data, files


def _native(args, report, phases):
    from . import edit_native
    from .instrument_cli import desktop_path

    checks = report['checks']
    if args.sdf:
        report['stage'] = 'injectedSdf'
        data, _ = phases['injected']
        signature = edit_native.verify_sdf(args.sdf, args.project.name, data, report)
        edit._check(report, 'sdf', report['inputs']['sdf'], signature)
        checks['injectedSdf'] = 'pass'
    if args.verify:
        report['stage'] = 'native'
        exe = desktop_path(args.pds)
        native = report['result']['native'] = {}
        for phase, (data, files) in phases.items():
            child = new_report('edit')
            child.update(checks={}, result={})
            try:
                edit_native.verify(exe, Path(data['source']['path']), data, files, child)
            finally:
                native[phase] = dict(stage=child.get('stage'), checks=child['checks'], evidence=child['result'])
                if 'evaluation' in child:
                    report['evaluation'] = child['evaluation']
            if not all(child['checks'].get(k) == 'pass' for k in ('nativeSave', 'nativeReopen', 'sdfComparison')):
                raise EvidenceMissing(f'{phase} 未完成原生另存和重开检查')
            checks[phase + 'Sdf'] = 'pass'
        checks['native'] = 'pass'


def _run(args, report, tracked):
    project, out = args.project, args.out
    checks, inputs, result = report['checks'], report['inputs'], report['result']
    report['stage'] = 'plan'
    require(not args.pds or args.verify, '--pds 仅用于 --verify')
    require(not (args.verify and args.review), '--review 只读旧目录，原生重开请用 --recover 或新实验')
    for key in ('project', 'plan', 'sdf'):
        path = getattr(args, key)
        if path:
            require(not path.is_symlink(), f'输入为链接 {path}')
            tracked[path] = inputs[key] = digest(path)
    require(project.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程')
    plan = read_json(args.plan)
    json.dumps(plan, ensure_ascii=False, allow_nan=False).encode('utf-8')
    keys(plan, {'schemaVersion', 'sourceSha256', 'firmwareSha256', 'fault'}, set(), 'plan')
    require(type(plan['schemaVersion']) is int and plan['schemaVersion'] == 1, '需要 schemaVersion 1')
    edit._check(report, 'sourceSha256', plan['sourceSha256'], inputs['project'])
    before, _ = injection._read(project, inputs['project'])
    firmware = edit._firmware(project, before)
    tracked.update(firmware)
    inputs['firmware'] = {p.name: v for p, v in firmware.items()}
    edit._check(report, 'firmwareSha256', plan['firmwareSha256'], inputs['firmware'])
    operation, expected = _compile(before, plan['fault'])
    result.update(fault=plan['fault'], operation=operation, baselineSha256=inputs['project'])
    checks['plan'] = 'pass'

    prior = args.review or args.recover
    name = project.name
    original = {**inputs['firmware'], name: inputs['project']}
    report['stage'] = 'baseline'
    root = args.review or out
    if not args.review:
        _copy(project, out / 'baseline', original)
    baseline, _ = _read_copy(root / 'baseline', name, original, tracked)
    checks['baseline'] = 'pass'
    report['stage'] = 'injection'
    edited = _edit(out, root / 'baseline' / name, inputs['project'], operation, bool(prior), report)
    binding = dict(sourceSha256=inputs['project'], firmwareSha256=inputs['firmware'], planSha256=inputs['plan'],
                   project=name, operation=operation)
    if prior:
        receipt = evidence_file(prior, 'injection.json')
        result['prior'] = str(prior)
        tracked[receipt] = inputs['injection'] = digest(receipt)
        record = read_json(receipt)
        json.dumps(record, ensure_ascii=False, allow_nan=False).encode('utf-8')
        keys(record, set(binding) | {'injectedSha256'}, set(), 'injection.json')
        signature = record.pop('injectedSha256')
        edit._check(report, 'binding', binding, record)
    else:
        signature = edited['projectSha256']
    require(isinstance(signature, str) and signature != inputs['project'], '注入件摘要无效或未发生变化')
    injected_hashes = {**inputs['firmware'], name: signature}
    if args.recover:
        _read_copy(prior / 'injected', name, injected_hashes, tracked)
        _copy(prior / 'injected' / name, out / 'injected', injected_hashes)
    injected, members = _read_copy(root / 'injected', name, injected_hashes, tracked)
    actual = {k: sha(v) for k, v in members.items()}
    edit._check(report, 'members', {k: v['projectSha256'] for k, v in edited['members'].items()}, actual)
    checks['injection'] = 'pass'
    report['stage'] = 'singleVariable'
    delta = diff(baseline, injected)
    require(network_counts(injected) == expected and not delta['electricalEqual'], '故障端点分区与单一操作不符')
    require(not (delta['components'] or delta['properties'] or delta['power'] or delta['firmware'])
            and set(delta['geometry']) <= {'wires', 'junctions', 'terminals'}, '出现其他器件、属性、位置、供电配置或固件变化')
    edit._check(report, 'delta', edited['preview'], delta)
    checks['singleVariable'] = 'pass'
    result.update(injectedSha256=signature, injection=delta)
    if not args.review:
        receipt = out / 'injection.json'
        diagnostics.write_new(receipt, dict(binding, injectedSha256=signature))
        tracked[receipt] = digest(receipt)

    report['stage'] = 'recovery'
    if not args.review:
        _copy(root / 'baseline' / name, out / 'recovered', original)
    recovered, restored = _read_copy(root / 'recovered', name, original, tracked)
    comparison = diff(before, recovered)
    reversal = diff(injected, recovered)
    require(comparison['electricalEqual'] and not comparison['geometry'] and
            reversal['nets']['removed'] == delta['nets']['added'] and reversal['nets']['added'] == delta['nets']['removed'],
            '恢复件未还原基线或未撤销故障端点')
    paths = [root / phase / name for phase in ('baseline', 'injected', 'recovered')]
    for filename in original:
        copies = [path.with_name(filename) for path in paths]
        for i, path in enumerate(copies):
            require(not any(path.samefile(other) for other in copies[:i]), f'不同阶段共享文件 {path}')
    result.update(recoveredSha256=inputs['project'], recovery=reversal, baselineComparison=comparison,
                  projects={p.parent.name: str(p) for p in paths})
    checks['recovery'] = 'pass'
    if not args.review:
        report['published'] = [str(p.parent / f) for p in paths for f in original]
    _native(args, report, {'injected': (injected, members), 'recovered': (recovered, restored)})


def _prepare(args, report):
    report['stage'] = 'input'
    args.project = args.project.absolute()
    require(not args.out.is_symlink() and not args.out.exists(), f'需要全新输出目录 {args.out}')
    args.out = args.out.resolve()
    for mode in ('review', 'recover'):
        prior = getattr(args, mode)
        if prior:
            require(not prior.is_symlink() and not args.out.is_relative_to(prior.resolve()), '请在旧记录目录之外操作')
            setattr(args, mode, prior.resolve())
    args.out.mkdir(parents=True)
    report['reportPath'] = str(args.out / 'fault.report.json')


def execute(args, report):
    if not report:
        report.update(new_report('fault'))
    report['result'] = dict(mode='review' if args.review else 'recover' if args.recover else 'inject',
                            scope='ROOT.DSN 静态接线，按基线快照独立恢复。未测运行状态、实际掉电或功能自恢复。')
    checks = report['checks'] = dict.fromkeys(('plan', 'baseline', 'injection', 'singleVariable', 'recovery',
                                              'originalsUnchanged', 'injectedSdf', 'recoveredSdf', 'native',
                                              'execution', 'capture', 'function', 'powerLoss'), 'untested')
    tracked = {}
    try:
        _prepare(args, report)
        try:
            _run(args, report, tracked)
        finally:
            if tracked:
                stage = report['stage']
                report['stage'] = 'originalsUnchanged'
                for path, signature in tracked.items():
                    require(not path.is_symlink(), f'文件被替换为链接 {path}')
                    edit._check(report, str(path), signature, digest(path))
                checks['originalsUnchanged'] = 'pass'
                report['stage'] = stage
        report['stage'] = 'complete'
        code = 0
    except (ValueError, AssertionError, BadZipFile, EvidenceMissing, OSError, ImportError) as exc:
        code = 3 if isinstance(exc, EvidenceMissing) else 2 if isinstance(exc, (OSError, ImportError)) else 1
        report['error'] = str(exc) or type(exc).__name__
        if code == 1:
            checks[report['stage']] = 'fail'
    diagnostics.finish(report, code, target=str(args.project))
    if 'reportPath' in report:
        diagnostics.write_new(Path(report['reportPath']), report)
    return code
