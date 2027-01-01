"""在完整回读的单张根图副本上增加仪表，独立核对接线、属性和可选原生网表。"""

from collections import Counter, defaultdict
from dataclasses import replace
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import inspection
from .engine import sha
from .instruments import (DC_MODELS, DEVICES, LOGIC_BUSES, LOGIC_SDF, RAILS, SCOPE_FLAGS, SCOPE_SETTINGS, InstrumentPlan, _bindings,
                          _fields, _instruments, _parse_sdf, _read_plan, _sdf_name, _unquote,
                          decimal_value, endpoint, keys, require)
from .net_targets import Targets, check_sdf
from .pipeline import EvidenceMissing, digest


def _read(path, expected=None):
    before = expected or digest(path)
    files, members = inspection._archive(path)
    # _inspect 依赖 _archive 的子集来识别额外图纸，核对完整性后再补齐其他成员。
    data = inspection._inspect(path, files, members, detailed=True)
    if not data['complete']:
        reason = f'工程回读不完整 {path.name}：{data["reason"]}'
        if expected is not None:
            raise EvidenceMissing(reason)
        raise ValueError(reason)
    with ZipFile(path) as archive:
        files = {name: files[name] if name in files else archive.read(name) for name in members}
    require(digest(path) == before, f'读取期间工程摘要变化 {path}')
    data['source'] = dict(path=str(path), sha256=before, members=members, unchanged=True)
    return data, files


def _check_base(base, source):
    keys(base, {'parts', 'nets'}, set(), 'base')
    parts, nets = base['parts'], base['nets']
    require(isinstance(parts, list) and all(isinstance(p, str) for p in parts)
            and Counter(parts) == Counter(c['ref'] for c in source['components']), 'base.parts 与原工程不符')
    require(isinstance(nets, list) and all(isinstance(net, list) and net and all(isinstance(p, str) for p in net)
                                           for net in nets), 'base.nets 需要非空端点数组')
    # v1 的 @RAIL.3V3 / @RAIL.5V 和 extract 的实际轨名均可使用。
    def expected(aliases):
        rows = []
        for net in source['nets']:
            pins = list(net['pins'])
            rail = net['rail']
            if rail:
                pins.append('@RAIL.' + aliases.get(rail, rail))
            rows.append(tuple(sorted(p.upper() for p in pins)))
        return Counter(rows)

    given = Counter(tuple(sorted(p.upper() for p in net)) for net in nets)
    require(given == expected({}) or given == expected(RAILS), 'base.nets 与原工程完整网络不符')


def _plan(path, source):
    data = _read_plan(path)
    if 'base' in data:
        _check_base(data['base'], source)
    return _bind(data['instruments'], source)


def _bind(rows, source):
    targets = Targets(source)

    def resolve(text):
        require(isinstance(text, str) and text.strip(), f'无效仪表目标 {text!r}')
        if text.upper().startswith('@LOCAL.'):
            return endpoint(text)
        return targets.endpoint(text)

    instruments = _instruments(rows, resolve=resolve, optional={'at'})
    occupied = {c['ref'].upper().split(':', 1)[0] for group in ('components', 'terminals', 'generators')
                for c in source[group]}
    uid = max((c['uid'] for c in source['components']), default=0)
    bound, positions, records = [], {}, []
    touched, split = set(), set()
    for inst, row in zip(instruments, rows):
        require(inst.ref not in occupied, f'仪表位号与原图冲突 {inst.ref}')
        uid += 1
        sdf_ref = f'{DEVICES[inst.kind][0]}#{uid:04X}'
        require(inst.sdf_ref in (None, sdf_ref), f'{inst.ref}.sdfRef 应为 {sdf_ref}')
        bound.append(replace(inst, sdf_ref=sdf_ref))
        if 'at' in row:
            positions[inst.ref] = row['at']
        pins = {}
        for pin, target in inst.pins.items():
            text = row['pins'].get(pin)
            net = targets.net(text) if target and target[0] != '@LOCAL' else None
            if net and net['id'] in split:
                require(text.upper() == '.'.join(target).upper(),
                        f'{inst.ref}.{pin} 串入电流表后须用明确引脚指定分网端点')
            pins[pin] = dict(requested=text, endpoint='.'.join(target) if target else None,
                             sourceNet=net['id'] if net else None, rail=net['rail'] if net else None)
            if inst.kind == 'i2cDebugger' and pin in ('SDA', 'SCL'):
                other = 'SCL' if pin == 'SDA' else 'SDA'
                require(net and not net['rail'] and not any(p.upper().endswith('.' + other) for p in net['pins']),
                        f'{inst.ref}.{pin} 需要独立信号网，当前接到供电或 {other}')
        if inst.kind == 'i2cDebugger':
            require(pins['SDA']['sourceNet'] != pins['SCL']['sourceNet'], f'{inst.ref}.SDA 和 SCL 连接同一网络')
        record = dict(ref=inst.ref, kind=inst.kind, sdfRef=sdf_ref, uid=uid, targets=pins)
        if inst.kind == 'dcAmmeter':
            net = targets.net(pins['+']['requested'])
            require(net['id'] not in touched and not net['rail'] and not net['terminals'] and
                    len(net['wireOffsets']) == 1 and len(net['pins']) == 2 and
                    set(net['pins']) == {p['endpoint'] for p in pins.values()} and
                    all(p['requested'].upper() == p['endpoint'].upper() for p in pins.values()),
                    f'{inst.ref} 仅支持在两脚直连的独立网上串入电流表，请先接电流表并明确指定两端引脚')
            record['seriesCut'] = dict(sourceNet=net['id'], wireOffset=net['wireOffsets'][0], pins=net['pins'])
            split.add(net['id'])
        touched.update(p['sourceNet'] for p in pins.values())
        records.append(record)
    return InstrumentPlan(tuple(bound), None), positions, records


