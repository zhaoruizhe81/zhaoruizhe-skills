"""check-project：从成品重建电气视图，独立列示旧快照、条件判定和历史记录。"""
from collections import Counter, defaultdict
from pathlib import Path

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest, evidence_file, fingerprint
from .validation import read_snapshot_json
from . import diagnostics, erc, inspection, snapshots
from .erc_loads import estimate
from .project_erc_model import Circuit
from .project_erc_rules import SOURCES, phases, supplies


def register(sub):
    cmd = add_command(sub, 'check-project')
    cmd.add_argument('project', type=Path, help='已有 .pdsprj 工程')
    cmd.add_argument('--manifest', type=Path, help='同版 v1、v2 或多节点 v3 清单')
    cmd.add_argument('--electrical', type=Path, help='真库电气快照，核对同版属性、脚型和网络')
    cmd.add_argument('--conditions', type=Path, help='分阶段引脚与供电声明 JSON')
    cmd.add_argument('--native-report', type=Path, help='同一工程的 verify 回执和同目录 erc.txt')
    cmd.add_argument('--wave-report', type=Path, help='完整原生采集目录下的 wave.report.json，须配套 --wave-plan')
    cmd.add_argument('--wave-plan', type=Path, help='采集时使用的通道和时间窗 JSON')
    cmd.add_argument('--dynamic', type=Path, help='逐网、逐时窗的运行工况 JSON，配合 wave 或 analog 原始记录')
    cmd.add_argument('--analog-report', type=Path, help='完整原生采集目录下的 analog.report.json，须配套 --analog-plan')
    cmd.add_argument('--analog-plan', type=Path, help='模拟采集使用的原始通道、激励和时间窗 JSON')
    cmd.add_argument('--waivers', type=Path, help='本命令的告警豁免，绑定整张电路与阶段条件')
    cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')


def _review(c, binding, waivers):
    for item in c.issues:
        item['fingerprint'] = fingerprint([binding, item['fingerprint'], item['origin']])
    # 仅允许明确的告警豁免。输入矛盾、接线错误、未测项和旧 check 的豁免不可放行。
    eligible = [i if i['severity'] == 'warning' else dict(i, severity='untested') for i in c.issues]
    return erc._apply_waivers(eligible, waivers if waivers is not None else [])


def _coverage(c, parts):
    gaps = defaultdict(set)
    by_ref = defaultdict(set)
    for issue in c.issues:
        if issue['severity'] == 'untested':
            for key in issue['nets']:
                gaps[key].add(issue['rule'])
            for ref in issue['refs']:
                by_ref[ref].add(issue['rule'])
    for ref, part in parts.items():
        part['missing'].extend(sorted(by_ref[ref]))
        part['pins'] = {label: dict(type=p['type'], pads=p['pads'], hidden=p['hidden'], net=p['raw'])
                        for label, p in c.parts[ref]['pins'].items()}
    unbonded = set(c.unbonded)
    nets = {}
    for key, row in c.raw.items():
        excluded = bool(unbonded.intersection(row['pins']))
        rules = set(c.covered[key])
        if not excluded:
            rules.update(('NET.OUTPUT_RAIL', 'NET.OUTPUT_CONFLICT'))
        nets[key] = dict(row, rules=sorted(rules), untested=sorted(gaps[key]), excluded=excluded)
    known = sum(len(p['rules']) > 1 for p in parts.values())
    total = sum(sum(row.values()) for row in c.rules.values())
    deferred = sum(row['untested'] for row in c.rules.values())
    return dict(components=len(parts), withModelOrPassiveRules=known, byRef=parts,
                rawNetworks=len(nets), electricalNetworks=len(c.nets),
                topologyChecked=sum(not n['excluded'] for n in nets.values()), byNet=nets,
                ruleEvaluations=dict(total=total, decided=total-deferred, untested=deferred),
                singlePins=c.single, unbonded=sorted(unbonded),
                normalization='single-5V: +5V & VCC/VDD → VCC' if c.legacy else 'separate-rails',
                rules={name: dict(v) for name, v in sorted(c.rules.items())})


