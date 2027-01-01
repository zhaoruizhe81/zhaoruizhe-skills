"""原生 SDF 必须同时匹配主值、属性、所有实例与端点。离线复判保留桌面检查的未测状态。"""

from pathlib import Path
import json
import re
import shutil
import time

from .edit import _check
from .edit_compare import diff
from .engine import sha
from .injection import _read
from .instruments import _fields, _parse_sdf, _sdf_name, _unquote, read_json, require
from .net_targets import check_sdf
from .pipeline import EvidenceMissing, digest, evidence_file


def verify_sdf(path, name, data, report):
    signature = digest(path)
    _, parts, nets = _parse_sdf(path)
    try:
        check_sdf(path, name, data)
    except ValueError as exc:
        # 共享校验器按整网给出计数。对可定位的错接补上第一只脚及其应有和实有邻接关系。
        if 'SDF 网络' in str(exc):
            observed = []
            for rail, entries in nets.items():
                powered = any(kind == 'PR' for _, kind, _ in entries)
                pins = [f'{ref}.{pin}' for ref, _, pin in entries if pin]
                observed.append(dict(rail=rail if powered else None, pins=pins))
            from .edit_compare import _nets
            changes = _nets(data, {'nets': observed})
            if changes['endpoints']:
                endpoint = changes['endpoints'][0]['endpoint']
                groups = [[r for r in rows if endpoint in r['pins']] for rows in (changes['removed'], changes['added'])]
                report['evaluation'] = dict(firstDifference=dict(signal=endpoint, expected=groups[0], actual=groups[1],
                                                                  reason=str(exc), file=str(path)))
        raise
    # 公共 SDF 解析器只返回 KEY=VALUE 属性。被动件主值位于 PARTLIST 第三列。
    values = {}
    active = False
    for line in path.read_text(encoding='latin1').splitlines():
        line = line.strip()
        if line.startswith('*'):
            active = line.startswith('*PARTLIST,')
        elif active and line:
            fields = _fields(line)
            values[_sdf_name(_unquote(fields[0]))] = _unquote(fields[2])
    for row in data['components']:
        ref = row['ref']
        props = parts[ref][1]
        eid = props.get('EID', '')
        _check(report, ref + '.EID', row['uid'], int(eid, 16) if re.fullmatch('[a-fA-F0-9]+', eid) else eid)
        for key, value in row['properties'].items():
            if key in ('MODFILE', 'PRIMITIVE') and key not in props:
                continue
            actual = values[ref] if key == 'VALUE' else props.get(key)
            _check(report, ref + '.' + key, value, actual)
    _check(report, str(path), signature, digest(path))
    return signature


def _save_command(hwnd):
    import ctypes
    from ctypes import wintypes as w
    api = ctypes.WinDLL('user32', use_last_error=True)
    api.GetMenu.argtypes = [w.HWND]
    api.GetMenu.restype = w.HMENU
    api.GetSubMenu.argtypes = [w.HMENU, ctypes.c_int]
    api.GetSubMenu.restype = w.HMENU
    api.GetMenuItemCount.argtypes = [w.HMENU]
    api.GetMenuItemID.argtypes = [w.HMENU, ctypes.c_int]
    api.GetMenuStringW.argtypes = [w.HMENU, w.UINT, w.LPWSTR, ctypes.c_int, w.UINT]
    root = api.GetMenu(hwnd)
    names, hits = [], []
    menu = api.GetSubMenu(root, 0) if root else None
    if not menu:
        raise EvidenceMissing('找不到工程菜单')
    for j in range(api.GetMenuItemCount(menu)):
        text = ctypes.create_unicode_buffer(256)
        api.GetMenuStringW(menu, j, text, len(text), 0x400)  # MF_BYPOSITION
        label = re.sub(r'\(&[A-Za-z]\)', '', text.value)
        name = label.replace('&', '').split('\t')[0].strip().rstrip('.… ').casefold()
        if 'save' in name or '另存' in name:
            names.append(name)
        if name in ('save project as', 'save as', '工程另存为', '项目另存为', '另存为'):
            command = api.GetMenuItemID(menu, j)
            if command == 517:  # Proteus 8.17，工程另存为(&A)
                hits.append(command)
    if len(hits) != 1:
        raise EvidenceMissing(f'Save Project As 菜单不唯一或未找到，候选 {names}')
    return hits[0]