def _router(before, positions, records):
    from .injection_route import make_router
    router = make_router(before, positions)
    cuts = {r['ref']: r['seriesCut'] for r in records if 'seriesCut' in r}
    if not cuts:
        return router

    def route(objects, inst, device, uid):
        if inst.kind == 'dcAmmeter':
            cut = cuts[inst.ref]
            ptr = cut['wireOffset']
            wires = [o for o in objects if o.offset == ptr and o.points]
            ends = [pin for o in objects for pin, link in zip(o.pins, o.pointers) if link == ptr]
            require(len(wires) == 1 and len(ends) == 2 and set(ends) == set(inst.pins.values()),
                    f'{inst.ref} 串入点的实际导线端点不符')
            objects.remove(wires[0])
            for obj in objects:
                if ptr in obj.pointers:
                    obj.pointers = tuple(0 if link == ptr else link for link in obj.pointers)
        router(objects, inst, device, uid)

    return route


def _stable(row):
    # 绝对偏移及提取时生成的网号可随重布线改变，连通性由完整网络单独核对。
    obj = {k: v for k, v in row.items() if k not in ('dsnOffset', 'cdbOffset', 'pins')}
    obj['pins'] = [{k: v for k, v in pin.items() if k not in ('wireOffset', 'net')} for pin in row['pins']]
    return obj


def _new_terminals(before, after, plan):
    required = {ep[1] for inst in plan.instruments for ep in inst.pins.values() if ep and ep[0] == '@RAIL'}
    hidden = {n['rail'] for n in before['nets'] if n['rail'] and not n['terminals'] and not n['wireOffsets']}
    require(required <= hidden, '只有纯隐藏供电网络允许新增端子')
    specs = {'VCC/VDD': ('POWER', 'VDD', 'PWR'), 'GND': ('GROUND', '', 'GND')}
    old = before['terminals']
    extra = after['terminals'][len(old):]
    require(len(extra) == len(required), f'新增端子数量不符，期望 {len(required)}，读到 {len(extra)}')
    added = {}
    for row in extra:
        require(len(row['pins']) == 1, f'{row["ref"]} 新增端子引脚数不符')
        pin, = row['pins']
        net = next((n for n in after['nets'] if n['id'] == pin['net']), None)
        rail = net and net['rail']
        require(rail in required and rail in specs and rail not in added, f'新增端子电源轨异常 {rail!r}')
        device, label, prefix = specs[rail]
        ref = prefix + str(1 + sum(t['device'] == device for t in old))
        require(row['kind'] == 'terminal' and row['ref'] == ref and row['device'] == device
                and row['properties'] == {'LABEL': label} and pin['role'] == 'visible'
                and pin['name'] == device and pin['wireOffset'] in net['wireOffsets']
                and net['terminals'] == [ref], f'{rail} 新增端子、标签或接线不符，应为 {ref} {label!r}')
        added[rail] = dict(ref=ref, label=label, position=row['position'], net=net['id'])
    return added


def _network(net, added=(), terminal=None):
    terminals = [*net['terminals'], terminal['ref']] if terminal else net['terminals']
    return net['rail'], tuple(sorted(terminals)), tuple(sorted([*net['pins'], *added]))