def _reference(c, electrical):
    if electrical is None:
        return dict(status='untested', reason='未提供真库快照')
    result = dict(designId=electrical['designId'], digest=electrical['digest'], libraries=electrical['libraries'])
    if c.manifest.get('schemaVersion') == 3:
        result['scope'] = '旧 check 仅识别单 mcu，v3 快照对照只含通用规则。节点检查见 result.nodes。'
    old = erc.check(electrical)
    rows = []
    for i in old['issues']:
        matches = [j for j in c.issues if j['rule'] == i['rule'] and j['pins'] == i['pins']]
        row = dict(rule=i['rule'], pins=i['pins'], severity=i['severity'], fingerprint=i['fingerprint'],
                   projectSeverities=[j['severity'] for j in matches])
        if not matches:
            if i['rule'] == 'NET.PIN_TYPE':
                row['review'] = ('逐脚检查 MCU.POWER、HIDDEN.BINDING 和 MODEL.L293D_SUPPLY。'
                                 '未登记器件的电源脚仍列在 NET.PIN_TYPE。')
            elif i['rule'] == 'NET.INPUT_DRIVE' and any(c.system_pins.get(p) == 'regulator' for p in i['pins']):
                row['review'] = 'VCAP 是稳压器电容支路，见对应节点 STM32.VCAP 的接线和容值记录。'
            else:
                row['review'] = '按成品端点与实际属性重新计算，核对 SNAPSHOT 差异和成品未覆盖项。'
        rows.append(row)
    return dict(result, status=old['status'], issues=rows, loads=old['loads'])


def check_project(extracted, *, manifest=None, electrical=None, conditions=None, waivers=None,
                  dynamic=None, capture=None, dynamic_dir=None):
    """输入为工程详细回读结果，清单和快照由调用者按对应版本校验。"""
    if not extracted.get('complete') or extracted.get('omissions') or not extracted.get('nets'):
        raise EvidenceMissing('需要完整的根图、器件库记录、网络和供电绑定')
    if electrical is not None:
        if manifest is not None and manifest != electrical['manifest']:
            raise ValueError('清单与电气快照不同版')
        manifest = electrical['manifest']
    c = Circuit(extracted, manifest or {})
    c.compare_manifest()
    c.compare_snapshot(electrical)
    c.systems()
    checked, parts = supplies(c)
    for key in sorted(c.nets):
        c.network(key, checked)
    loads = estimate(c)
    reference = _reference(c, electrical)
    stage_results = phases(c, conditions, loads)
    binding = c.binding(conditions)
    extra = {}
    if dynamic is not None:
        from .dynamic_erc import evaluate
        result = evaluate(c, extracted['source']['sha256'], dynamic, capture,
                          dynamic_dir=dynamic_dir)
        extra['dynamic'] = result
        binding = fingerprint([binding, dynamic, result['captureSha256'],
                               result['electricalProfiles']])
    reviewed = _review(c, binding, waivers)
    order = {'error': 0, 'untested': 1, 'warning': 2, 'info': 3}
    issues = sorted(c.issues, key=lambda i: (order[i['severity']], i['evidence'].get('startPs', -1),
                                             i['rule'], i['pins']))
    active = [i for i in issues if not i['waived']]
    static = [i for i in active if not i['rule'].startswith('DYNAMIC.')]
    checks = {'offlineErc': erc._status(static), 'nativeErc': 'untested', 'execution': 'untested', 'input': 'untested',
              'capture': 'untested', 'function': 'untested', 'analogVoltage': 'untested', 'measuredCurrent': 'untested'}
    if extra:
        checks['dynamicErc'] = extra['dynamic']['status']
        checks['historicalVoltage'] = extra['dynamic']['checks']['voltage']
    for field, prefix, requested in [('manifest', 'MANIFEST.', manifest), ('snapshot', 'SNAPSHOT.', electrical),
                                     ('conditions', 'PHASE.', conditions)]:
        selected = [i for i in active if i['rule'].startswith(prefix) or
                    field == 'manifest' and 'node' in i and i['rule'] != 'STM32.IO_5V']
        checks[field] = erc._status(selected) if requested else 'untested'
    return dict(status=erc._status(active), checks=checks, rawStatus=erc._status(issues), **extra,
                ruleVersion=1, binding=binding, coverage=_coverage(c, parts), nodes=c.node_checks,
                capabilities=dict(source='ROOT.DSN DEVICE / ROOT.CDB / PWRRAILS.DAT', rules=SOURCES,
                                  power=c.power, firmware=c.firmware),
                snapshotReference=reference, loads=loads, phases=stage_results, assessments=c.assessments,
                issues=issues, waivers=reviewed, counts=dict(Counter(i['severity'] for i in active)),
                firstDifference=next((i for i in active if i['severity'] != 'info'), None),
                limits=['成品只读。声明仅约束指定阶段和网络，未恢复固件运行时寄存器与使能时序。',
                        ('动态窗口仅复核历史记录及工况假设。未在本次运行中采集电压、电流或负载。' if extra else
                         '输入偏置、灌电流及电压路径为静态检查。未实测模拟电压、电流或负载。'),
                        '历史原生 ERC、数字回放和离线判定相互独立。未测项不因声明或数字边沿消失。'])