def _save_as(desktop, hwnd, pid, target):
    from .verify import wait_dialog
    gui, con = desktop.gui, desktop.con
    require(not target.exists() and not target.is_symlink(), '另存目标已占用')
    command = _save_command(hwnd)
    require(desktop.owner(hwnd) == pid and gui.IsWindowEnabled(hwnd), '另存时窗口 PID 或状态不符')
    gui.PostMessage(hwnd, con.WM_COMMAND, command, 0)
    dialog = wait_dialog(pid, ('保存Proteus工程', 'Save Project As', 'Save Project', 'Save Proteus Project',
                               'Save As', '另存为', '工程另存为', '项目另存为'), hwnd)
    require(desktop.owner(dialog) == pid and gui.GetClassName(dialog) == '#32770', '保存工程窗口身份不符')
    field, button = (gui.GetDlgItem(dialog, cid) for cid in (1148, 1))
    require(desktop.owner(field) == desktop.owner(button) == pid and gui.GetClassName(field) == 'ComboBoxEx32'
            and gui.GetClassName(button) == 'Button', '另存对话框控件不符')
    gui.SendMessageTimeout(field, con.WM_SETTEXT, 0, str(target), con.SMTO_ABORTIFHUNG, 3000)
    gui.PostMessage(button, con.BM_CLICK, 0, 0)
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if target.is_file() and not gui.IsWindowVisible(dialog) and gui.IsWindowEnabled(hwnd):
            return command
        time.sleep(.1)
    raise EvidenceMissing(f'未完成原生另存 {target}')


def _compare(saved, original, files, report):
    data, actual = _read(saved)
    native = report['result']['native']
    native['savedSha256'] = data['source']['sha256']
    native['formatChanges'] = {name: dict(before=sha(files[name]) if name in files else None,
                                           after=sha(actual[name]) if name in actual else None)
                               for name in sorted(files.keys() | actual.keys()) if files.get(name) != actual.get(name)}
    native['difference'] = delta = diff(original, data)
    require(delta['electricalEqual'], 'Proteus 另存后出现器件、属性、固件或网络差异')
    _check(report, 'saved.uid', {r['ref']: r['uid'] for r in original['components']},
           {r['ref']: r['uid'] for r in data['components']})
    return data


def _journal(path, project, pid, sdf):
    from .health_session import read_journal
    rows = read_journal(path)
    stages = [row['stage'] for row in rows]
    end = rows[-1]
    require(rows[0].get('project') == project.name and rows[0].get('projectSha256') == digest(project),
            f'{path.name} 打开工程摘要不符')
    required = ['queued', 'launch', 'launched', 'open', 'export', 'sdf', 'close', 'cleanup']
    if any(stage not in stages for stage in required):
        raise EvidenceMissing(f'{path.name} 缺少桌面步骤 {sorted(set(required) - set(stages))}')
    require([s for s in stages if s in required] == required and 'fault' not in stages,
            f'{path.name} 桌面步骤异常 {stages}')
    hwnd = rows[stages.index('open')].get('hwnd')
    require(type(pid) is int and pid > 0 and type(hwnd) is int and hwnd > 0 and
            all(r.get('pid') == pid for r in rows[stages.index('launched'):]) and
            all(r.get('hwnd') == hwnd for r in rows[stages.index('open'):]), f'{path.name} 进程或窗口记录不符')
    exported = rows[stages.index('sdf')]
    require(exported.get('file') == rows[stages.index('export')].get('file') == sdf.name
            and exported.get('sha256') == digest(sdf), f'{path.name} 导出文件与 {sdf.name} 不符')
    require(end.get('exited') is True and end.get('forced') is False and end.get('exitCode') == 0,
            f'{path.name} 工程未正常关闭')
    return dict(file=path.name, sha256=digest(path), elapsedNs=end['elapsedNs'])


def verify(exe, project, data, files, report):
    from .desktop import Desktop
    desk = Desktop(exe)
    folder = project.parent / 'native'
    folder.mkdir()
    copy = folder / project.name
    saved = folder / ('resaved.pdsprj' if project.name.casefold() != 'resaved.pdsprj' else 'reopened.pdsprj')
    first, second = folder / 'before.SDF', folder / 'reopened.SDF'
    native = report['result']['native'] = dict(saved=saved.name, backend=str(exe), backendSha256=digest(exe))
    for name in dict.fromkeys([project.name, *(f['program'] for f in data['firmware'])]):
        shutil.copyfile(project.parent / name, folder / name)
        _check(report, name, digest(project.parent / name), digest(folder / name))
    checks = report['checks']
    report['stage'] = 'nativeSave'
    with desk.open(copy) as (hwnd, pid):
        native['firstPid'] = pid
        desk.export(hwnd, pid, first)
        native['beforeSha256'] = verify_sdf(first, copy.name, data, report)
        native['command'] = _save_as(desk, hwnd, pid, saved)
    _check(report, str(copy), digest(project), digest(copy))
    native['firstSession'] = _journal(desk.journal.path, copy, native['firstPid'], first)
    after = _compare(saved, data, files, report)
    checks['nativeSave'] = 'pass'
    report['stage'] = 'nativeReopen'
    with desk.open(saved) as (hwnd, pid):
        native['secondPid'] = pid
        desk.export(hwnd, pid, second)
    _check(report, str(saved), native['savedSha256'], digest(saved))
    native['secondSession'] = _journal(desk.journal.path, saved, native['secondPid'], second)
    _check(report, str(first), native['beforeSha256'], digest(first))
    _check(report, 'reopened.firmware', data['firmware'], _read(saved)[0]['firmware'])
    checks['nativeReopen'] = 'pass'
    report['stage'] = 'sdfComparison'
    native['reopenedSha256'] = verify_sdf(second, saved.name, after, report)
    checks['sdfComparison'] = 'pass'