def _readback(before, after, plan, positions, records):
    terminals = _new_terminals(before, after, plan)
    for group, extra in (('components', len(records)), ('terminals', len(terminals)), ('generators', 0)):
        old, current = before[group], after[group]
        expected = len(old) + extra
        require(len(current) == expected, f'{group} 数量不符，期望 {expected}，读到 {len(current)}')
        for a, b in zip(old, current):
            require(_stable(a) == _stable(b), f'原图 {a["ref"]} 的型号、属性、位置或引脚发生变化')
    require(after['power'] == before['power'], '工程供电绑定发生变化')
    require(after['firmware'] == before['firmware'], '副本与原图固件引用或相邻文件摘要不同')
    added = after['components'][len(before['components']):]
    parts = {row['ref']: (row['device'], row['properties']) for row in added}
    errors = []
    _bindings(plan, parts, errors)
    require(not errors, '仪表属性不符 ' + '，'.join(errors))

    # 基准网络、局部短接和各悬空脚分别分组，保留终端与供电标识，忽略网号重排。
    taps, isolated = defaultdict(list), defaultdict(list)
    split = {r['seriesCut']['sourceNet']: r['seriesCut']['pins'] for r in records if 'seriesCut' in r}
    for inst, record, row in zip(plan.instruments, records, added):
        require(row['kind'] == 'instrument' and row['uid'] == record['uid'] and row['ref'] == inst.sdf_ref,
                f'{inst.ref} 新仪表位号不符，应为 {inst.sdf_ref}')
        if inst.ref in positions:
            require(positions[inst.ref] == row['position'], f'{inst.ref}.at 与实际位置不符')
        record.update(position=row['position'], properties=row['properties'])
        require(Counter(p['name'] for p in row['pins']) == Counter(inst.pins.keys()), f'{inst.ref} 引脚集合不符')
        for p in row['pins']:
            pin = p['name']
            target = record['targets'][pin]
            target['net'] = p['net']
            if target['rail'] in terminals:
                target['terminal'] = terminals[target['rail']]['ref']
            member = f'{row["ref"]}.{pin}'
            if target['sourceNet'] in split:
                taps[target['sourceNet'], target['endpoint']].append(member)
            elif target['sourceNet']:
                taps[target['sourceNet']].append(member)
            else:
                isolated[target['endpoint'] or member].append(member)

    expected = Counter(_network(net, taps[net['id']], terminals.get(net['rail'])) for net in before['nets']
                       if net['id'] not in split)
    expected.update((None, (), tuple(sorted([ep, *taps[net_id, ep]])))
                    for net_id, endpoints in split.items() for ep in endpoints)
    expected.update((None, (), tuple(sorted(group))) for group in isolated.values())
    observed = Counter(_network(net) for net in after['nets'])
    if expected != observed:
        missing = next(iter(expected - observed), None)
        extra = next(iter(observed - expected), None)
        raise ValueError(f'注入后完整网络不符，首个缺失 {missing}，首个多出 {extra}')
    return dict(matched=True, expectedParts=len(before['components']) + len(records),
                actualParts=len(after['components']), expectedNets=sum(expected.values()), actualNets=len(after['nets']),
                instruments={i.ref: i.sdf_ref for i in plan.instruments}, addedTerminals=terminals)


def _meter_baseline(path, after, parts):
    # Passive master values live in PARTLIST's third column, outside the KEY=VALUE property map.
    values = {}
    active = False
    for line in Path(path).read_text(encoding='latin1').splitlines():
        line = line.strip()
        if line.startswith('*'):
            active = line.startswith('*PARTLIST,')
        elif active and line:
            fields = _fields(line)
            values[_sdf_name(_unquote(fields[0]))] = _unquote(fields[2])
    for row in after['components']:
        if row['kind'] == 'instrument':
            continue
        ref = row['ref']
        props = parts[ref][1]
        eid = props.get('EID', '')
        require(re.fullmatch('[0-9A-Fa-f]+', eid) and int(eid, 16) == row['uid'], f'SDF {ref}.EID 不符')
        for key, value in row['properties'].items():
            if key in ('PRIMITIVE', 'MODFILE', 'ELEMENTS', 'PINSWAP') or key.startswith('PIN '):
                if key not in props:
                    continue
            actual = values[ref] if key == 'VALUE' and row['device'] in ('RES', 'CAP', 'CRYSTAL', 'VSOURCE') else props.get(key)
            require(value == actual, f'SDF {ref}.{key} 应为 {value!r}，读到 {actual!r}')