def _native(path, sha):
    from .verify_review import parse_erc
    row = read_snapshot_json(path)
    if row['command'] != 'verify' or row['inputs']['project'] != sha or row.get('originalsUnchanged') is False:
        raise ValueError('原生 ERC 回执与工程摘要不符或原件已变更')
    entry = row.get('erc', {})
    check = row['checks']['erc']
    # 历史回执中的路径来自另一台机器，只查固定相邻文件。
    text = evidence_file(path.parent, 'erc.txt')
    raw = text.read_text(encoding='utf-8-sig')
    count, reason = None, None
    try:
        count = parse_erc(raw)
        status = 'pass'
    except EvidenceMissing as exc:
        status, reason = 'untested', str(exc)
    except ValueError as exc:
        status, reason = 'fail', str(exc)
    if status == 'untested' and check['status'] == 'pass':
        raise EvidenceMissing(reason)
    if status != check['status'] or entry.get('errors') != count or (count is not None and type(entry['errors']) is not int):
        raise ValueError('原生 ERC 回执与 OCR 原文判定或计数矛盾')
    text_sha = digest(text)
    archived = None
    if 'reviewSha256' in entry:
        review = read_snapshot_json(evidence_file(path.parent, 'erc-review.json', entry['reviewSha256']))
        if (review['textSha256'] != text_sha or review['status'] != status or review.get('errors') != count or
                entry.get('numericCount') != review.get('numericCount')):
            raise ValueError('原生 ERC 复核记录与 OCR 原文不一致')
        evidence_file(path.parent, 'erc.png', review['imageSha256'])
        archived = dict(reviewSha256=entry['reviewSha256'], imageSha256=review['imageSha256'],
                        numericCount=review.get('numericCount'), explicitNo=review.get('explicitNo'), line=review.get('line'))
    return dict(source='verify.report', status=status, reason=reason, errors=count, textSha256=text_sha, method=entry.get('method'),
                reportedStatus=check, archivedImageReview=archived, currentRun='untested', imageReview='untested')


def _channels(records, kind):
    for record in records:
        if record['kind'] == kind:
            for pin, name in zip('ABCD', record['channels'], strict=False):
                target = record['targets'][pin]
                yield name, {'net': target['sourceNet'], 'endpoint': target['endpoint']}


def _observations(reviewed, path):
    trace, doc = reviewed.capture, reviewed.receipt
    result = doc['result']
    digital = dict(_channels(result['instruments'], 'digitalRecorder'))
    voltage = dict(_channels(result['instruments'], 'spiceRecorder'))
    for file, names in trace.groups.items():
        for name in names:
            if name in voltage:
                voltage[name].update(file=file, rows=trace.analog[name])
            else:
                digital[name].update(file=file, rows=trace.digital[name])
    return dict(startPs=trace.start_ps, endPs=trace.end_ps, digital=digital, analog=voltage, reportSha256=digest(path),
                projectSha256=doc['inputs']['project'], firmware=result['firmware'])


