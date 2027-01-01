"""Bound Proteus project copies and independent, pixel-based watch replay."""
import json
from pathlib import Path
import re
import shutil

from .evidence_io import EvidenceMissing, digest, evidence_file, fingerprint, save, sha
from .validation import choice as _choice, fields as _fields, integer as _integer, read_snapshot_json as read_json
from .arm_backend import flash_data
from .arm_image import load_arm_image
from .native_pixels import clock_us
from .project_io import copy_files, read_project
from .project_transaction import staged_project
from . import watch_calibration, watch_display, watch_joint, watch_pixels as pixels


def _need(condition, message):
    if not condition:
        raise EvidenceMissing(message)


def _same(condition, message):
    if not condition:
        raise ValueError(message)


def _filename(name, extensions):
    _same(isinstance(name, str) and re.fullmatch(r'[\w.-]+(?: [\w.-]+)*', name)
          and Path(name).suffix.lower() in extensions and not name.startswith('.')
          and not re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]', name.split('.')[0], re.I),
          f'需要同目录下独立文件名 {name!r}')


def bind_project(project, project_sha):
    """按原生观察后端的型号、程序与镜像约束校验工程，返回按位号索引的绑定。"""
    project = Path(project)
    _filename(project.name, ('.pdsprj',))
    parts = read_project(project, project_sha)[0]['components']
    nodes = {}
    for part in parts:
        props = part['properties']
        if 'PROGRAM' not in props and part['device'] != 'STM32F103C8':
            continue
        ref = part['ref']
        _need(part['device'] == 'STM32F103C8' and props.get('MODFILE') == 'CM3_STM32F103C8.MDF'
              and props.get('ITFMOD') == 'CM3STM' and props.get('PROGRAM'), f'{ref} 型号、模型或程序未校准')
        _same(ref not in nodes, f'重复位号 {ref}')
        name = props['PROGRAM']
        _filename(name, ('.elf', '.hex'))
        path = project.parent/name
        _same(not path.is_symlink(), f'{ref} PROGRAM 是符号链接')
        blob = path.read_bytes()
        image = load_arm_image(blob, path.suffix.lower())
        nodes[ref] = dict(device=part['device'], program=name, sha256=sha(blob), flash=sha(flash_data(image)))
    _need(set(nodes) in ({'U1'}, {'U1','U2'}), '原生调试仅校准 U1 或 U1、U2 两个 STM32F103C8')
    names = [n['program'] for n in nodes.values()]
    _same(len(set(names)) == len({n.casefold() for n in names}), 'PROGRAM 文件名称大小写冲突')
    return nodes


_bind = bind_project