def _sdf_projection(after):
    # SDF exposes each floating bus bit individually. Never discard or merge these nets.
    buses = {f"{c['ref']}.{pin}" for c in after['components'] if c['device'] == DEVICES['logicAnalyser'][0]
             for pin in LOGIC_BUSES}
    if not buses:
        return after
    nets = []
    for net in after['nets']:
        matches = buses.intersection(net['pins'])
        if not matches:
            nets.append(net)
            continue
        require(len(net['pins']) == 1 and not net['rail'] and not net['terminals'] and not net['wireOffsets'],
                '尚未支持已接线的逻辑分析仪总线槽')
        pin, = matches
        buses.remove(pin)
        nets.extend(dict(net, pins=[pin.partition('[')[0] + str(bit)]) for bit in range(8))
    require(not buses, f'逻辑分析仪总线槽缺失 {sorted(buses)}')
    return dict(after, nets=nets)


def _compare_sdf(path, design, after, plan):
    check_sdf(path, design, _sdf_projection(after))
    _, parts, nets = _parse_sdf(path)
    if any(i.kind in DC_MODELS or i.kind == 'logicAnalyser' for i in plan.instruments):
        _meter_baseline(path, after, parts)
    errors = []
    _bindings(plan, parts, errors, sdf=True)
    require(not errors, 'SDF 仪表属性不符 ' + '，'.join(errors))
    models = {device: pins for device, _, pins in DEVICES.values()}
    models[DEVICES['logicAnalyser'][0]] = LOGIC_SDF
    pin_types = {}
    for row in after['components']:
        if row['kind'] != 'instrument':
            continue
        ref = row['ref']
        model, props = parts[ref]
        eid = props.get('EID', '')
        require(re.fullmatch('[0-9a-fA-F]+', eid) and int(eid, 16) == row['uid'], f'SDF {ref}.EID 不符')
        if model in models:
            pin_types[ref] = models[model]
        if model == DEVICES['i2cDebugger'][0]:
            for key in ('ADDRESS1', 'ADDRESS2'):
                require(props.get(key, '').strip() == row['properties'].get(key, '').strip(),
                        f'SDF {ref}.{key} 与工程不符')
        for key, value in row['properties'].items():
            if key == 'PRIMITIVE':  # 8.17 逻辑 SDF 省略该 DSN 内部属性。
                continue
            if key == 'MODFILE' and model in (DEVICES['dcVoltmeter'][0], DEVICES['dcAmmeter'][0]) and key not in props:
                continue
            actual = props.get(key)
            equal = actual is not None and (actual == value if key == 'LOAD' else actual.upper() == value.upper())
            if not equal and ((model == DEVICES['oscilloscope'][0] and key in SCOPE_SETTINGS - SCOPE_FLAGS) or
                              (model == DEVICES['logicAnalyser'][0] and key in {'HORIZVAL', 'HORIZSCALE'})):
                require(actual is not None, f'SDF {ref} 缺少 {key}')
                equal = decimal_value(actual) == decimal_value(value)
            require(equal, f'SDF {ref}.{key} 应为 {value!r}，读到 {actual!r}')
    for entries in nets.values():
        for ref, kind, pin in entries:
            if ref in pin_types:
                require(pin_types[ref].get(pin) == kind, f'SDF {ref}.{pin} 引脚类型不符 {kind}')


def _copy_firmware(source, stage, firmware):
    copied = {}
    for item in firmware:
        if item['status'] != 'present':
            continue
        name = item['program']
        src, dest = source.parent / name, stage / name
        if name not in copied:
            require(not src.is_symlink() and not dest.exists(), f'相邻固件路径冲突 {name}')
            shutil.copyfile(src, dest)
            copied[name] = digest(dest)
        require(copied[name] == item['sha256'], f'相邻固件摘要不符 {name}')
    return copied


def _review(report, project, plan, after, exe, sdf):
    result = report['result']
    if exe is not None:
        from .desktop import Desktop
        report['stage'] = 'export'
        sdf = project.with_suffix('.SDF')
        desktop = Desktop(exe)
        with desktop.open(project) as (hwnd, pid):
            result['verificationPid'] = pid
            desktop.export(hwnd, pid, sdf)
    report['stage'] = 'compare'
    result.update(sdf=str(sdf), sdfSha256=digest(sdf), sdfSource='reopen' if exe is not None else 'supplied')
    _compare_sdf(sdf, project.name, after, plan)
    require(digest(sdf) == result['sdfSha256'], '比对期间 SDF 摘要变化')
    require(digest(project) == result['projectSha256'], '导出或比对期间工程副本摘要变化')
    for item in after['firmware']:
        if item['status'] == 'present':
            path = project.parent / item['program']
            require(not path.is_symlink() and digest(path) == item['sha256'], f'副本固件摘要变化 {path.name}')