def _wave(path, plan, data, project, capture=None):
    from . import wave

    if any(item['status'] != 'present' for item in data['firmware']):
        raise EvidenceMissing('复判数字采集需要原工程的相邻固件')
    reviewed = wave.review(path.parent, project, plan, receipt_path=path)
    doc = reviewed.receipt
    binding, result = doc['binding'], doc['result']
    firmware = {item['program']: item['sha256'] for item in data['firmware']}
    if doc['inputs']['project'] != data['source']['sha256'] or binding['firmware'] != firmware:
        raise ValueError('数字采集回执、工程、固件或通道清单不匹配')
    if capture is not None:
        capture.update(_observations(reviewed, path))
    return dict(source='wave.raw', channels=reviewed.plan['channels'], raw=binding['raw'],
                summary=result['summary'], groups=result['groups'],
                binding=binding, traceSha256=doc['traceSha256'],
                currentRun='untested', scope='仅数字网电平，未识别驱动主体、模拟幅值或输出类型')


def _analog(path, plan, project, capture):
    from . import analog

    if path.name != 'analog.report.json':
        raise ValueError('--analog-report 须指定原始 analog.report.json')
    reviewed = analog.review(path.parent, project, plan)
    doc, data = reviewed.receipt, reviewed.plan
    binding, result = doc['binding'], doc['result']
    if result['firmware'] and doc['checks'].get('firmwareCopy') != 'pass':
        raise ValueError('模拟采集缺少固件副本校验')
    observed = _observations(reviewed, path)
    source = data.get('source')
    capture.update(observed, maxStepPs=data['maxStepPs'],
                   sourceNet=observed['analog'][source['channel']]['net'] if source else None)
    return {'source': 'analog.raw', 'currentRun': 'untested', 'binding': binding, 'traceSha256': doc['traceSha256'],
            'sampler': result['sampler'], 'reference': result['reference'], 'unit': result['unit'],
            'sourceModel': source, 'channels': data['channels'], 'digital': data.get('digital', {}),
            'groups': result['groups'], 'planStatus': doc['status'],
            'scope': '复算历史 SPICE 接受点及同会话数字帧，原计划断言单列。'}


def _load_manifest(path):
    from .manifest import load_manifest
    from .multi_manifest import is_v3, load_manifest as load_v3
    return load_v3(path) if is_v3(path) else load_manifest(path)