def validate(plan, nodes):
    _fields(plan, '', ('version', 'backend', 'points'), ('source', 'breakpoint', 'joint', 'peer'))
    _integer(plan['version'], 2, 2, 'version')
    _need(plan['backend'] in ('pds-8.17-cm3', 'pds-cm3'), '原生调试后端未校准')
    if 'source' in plan:
        _filename(plan['source'], ('.c', '.cpp', '.s'))
    points = plan['points']
    _same(isinstance(points, list) and 1 <= len(points) <= 64, '需要 1..64 个原生观察点')
    seen = set()
    for i, p in enumerate(points):
        where = f'/points/{i}'
        register = isinstance(p, dict) and 'register' in p
        fields = ('register',) if register else ('space', 'address', 'bits', 'endian')
        _fields(p, where, ('id', 'node', *fields), ('expect',))
        name = p['id']
        _same(isinstance(name, str) and 1 <= len(name) <= 64 and name.strip() and name.isprintable()
              and name not in seen, f'{where}/id 为空、过长或重复')
        seen.add(name)
        _choice(p['node'], where+'/node', nodes)
        if register:
            _choice(p['register'], where+'/register', pixels.REGISTERS)
            bits = 32
        else:
            _choice(p['space'], where+'/space', ('sram',))
            _choice(p['endian'], where+'/endian', ('little', 'big'))
            bits = p['bits']
            _same(type(bits) is int and bits in (8,16,32), f'{where}/bits 应为 8、16 或 32')
            _integer(p['address'], pixels.SRAM, pixels.SRAM+20480-bits//8, where+'/address')
            _need(p['address']+bits//8 <= pixels.SRAM+pixels.VISIBLE_BYTES, f'{where} 超出已校准的 SRAM 可见范围')
        if 'expect' in p:
            _fields(p['expect'], where+'/expect', ('value',))
            _integer(p['expect']['value'], 0, (1 << bits)-1, where+'/expect/value')
    watch_joint.validate(plan, nodes)
    if 'peer' in plan:
        peer = plan['peer']
        _fields(peer, '/peer', ('node', 'programSha256', 'source', 'sourceSha256'))
        _filename(peer['source'], ('.c', '.cpp', '.s'))
        _choice(peer['node'], '/peer/node', nodes)
        _same(peer['programSha256'] == nodes[peer['node']]['sha256']
              and peer['source'].casefold() != plan.get('source', '').casefold(), '对端 PROGRAM 或独立源码名不符')
    if 'breakpoint' in plan:
        bp = plan['breakpoint']
        hashes = ('sourceSha256', 'programSha256', 'fileLabelSha256', 'rowSha256')
        _fields(bp, '/breakpoint', ('node', 'start', 'line', 'pc', 'expectHit', *hashes))
        _same(bp['node'] != plan.get('peer', {}).get('node'), '断点和对端源码不能指向同一节点')
        _need((len(nodes) == 1 or 'joint' in plan) and bp['node'] in nodes
              and nodes[bp['node']]['program'].lower().endswith('.elf'), '源码断点需要单节点或显式联合计划及对应 ELF')
        _choice(bp['start'], '/breakpoint/start', ('paused', 'entry'))
        _integer(bp['line'], 1, 28, '/breakpoint/line')
        _integer(bp['pc'], 0x08000000, 0x0800fffe, '/breakpoint/pc')
        _same(bp['pc'] % 2 == 0 and type(bp['expectHit']) is bool, 'pc 必须半字对齐，expectHit 必须为布尔值')
        _same('source' in plan and all(isinstance(bp[k], str) and re.fullmatch('[0-9a-f]{64}', bp[k]) for k in hashes),
              '断点需要源码文件名、源码、固件和显示行的完整 SHA-256')
        _same(bp['programSha256'] == nodes[bp['node']]['sha256'], '断点与 PROGRAM 不同版')


def _capture(out, project, paths, inputs, nodes, plan, profiles=None):
    from . import watch_desktop

    work = out/'project'
    raw = dict(command='watch', version=3, inputs=inputs, nodes=nodes, copySha256=inputs['project'],
               complete=False, stage='prepare')
    try:
        with staged_project(work) as stage:
            copy_files({path: inputs[key] for key, path in paths.items() if key != 'plan'}, stage)
        options = {} if profiles is None else {'profiles': profiles}
        watch_desktop.collect(work/project.name, out, raw, dual=len(nodes) == 2, bp=plan.get('breakpoint'), **options)
        raw.update(stage='review', complete=True)
    finally:
        raw['files'] = {p.relative_to(out).as_posix(): digest(p) for p in sorted(out.rglob('*'))
                        if p.is_file() and not p.is_symlink()}
        save(out/'watch.raw.json', raw)


def execute(args, report):
    project, out = args.manifest, args.out.resolve()
    checks = report['checks']
    report.update(stage='input', source='replay' if args.replay else 'native', backend='pds-8.17-cm3')
    checks.update(nativeObservation='untested', nativeFunction='untested', breakpoint='untested',
                  breakpointHit='untested', nativeExecution='untested')
    _same(not args.firmware and not args.sim, '--native 使用工程相邻 PROGRAM，不能指定 --firmware 或 --sim')
    paths = dict(project=project, plan=args.plan)
    inputs = report['inputs']
    inputs.update({k: digest(p) for k,p in paths.items()})
    nodes = report['binding'] = bind_project(project, inputs['project'])
    plan = read_json(args.plan)
    validate(plan, nodes)
    report['backend'] = plan['backend']
    profiles = watch_calibration.load(args.calibration)
    if plan['backend'] == 'pds-8.17-cm3':
        profiles = [p for p in profiles if p['pds']['version'][:2] == [8, 17]]
        _need(profiles, '计划指定 8.17，校准索引中没有匹配版本')
    for ref, node in nodes.items():
        paths[ref] = project.parent/node['program']
        inputs[ref] = node['sha256']
    bp = plan.get('breakpoint')
    if 'peer' in plan:
        peer = plan['peer']
        path = paths['peer'] = args.plan.parent/peer['source']
        _same(not path.is_symlink() and digest(path) == peer['sourceSha256'], '对端源码与计划不符')
        inputs['peer'] = peer['sourceSha256']
    if 'source' in plan:
        path = paths['source'] = args.plan.parent/plan['source']
        _same(not path.is_symlink(), '调试源码不能是符号链接')
        inputs['source'] = digest(path)
        if bp:
            _same(inputs['source'] == bp['sourceSha256'] and bp['line'] <= len(path.read_bytes().splitlines()),
                  '断点源码或行号不符')
    shutil.copyfile(args.plan, out/'plan.json')
    _same(digest(out/'plan.json') == inputs['plan'], '观察计划在读取期间变化')
    checks['input'] = checks['structure'] = 'pass'
    source = args.replay or out
    receipt = None
    if args.replay:
        report.update(replay=str(source), stage='replay')
    else:
        report['stage'] = 'nativeExecution'
        try:
            _capture(out, project, paths, inputs, nodes, plan, profiles if args.calibration else None)
        finally:
            if (out/'watch.raw.json').is_file():
                report.update(tracePath=str(out/'watch.raw.json'), traceSha256=digest(out/'watch.raw.json'))
        report['stage'] = 'review'
    legacy = not (source/'watch.raw.json').exists() and not (source/'watch.report.json').exists()
    trace = evidence_file(source, 'native.report.json' if legacy else 'watch.raw.json')
    report.update(traceSha256=digest(trace), tracePath=str(trace))
    if args.replay and not legacy:
        receipt = read_json(evidence_file(source, 'watch.report.json'))
        _need('traceSha256' in receipt, f'采集未生成完整摘要 {receipt.get("error", "")}')
        _same(receipt['command'] == 'watch' and receipt['protocolVersion'] == 1 and receipt['source'] == 'native'
              and receipt['traceSha256'] == report['traceSha256'] and receipt['inputs'] == inputs,
              '采集回执、计划或原始记录摘要不符')
    raw = read_json(trace)
    if not legacy and raw.get('complete') is not True:
        reason = receipt.get('error', '') if args.replay else ''
        raise EvidenceMissing(f'原生采集未完成 {reason}'.strip())
    profile = _profile(raw, receipt, profiles, project, legacy)
    report['calibration'] = watch_calibration.summary(profile)
    observation = review(source, project, plan, inputs, nodes, raw, legacy, profile)
    if 'joint' in plan:
        watch_joint.synchronize(plan, observation, nodes)
        checks['jointTiming'] = 'pass'
    _same(all(digest(p) == inputs[k] for k,p in paths.items()) and digest(trace) == report['traceSha256'],
          '处理期间原始记录、计划、工程或固件变化')
    report['observation'] = observation
    checks['nativeObservation'] = checks['nativeState'] = 'pass'
    if not args.replay:
        checks['calibration'] = checks['nativeExecution'] = checks['execution'] = 'pass'
    return evaluate(plan, observation, report)


def _profile(raw, receipt, profiles, project, legacy):
    if not legacy:
        _integer(raw['version'], 2, 4, 'watch.raw.version')
    if (legacy and 'calibration' not in raw) or (not legacy and raw['version'] == 2):
        _same('calibration' not in raw and (receipt is None or 'calibration' not in receipt), '旧记录混入新版校准绑定')
        return watch_calibration.historical(raw['pds'], profiles)
    _need('calibration' in raw and (receipt is None or 'calibration' in receipt), '缺少采集校准绑定')
    _need('language' in raw['pds'], '原始记录缺少 PDS 界面语言')
    pds = raw['pds']
    if not legacy and raw['version'] == 4:
        _need('dpi' in pds and 'frame' in raw, '缺少主窗尺寸或 DPI')
        pds = dict(pds, frame=raw['frame'])
    elif not legacy:
        _same('dpi' not in pds and 'display.json' not in raw['files'], '旧格式混入新版显示测量')
        profiles = [p for p in profiles if 'dpi' not in p['pds']]
    profile = watch_calibration.select(pds, profiles, project.stem, raw['title'])
    binding = fingerprint(watch_calibration.summary(profile))
    _same(fingerprint(raw['calibration']) == binding and (receipt is None or fingerprint(receipt['calibration']) == binding),
          '校准配置或来源与采集绑定不符')
    return profile


def _origin(folder, project, plan, inputs, nodes, raw, legacy):
    _need(raw['stage'] == 'review' and not raw.get('error') and not raw.get('warnings'),
          '实采未完整结束或存在缺帧，请查看采集回执和桌面日志')
    _same(raw['copySha256'] == inputs['project'], '采集副本与指定工程不同版')
    if legacy:
        _same(raw['command'] == 'watch-native' and raw['protocolVersion'] == 1 and raw['exitCode'] == 3
              and raw['checks']['nativeState'] == 'untested', '旧采集回执来源不符')
        _need(not raw['control'] and raw['opened'], '旧记录未打开寄存器和 RAM 调试窗口')
        _need(bool(raw.get('miss')) == ('breakpoint' in plan) and plan.get('breakpoint', {}).get('start', 'paused') == 'paused',
              '旧记录与要求的断点操作不符')
        _same(raw['inputs'].get('source') == inputs.get('source', raw['inputs'].get('source')), '采集源码与计划不同版')
        if len(nodes) == 1:
            node = nodes['U1']
            _same(raw['program'] == node['program'] and raw['inputs']['firmware'] == node['sha256']
                  and raw['inputs']['flash'] == node['flash'], '单节点采集固件不符')
        else:
            _same(nodes.keys() == raw['nodes'].keys() and all(raw['nodes'][ref][key] == node[key]
                  for ref,node in nodes.items() for key in ('device','program','sha256')), '多节点采集固件不符')
        candidates = [p for p in [*folder.glob('*.pdsprj'), *folder.glob('*/*.pdsprj')]
                      if p.name == project.name and not p.parent.is_symlink()]
        _need(len(candidates) == 1, '旧记录缺少唯一工程副本')
        work = candidates[0].parent
    else:
        _same(raw['command'] == 'watch' and raw['inputs'] == inputs
              and raw['nodes'] == nodes, '原始记录与工程、固件或计划不同版')
        # First acquisitions serialized the plan again with different whitespace.
        saved = evidence_file(folder, 'plan.json', raw['files']['plan.json'])
        _same(read_json(saved) == plan, '原始计划副本内容不符')
        work = folder/'project'
        _need(not work.is_symlink(), '采集副本目录为链接')
    files = {project.name: inputs['project'], **{n['program']: n['sha256'] for n in nodes.values()}}
    _need(not legacy or 'peer' not in plan, '旧记录没有独立的对端源码绑定')
    for key in ('source', 'peer'):
        if key not in plan:
            continue
        source = plan[key] if key == 'source' else plan[key]['source']
        source_copy = (folder if legacy else work)/source
        _same(raw['files'][source_copy.relative_to(folder).as_posix()] == inputs[key], '原始源码副本摘要不符')
        # Some transfers omit .c files. The explicitly supplied source was
        # hashed against the plan and the capture index, never inferred from an ELF.
        if source_copy.exists() or source_copy.is_symlink():
            evidence_file(source_copy.parent, source, inputs[key])
    # Earlier nested projects predate recording child paths in the raw index.
    nested = (legacy and work != folder and len(nodes) == 1 and nodes['U1']['program'].lower().endswith('.hex')
              and 'stop' not in raw and not any('/' in k for k in raw['files']))
    for name, expected in files.items():
        path = evidence_file(work, name, expected)
        if not nested:
            _same(raw['files'][path.relative_to(folder).as_posix()] == expected, f'{name} 副本摘要不符')
    return work/project.name, nested


def _journal(folder, project, raw, hwnd, nested, legacy):
    logs = list(project.parent.glob('desktop-*.jsonl'))
    _need(len(logs) == 1, '缺少唯一桌面会话日志')
    name = logs[0].relative_to(folder).as_posix()
    path = evidence_file(folder, name, None if nested else raw['files'][name])
    rows = [json.loads(line) for line in path.read_text('utf-8-sig').splitlines()]
    stages = [r['stage'] for r in rows if r['stage'] not in ('activate', 'dispatch')]
    stop = ['stop'] if 'stop' in raw else []
    _need(stages == ['queued','launch','launched','open',*stop,'close','cleanup'] and rows[-1]['stage'] == 'cleanup',
          '桌面会话缺启动、操作、停止或正常关闭证据')
    _same(rows[0]['project'] == project.name and rows[0]['projectSha256'] == raw['copySha256']
          and all(r['pid'] == raw['pid'] for r in rows[2:]) and all(r['hwnd'] == hwnd for r in rows[3:])
          and all(a['elapsedNs'] < b['elapsedNs'] for a,b in zip(rows,rows[1:])), '桌面日志的工程、PID、窗口或顺序不符')
    end = rows[-1]
    _need(end['exited'] is True and end['forced'] is False and type(end['exitCode']) is int and end['exitCode'] == 0,
          '桌面进程没有正常退出')
    result = dict(name=name, sha256=digest(path), digestInReceipt=not nested, pid=raw['pid'], hwnd=hwnd,
                  exitCode=end['exitCode'], forced=end['forced'], stopLogged=bool(stop))
    if not legacy:
        activations = [r for r in rows if r['stage'] == 'activate']
        if activations:
            last = activations[-1]
            _need(last['verified'] is True and last['foreground'] == hwnd
                  and all(r['target'] == hwnd for r in activations), '未核实本轮主窗口激活')
            if last.get('method') == 'caption':
                main, probe = last['main'], last['probes'][-1]
                _need(len(activations) == 2 and activations[0]['verified'] is False
                      and main['pid'] == raw['pid'] and main['hwnd'] == hwnd and main['owned'] is True
                      and main['enabled'] is True and main['cls'] == 'LX_APPLN_DClkNoDC'
                      and probe['point'] == last['point'] and probe['window'] == main
                      and probe['obstructed'] is False and probe['hitTest'] == 2,
                      '未核实激活时标题栏归属或命中状态')
                result['captionPoint'] = last['point']
        dispatch = [r for r in rows if r['stage'] == 'dispatch']
        _need([r['stage'] for r in rows] == [*stages[:4], *['activate']*len(activations),
                                             *['dispatch']*len(dispatch), *stages[4:]], '桌面激活或操作顺序不符')
        _same([r['operation'] for r in dispatch] == [a['action'] for a in raw['actions']]
              and all(r['target'] == hwnd for r in dispatch), '桌面操作记录不符')
    return result


def _values(frame, windows, points, dual, opened, rects, *, pc=False):
    values = {}
    for point in points:
        ref = point['node']
        if 'register' in point:
            if 'CM3\\Registers - '+ref not in opened:
                continue
            name = point['register']
            value = pixels.registers(frame, windows, ref, dual=dual, names=[name], rects=rects)[name.lower()]
            result = dict(value=value)
        else:
            if 'CM3\\RAM at 0x20000000 - '+ref not in opened:
                continue
            data = pixels.memory(frame, windows, ref, dual, point['address'], point['bits']//8, rects=rects)
            result = dict(bytes=data.hex(), value=int.from_bytes(data, point['endian']))
        values[point['id']] = dict(node=ref, **result)
    if pc and 'CM3\\Registers - '+pc in opened:
        return values, pixels.registers(frame, windows, pc, dual=dual, names=['PC'], rects=rects)['pc']
    return values, None


def _sequence(raw, plan, dual, legacy):
    bp = plan.get('breakpoint')
    entry = bp and bp['start'] == 'entry'
    frames = raw['frames']
    names = [r['name'] for r in frames]
    auto = 'auto-1' in names
    sequence = ['Ctrl+F12'] if entry else ['F12', 'running', 'Pause']
    sequence += ['pause', 'Alt+D', 'debug-open', 'Escape']
    sequence += [f'pane-{i+1}' for i in range(len(raw['opened']))] + ['read-1','read-2']
    if bp:
        sequence += ['gutter','breakpoint','F12','resumed']
        sequence += ['auto-1','auto-2'] if auto else ['Pause','stopped']
    commands = ('Ctrl+F12','F12','Pause','Alt+D','Escape','gutter')
    if legacy:
        _need(not auto, '旧回执未记录自动暂停的操作顺序')
        sequence = [s for s in sequence if s not in commands]
    events = [(f['hostNs'], f['name']) for f in frames]
    if not legacy:
        events += [(a['hostNs'], a['action']) for a in raw['actions']]
    _need(all(type(t) is int and t > 0 for t,_ in events) and len(set(t for t,_ in events)) == len(events)
          and [name for _,name in sorted(events)] == sequence and names == [s for s in sequence if s not in commands],
          '操作与取图次序不完整或重复')
    records = {f['name']: f for f in frames}
    for stem in ['read'] + (['auto'] if auto else []):
        _need(records[stem+'-2']['hostNs'] - records[stem+'-1']['hostNs'] >= 800000000, '两读主机间隔不足 800 ms')
    _need(not dual or len(raw['opened']) == 4, '双节点调试窗不完整')
    return auto


def review(folder, project, plan, inputs, nodes, raw, legacy, profile):
    from PIL import Image
    copy, nested = _origin(folder, project, plan, inputs, nodes, raw, legacy)
    bp, dual = plan.get('breakpoint'), len(nodes) == 2
    auto = _sequence(raw, plan, dual, legacy)
    checked = {}

    def check(name):
        expected = raw['files'][name]
        _need(isinstance(expected, str) and len(expected) == 64, f'{name} 缺少摘要')
        path = evidence_file(folder, name, expected)
        checked[path] = expected
        return path

    menu = read_json(check('debug-menu.json'))
    _same(len(menu) == raw['menuCount'], '调试菜单数量不符')
    layout = watch_calibration.layout(profile, dual, bp)
    rects = layout['rects']
    panes = [(p['path'], p['command']) for p in layout['panes']]
    if legacy and not dual and not bp and all('register' in p for p in plan['points']) and len(raw['opened']) == 1:
        panes = panes[:1]
    _need(raw['opened'] == [path for path,_ in panes], '菜单窗口和要求的寄存器、RAM 观察不符')
    for path, cmd in panes:
        watch_calibration.menu_item(menu, path, cmd)
    title = project.stem+profile['titleSuffix']
    _need(raw['title'] == title and type(raw['pid']) is int and raw['pid'] > 0, '工程标题、进程或界面语言未校准')
    handles, records = {}, {}
    hwnd = None
    for record in raw['frames']:
        key = record['name']
        windows = [r for r in read_json(check(key+'.json')) if not r['root']]
        mains = [r['hwnd'] for r in windows if r['title'] == title and r['cls'] == 'LX_APPLN_DClkNoDC']
        _need([r['title'] for r in windows] == record['titles'] and len(mains) == 1
              and (hwnd is None or hwnd == mains[0]), f'{key} 窗口归属变化')
        hwnd = mains[0]
        item = records[key] = dict(frame=key+'.png', hostNs=record['hostNs'], sha256=raw['files'][key+'.png'])
        with Image.open(check(key+'.png')) as im, Image.open(check(key+'-time.png')) as bar:
            _need(list(im.size) == profile['frame'] and bar.size == (400,15) and im.format == bar.format == 'PNG',
                  f'{key} 截图尺寸或格式未校准')
            if key == 'debug-open':
                continue  # The menu hint covers the clock.
            frame = im.convert('RGB')
            if key == 'running' or (key == 'resumed' and not auto):
                item.update(runningFrameUs=clock_us(frame.crop(profile['bar'])), runningBarUs=clock_us(bar))
                _need(0 < item['runningFrameUs'] <= item['runningBarUs'], '运行时间缺失或倒退')
                continue
            _same(frame.crop(profile['bar']).tobytes() == bar.convert('RGB').tobytes(), f'{key} 独立时间栏不符')
            if auto and key in ('resumed', 'auto-1', 'auto-2'):
                item.update(pixels.breakpoint_time(bar, bp['node']))
            else:
                item['pausedNs'] = pixels.paused_ns(bar)
        if key == 'pause':
            continue
        count = int(key[5:]) if key.startswith('pane-') else len(panes)
        expected = {'CM3\\'+path[-1].split('. ',1)[1] for path,_ in panes[:count]}
        tools = [w for w in windows if w['cls'] == 'QTool']
        visible = {w['title']:w['hwnd'] for w in tools}
        _need(expected <= visible.keys() and len(visible) == len(tools) == len(set(visible.values()))
              and hwnd not in visible.values() and all(visible.get(t) == w for t,w in handles.items()),
              f'{key} 缺少唯一且连续的调试窗口')
        handles.update(visible)
        after = key in ('resumed','auto-1','auto-2','stopped')
        if bp and key in ('read-2','breakpoint','resumed','auto-1','auto-2','stopped'):
            pixels.source_row(frame, windows, bp, 'arrow' if auto and after else key != 'read-2', rects=rects)
            item['marker'] = 'arrow' if auto and after else key != 'read-2'
            item['sourceTextSha256'] = pixels.source_text(frame, bp['line'], rects=rects, ref=bp['node'])
            _same(item['sourceTextSha256'] == records['read-2']['sourceTextSha256'], '显示行号或源码内容发生变化')
        if not after:
            _same(item['pausedNs'] == records['pause']['pausedNs'], f'{key} 暂停时刻变化')
        # Only the observed stop mode determines which stable pair to evaluate.
        points = [] if auto and not after else plan['points']
        item['samples'], pc = _values(frame, windows, points, dual, expected, rects, pc=bp and bp['node'])
        if pc is not None:
            item['pc'] = pc
    if 'running' in records:
        _need(records['running']['runningBarUs']*1000 <= records['pause']['pausedNs'], '暂停时刻早于运行')
    if dual or not legacy or 'stop' in raw:
        stop = raw['stop']
        command = profile['stop']
        _same(stop['action'] == 'menu' and stop['item'] == watch_calibration.menu_item(menu, command['path'], command['command']),
              '停止命令与调试菜单不符')
        visible = read_json(check('after-stop.json'))
        _need(stop['issued'] is True and stop['mainEnabled'] is True and stop['titles'] == [title]
              and stop['hostNs'] > raw['frames'][-1]['hostNs'] and len(visible) == 1 and not visible[0]['root']
              and visible[0]['hwnd'] == hwnd and visible[0]['title'] == title, '停止后未确认只剩本轮主窗口')
    journal = _journal(folder, copy, raw, hwnd, nested, legacy)
    if not legacy and raw['version'] == 4:
        journal['display'] = watch_display.verify(raw, check, profile['frame'], hwnd)
    _same(all(digest(p) == expected for p,expected in checked.items()), '复判过程中原始帧变化')
    result = dict(pds=raw['pds'], desktop=journal, frames=records, handles=handles,
                  menuCommands=[cmd for _,cmd in panes], legacy=legacy)
    if 'source' in plan:
        result['sourceCopyPresent'] = ((folder if legacy else copy.parent)/plan['source']).is_file()
    if 'peer' in plan:
        result['peerSourceCopyPresent'] = (copy.parent/plan['peer']['source']).is_file()
    return _observations(records, plan, auto, result)


def _observations(records, plan, auto, result):
    bp = plan.get('breakpoint')
    pair = ['read-1','read-2']
    if bp:
        start = records['breakpoint']
        _same(start['pc'] == records['read-1']['pc'] == records['read-2']['pc'], '设置断点前后 PC 变化')
        resumed = records['resumed']
        if auto:
            pair = ['auto-1','auto-2']
            end = records[pair[1]]
            _same(resumed['pausedNs'] == records['auto-1']['pausedNs'] == end['pausedNs'],
                  '自动命中后连续暂停帧的仿真时刻矛盾')
            _need(start['pausedNs'] < resumed['pausedNs'] and start['pc'] != bp['pc']
                  == resumed['pc'] == records['auto-1']['pc'] == end['pc'],
                  '缺少恢复后自动暂停在指定 PC 的连续证据')
            _same(0 < resumed['elapsedNs'] == records['auto-1']['elapsedNs'] == end['elapsedNs']
                  and 2*abs(end['pausedNs'] - start['pausedNs'] - end['elapsedNs']) <= end['resolutionNs'],
                  '断点时间、入口时间和独立经过时间不符')
        else:
            end = records['stopped']
            _need(start['pausedNs'] < resumed['runningFrameUs']*1000 <= resumed['runningBarUs']*1000 <= end['pausedNs']
                  and end['pc'] != bp['pc'], '缺少设置后继续运行和手动暂停在其他 PC 的证据')
        result['breakpoint'] = dict(node=bp['node'], file=plan['source'], line=bp['line'], targetPc=bp['pc'],
                                    beforePc=start['pc'], stoppedPc=end['pc'], hitObserved=auto,
                                    deltaSimulationNs=end.get('elapsedNs', end['pausedNs']-start['pausedNs']),
                                    displayedDeltaNs=end['pausedNs']-start['pausedNs'], evidence=end['frame'])
    first, second = (records[k] for k in pair)
    _same(first['samples'] == second['samples'], '同一暂停时刻两读不一致')
    for record in records.values():
        if record.get('pausedNs') == first['pausedNs']:
            _same(all(first['samples'][k] == v for k,v in record.get('samples', {}).items()),
                  f'{record["frame"]} 同一时刻开窗读数不同')
    result.update(reads=pair, pausedNs=first['pausedNs'], deltaSimulationNs=second['pausedNs']-first['pausedNs'],
                  deltaHostNs=second['hostNs']-first['hostNs'])
    return result


def evaluate(plan, observation, report):
    checks = report['checks']
    first = observation['frames'][observation['reads'][0]]
    results, diff = [], None
    if 'breakpoint' in plan:
        trial = observation['breakpoint']
        checks['breakpoint'] = 'pass'
        if trial['hitObserved']:
            checks['breakpointHit'] = 'pass'
        if trial['hitObserved'] != plan['breakpoint']['expectHit']:
            diff = dict(signal=trial['node']+'.breakpoint', expected=plan['breakpoint']['expectHit'],
                        actual=trial['hitObserved'], evidence=trial['evidence'], reason='观察窗内断点命中状态不符')
    for p in plan['points']:
        _need(p['id'] in first['samples'], f'{p["id"]} 未采到目标时刻')
        actual = dict(first['samples'][p['id']], pausedNs=first['pausedNs'], evidence=first['frame'])
        mismatch = 'expect' in p and actual['value'] != p['expect']['value']
        if mismatch and not diff:
            diff = dict(signal=p['id'], expected=p['expect']['value'], actual=actual['value'], node=p['node'],
                        evidence=first['frame'], pausedNs=first['pausedNs'], reason='原生读数不符')
        results.append(dict(point=p, actual=actual, status='fail' if mismatch else 'pass' if 'expect' in p else 'untested'))
    report['evaluation'] = dict(firstDifference=diff, results=results)
    if 'joint' in plan:
        checks['jointAssertions'] = watch_joint.evaluate(plan, first, report['evaluation'])
        diff = report['evaluation']['firstDifference']
    if 'breakpoint' in plan or 'joint' in plan or any('expect' in p for p in plan['points']):
        checks['nativeFunction'] = 'fail' if diff else 'pass'
    report['stage'] = 'nativeFunction' if diff else 'complete'
    return int(bool(diff))