def _prepare(args, report, sources, planner):
    from .injection_binary import inject

    source, out = args.project.absolute(), args.out.absolute()
    checks = report['checks']
    checks.update(readback='untested', firmwareCopy='untested', sdfComparison='untested', nativeSdf='untested',
                  execution='untested')
    report['stage'] = 'input'
    require(source.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程文件')
    require(not os.path.lexists(out), f'请指定全新输出目录 {out}')
    inputs = report['inputs']
    before, original = _read(source, inputs['project'])
    report['stage'] = 'plan'
    plan, positions, records = planner(args.plan, before)
    report['stage'] = 'inject'
    modified = inject(original.copy(), list(plan.instruments), _router(before, positions, records))
    require(modified.keys() == original.keys(), '注入后 ZIP 成员集合变化')
    changed = {name for name in original if modified[name] != original[name]}
    require(changed == {'ROOT.DSN', 'ROOT.CDB'}, f'注入后 ZIP 成员变化异常 {sorted(changed)}')

    def originals_unchanged():
        for name, signature in copied.items():
            path = source.parent / name
            if path.is_symlink() or not path.is_file() or digest(path) != signature:
                return False
        return all(path.is_file() and digest(path) == inputs[key] for key, path in sources.items())

    out.parent.mkdir(parents=True, exist_ok=True)
    project = out / source.name
    report['stage'] = 'readback'
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        copy = stage / project.name
        with ZipFile(source) as src, ZipFile(copy, 'x') as dest:
            dest.comment = src.comment
            for name in original:
                dest.writestr(src.getinfo(name), modified[name])
        try:
            copied = _copy_firmware(source, stage, before['firmware'])
        except ValueError:
            checks['firmwareCopy'] = 'fail'
            raise
        try:
            after, saved = _read(copy)
            require(list(saved) == list(original) and saved == modified, '副本 ZIP 成员或内容不符')
            comparison = _readback(before, after, plan, positions, records)
        except ValueError:
            checks['readback'] = 'fail'
            raise
        require(originals_unchanged(), '注入期间输入或原固件摘要变化')
        report['stage'] = 'publish'
        require(not os.path.lexists(out), f'输出目录已存在 {out}')
        stage.rename(out)

    after['source']['path'] = str(project)
    report['reportPath'] = str(out / (report['command'] + '.report.json'))
    checks['readback'] = 'pass'
    warnings = [f'{item["ref"]} 未复制固件 {item["program"]!r}（{item["status"]}）'
                for item in before['firmware'] if item['status'] != 'present']
    if copied and not warnings:
        checks['firmwareCopy'] = 'pass'
    report['result'] = dict(
        mode='inject', project=str(project), projectSha256=after['source']['sha256'], source=str(source),
        sourceSha256=inputs['project'], planSha256=inputs['plan'], originalsUnchanged=True, firmware=after['firmware'],
        warnings=warnings, instruments=records, comparison=comparison, before=before['counts'], after=after['counts'],
        sdfStatus='untested', sdfBound=False,
        members={k: dict(changed=k in changed, sourceSha256=sha(v), projectSha256=sha(saved[k]))
                 for k, v in original.items()})
    return project, plan, after, originals_unchanged


def execute(args, report, sources, exe):
    project, plan, after, originals_unchanged = _prepare(args, report, sources, _plan)
    result, checks = report['result'], report['checks']
    if exe is not None or args.sdf is not None:
        try:
            _review(report, project, plan, after, exe, args.sdf)
        except ValueError:
            result['status'] = 'fail'
            if report['stage'] == 'compare':
                checks['sdfComparison'] = 'fail'
            if exe is not None:
                result['sdfStatus'] = checks['nativeSdf'] = 'fail'
            raise
        finally:
            result['originalsUnchanged'] = originals_unchanged()
        require(result['originalsUnchanged'], '导出或比对期间输入或原固件摘要变化')
        checks['sdfComparison'] = 'pass'
        if exe is not None:
            result['sdfBound'] = True
            result['sdfStatus'] = checks['nativeSdf'] = 'pass'
    result['status'] = 'pass'
    return 0