def replay(folder, files, data, report):
    report['stage'] = 'replay'
    receipt = evidence_file(folder, 'edit.report.json')
    report['inputs']['receipt'] = digest(receipt)
    raw = read_json(receipt)
    require(isinstance(raw, dict) and raw.get('command') == 'edit' and raw.get('protocolVersion') == 1,
            '需要版本 1 的 edit 报告')
    if raw.get('exitCode') != 0 or not isinstance(raw.get('checks'), dict) or not all(
            raw['checks'].get(k) == 'pass' for k in ('nativeSave', 'nativeReopen', 'sdfComparison')):
        raise EvidenceMissing('缺少成功的双 SDF 原生另存记录')
    try:
        _review(raw, folder, files, data, report)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f'原生另存记录字段异常 {exc}') from exc
    _check(report, 'receipt', report['inputs']['receipt'], digest(receipt))
    report['checks'].update(readback='pass', sdfComparison='pass')


def _sessions(native, recorded, copy, saved, first, second, report):
    from .health_session import read_journal
    # 早期 8.17 回执只记录 PID。根据日志首行关联工程，仍须核对两次导出的摘要和清理结果。
    logs = {}
    for path in sorted(native.glob('desktop-*.jsonl')):
        require(re.fullmatch(r'desktop-[0-9a-f]{32}\.jsonl', path.name), '无效原生会话路径')
        rows = read_journal(path)
        name = rows[0].get('project')
        require(name in (copy.name, saved.name) and name not in logs, f'{path.name} 工程不匹配或重复')
        logs[name] = (path, rows[0]['startedUtcNs'], rows[-1]['elapsedNs'] - rows[0]['elapsedNs'])
    result = report['result']['native']
    for which, project, sdf in [('first', copy, first), ('second', saved, second)]:
        if project.name not in logs:
            raise EvidenceMissing(f'{project.name} 缺少桌面日志')
        path, start, duration = logs[project.name]
        pid = recorded[which + 'Pid']
        key = which + 'Session'
        result[key] = _journal(path, project, pid, sdf)
        if key in recorded:
            _check(report, path.name, recorded[key], result[key])
        result[which + 'Pid'] = pid
        if which == 'first':
            closed = start + duration
        else:
            require(start >= closed, '重开时间早于首次关闭')


def _review(raw, folder, files, data, report):
    result = report['result']
    _check(report, 'sourceSha256', result['sourceSha256'], raw['inputs']['project'])
    _check(report, 'operations', [s['operation'] for s in result['steps']], [s['operation'] for s in raw['result']['steps']])
    _check(report, 'members', result['members'], raw['result']['members'])
    _check(report, 'source.firmware', result['before']['firmware'], raw['result']['before']['firmware'])
    _check(report, 'firmware', data['firmware'], raw['result']['firmware'])
    preview = json.loads(json.dumps(result['preview']))
    for key in ('preview', 'readback'):
        _check(report, key, preview, raw['result'][key])
    name = Path(result['before']['source']['path']).name
    project = evidence_file(folder, name, raw['result']['projectSha256'])
    before, generated = _read(project)
    require(generated == files, '重算的归档成员与原记录不符')
    recorded = raw['result']['native']
    require(recorded['saved'] in ('resaved.pdsprj', 'reopened.pdsprj'), '另存路径异常')
    native = folder / 'native'
    require(not native.is_symlink(), '复判目录为链接')
    for image in data['firmware']:
        for root in (folder, native):
            evidence_file(root, image['program'], image['sha256'])
    _check(report, 'firmware', data['firmware'], before['firmware'])
    copy = evidence_file(native, name, digest(project))
    saved = evidence_file(native, recorded['saved'], recorded['savedSha256'])
    first = evidence_file(native, 'before.SDF', recorded['beforeSha256'])
    second = evidence_file(native, 'reopened.SDF', recorded['reopenedSha256'])
    result['native'] = dict(saved=saved.name, replay=str(folder))
    _check(report, 'Save Project As', 517, recorded['command'])
    _sessions(native, recorded, copy, saved, first, second, report)
    after = _compare(saved, before, files, report)
    for key, path, design, extracted in [('beforeSha256', first, name, before), ('reopenedSha256', second, saved.name, after)]:
        result['native'][key] = verify_sdf(path, design, extracted, report)
    _check(report, 'formatChanges', result['native']['formatChanges'], recorded['formatChanges'])
    _check(report, 'native.difference', json.loads(json.dumps(result['native']['difference'])), recorded['difference'])