def execute(args, report):
    analog_plan = getattr(args, 'analog_plan', None)
    analog_report = getattr(args, 'analog_report', None)
    dynamic_path = getattr(args, 'dynamic', None)
    if bool(args.wave_plan) != bool(args.wave_report):
        raise ValueError('--wave-plan 与 --wave-report 需要一起提供')
    if bool(analog_plan) != bool(analog_report):
        raise ValueError('--analog-plan 与 --analog-report 需要一起提供')
    if analog_report and (not dynamic_path or args.wave_report):
        raise ValueError('--analog-report 需配合 --dynamic，同窗数字通道须来自同一场 analog 采集')
    report['stage'] = 'input'
    data = inspection.inspect_project(args.project, detailed=True, report=report)
    report['source'] = dict(data['source'], release=data.get('release'), fileVersion=data.get('fileVersion'))
    report['checks']['readback'] = 'pass' if data['complete'] else 'untested'
    if not data['complete']:
        report.update(reason=data['reason'], result=dict(omissions=data['omissions'], coverage=data['coverage']))
        diagnostics.finish(report, 3)
        report['diagnostics'] = [dict(code='PROJECT.' + gap['code'], stage='readback', severity='untested',
                                      object=gap['source'], expected='完整根图和电气网络', actual=gap['reason'],
                                      message=gap['reason'], evidence=dict(offset=gap['offset'], path=f'/result/omissions/{i}'))
                                 for i, gap in enumerate(data['omissions'])]
        return 3
    report['stage'] = 'binding'
    paths = {k: v for k, v in vars(args).items() if isinstance(v, Path) and k != 'output'}
    for k, v in paths.items():
        if k != 'project':
            report['inputs'][k] = digest(v)
    manifest = _load_manifest(args.manifest) if args.manifest else None
    electrical = snapshots.load(args.electrical, 'electrical', manifest) if args.electrical else None
    conditions = read_snapshot_json(args.conditions) if args.conditions else None
    dynamic = read_snapshot_json(dynamic_path) if dynamic_path else None
    if dynamic_path and not isinstance(dynamic, dict):
        raise ValueError('--dynamic 需要运行工况对象')
    waivers = read_snapshot_json(args.waivers) if args.waivers else None
    if (args.conditions and conditions is None) or (args.waivers and waivers is None):
        raise ValueError('条件或豁免文件不可为 null')
    history = report['history'] = {}
    capture = {} if dynamic is not None else None
    try:
        if args.native_report:
            history['nativeErc'] = _native(args.native_report, data['source']['sha256'])
        if args.wave_report:
            history['digital'] = _wave(args.wave_report, args.wave_plan, data, args.project, capture)
        if analog_report:
            history['analog'] = _analog(analog_report, analog_plan, args.project, capture)
    except EvidenceMissing as exc:
        if dynamic is None or args.native_report and 'nativeErc' not in history:
            raise
        # 仍能从工况本身判明并驱等错误。缺帧时不得采用已解析的局部证据。
        capture.clear()
        history['missing'] = str(exc)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f'历史记录字段缺失或无效 {exc}') from exc
    report['stage'] = 'projectErc'
    result = check_project(data, manifest=manifest, electrical=electrical, conditions=conditions, waivers=waivers,
                           dynamic=dynamic, capture=capture,
                           dynamic_dir=dynamic_path.parent if dynamic_path else None)
    if dynamic and 'electricalProfile' in dynamic:
        profile = result['dynamic']['electricalProfiles']['project']
        report['inputs']['electricalProfile'] = profile['sha256']
        paths['electricalProfile'] = dynamic_path.parent / profile['file']
    if any(digest(path) != report['inputs'][key] for key, path in paths.items()):
        raise ValueError('检查期间输入发生变化')
    report['result'] = result
    report['checks'].update(result['checks'])
    native = history.get('nativeErc')
    states = {result['status']}
    if native:
        report['checks']['historicalErc'] = native['status']
        states.add(native['status'])
    code = 1 if 'fail' in states else 3 if 'untested' in states else 0
    if not code:
        report['stage'] = 'complete'
    diagnostics.finish(report, code)
    report['diagnostics'] = [dict(code=i['rule'], stage=i.get('phase', 'projectErc'), severity=i['severity'],
                                  object=i['pins'] or i.get('node') or i['evidence'].get('ref') or i['origin'],
                                  message=i['message'], expected=i['evidence'].get('expected', i['suggestion']),
                                  actual=i['evidence'].get('actual', i['evidence']),
                                  evidence=dict(origin=i['origin'], nets=i['nets'], fingerprint=i['fingerprint'],
                                                path=f'/result/issues/{j}'))
                             for j, i in enumerate(result['issues']) if not i['waived']]
    if native and native['status'] != 'pass':
        level = 'error' if native['status'] == 'fail' else 'untested'
        diag = dict(code='HISTORY.NATIVE_ERC', stage='history', severity=level, object='erc.txt',
                    message=native['reason'], expected='原生 ERC 已明确通过', actual=native['status'],
                    evidence=dict(path='/history/nativeErc', textSha256=native['textSha256']))
        if result['status'] == 'pass' or (level == 'error' and result['status'] != 'fail'):
            report['diagnostics'].insert(0, diag)
        else:
            report['diagnostics'].append(diag)
    return code
