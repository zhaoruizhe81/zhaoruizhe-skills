"""只读解析交付目录。文件取自拓扑中的实际 UUID，不从设备名猜目录。"""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from .compiler import efz, topo
from .compiler.startup import SUPPORTED_MODELS, SWITCH_MODELS, compile_startup
from .lib.models import MODELS, ports_of
from .lib.settings import mac_issues


def _native(model):
    if model == 'Server':
        return 'PC.xml'
    if model in SWITCH_MODELS or model == 'Router':
        return 'flash.efz'
    if model in SUPPORTED_MODELS:
        return 'vrpcfg.zip'
    return ''


def _config(raw):
    lines = [s.strip() for s in raw.decode('utf-8-sig').splitlines() if s.strip()]
    if not lines or lines[-1] != 'return' or sum(s.startswith('sysname ') for s in lines) != 1:
        raise ValueError('启动配置不完整或设备名不唯一')
    return lines


def _safe(line):
    if line and re.search(r'password|cipher|pass-phrase|secret|community|\bpsk\b|authentication-key|key-string', line, re.I):
        return '[敏感配置已隐藏]'
    return line


def _card(raw):
    cards = ET.fromstring(raw).findall('./FrameCfg/NetCardNode')
    if len(cards) != 1 or len(set(n.tag for n in cards[0])) != len(cards[0]):
        raise ValueError('PC.xml 网卡记录缺失或重复')
    fields = ('domain', 'eth', 'ipaddr', 'ipmask', 'gateway', 'ipv6addr', 'ipv6gateway', 'ipv4dns', 'ipv6dns')
    return {k: cards[0].findtext(k) for k in fields}


def _image(path, model):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 40 << 20:
        raise ValueError('启动文件类型或大小异常')
    raw = path.read_bytes()
    if path.name == 'PC.xml':
        return _card(raw)
    if path.name == 'flash.efz':
        if efz.block_size(raw) != (1024 if model == 'Router' else 4096):
            raise ValueError('EFZ 分块大小与机型不符')
        raw = efz.startup_archive(raw)[0]
    else:
        efz._check_archive(raw)
    with ZipFile(BytesIO(raw)) as archive:
        cfg = archive.read('vrpcfg.cfg')
    return _config(cfg), sha256(cfg).hexdigest()


def _link(a, x, b, y, media):
    return ' ↔ '.join(sorted((f'{a} {x}', f'{b} {y}'))) + f' ({media})'


def _read(path, *, endpoints=None):
    if path.is_symlink() or path.suffix.lower() != '.topo' or path.parent.is_symlink():
        raise ValueError('需要普通工程目录中的 .topo 文件')
    root = ET.fromstring(path.read_text(encoding='utf-8-sig'))
    devices, ids, links, ports = {}, {}, [], set()
    for elem in root.findall('./devices/dev'):
        name, uid, model = (elem.get(k, '') for k in ('name', 'id', 'model'))
        if not name.strip() or name in devices or uid.lower() in ids:
            raise ValueError(f'设备名或 UUID 缺失、重复 {name} {uid}')
        folder = topo.device_dir(path.parent, uid)
        com = int(elem.get('com_port') or 0)
        if not 0 <= com <= 65535 or (com and com in ports):
            raise ValueError(f'{name} 控制台端口冲突或越界 {com}')
        ports.add(com)
        ids[uid.lower()] = name
        file = _native(model)
        options = topo._OPTION.findall(elem.get('settings', ''))
        if len(dict(options)) != len(options):
            raise ValueError(f'{name} settings 含重复参数')
        dev = devices[name] = dict(model=model, uuid=uid, console=com, bootmode=elem.get('bootmode'),
            ports=ports_of(model) if model in MODELS else [],
            slots=[dict(node.attrib) for node in elem.findall('./slot/interface')],
            settings=dict(options),
            file=f'{uid}/{file}' if file else '')
        if file:
            source = folder / file
            if not source.exists():
                dev['missing'] = True
            else:
                try:
                    image = _image(source, model)
                    if file == 'PC.xml':
                        dev['startup'] = image
                    else:
                        dev['startup'], dev['config_sha256'] = image
                except (OSError, ValueError, ET.ParseError) as exc:
                    dev['error'] = str(exc)
        elif model not in MODELS or MODELS[model].category not in ('terminal', 'ap', 'infra'):
            dev['error'] = '未知启动文件格式'
    if not devices:
        raise ValueError('拓扑中没有设备')
    for line in root.findall('./lines/line'):
        a, b = (ids.get(line.get(k, '').lower()) for k in ('srcDeviceID', 'destDeviceID'))
        if not a or not b or not line.findall('interfacePair'):
            raise ValueError('链路端点或端口缺失')
        for pair in line.findall('interfacePair'):
            def port(name, key):
                index = int(pair.get(key, '-1'))
                names = devices[name]['ports']
                return names[index] if 0 <= index < len(names) else f'index[{index}]'
            edge = (a, port(a, 'srcIndex'), b, port(b, 'tarIndex'), pair.get('lineName', ''))
            links.append(_link(*edge))
            if endpoints is not None:
                endpoints.append(edge)
    return {'devices': devices, 'links': sorted(links)}


def inspect(path):
    result = _read(Path(path))
    for dev in result['devices'].values():
        if isinstance(dev.get('startup'), list):
            dev['startup'] = list(map(_safe, dev['startup']))
        dev['settings'] = {k: v for k, v in dev['settings'].items() if not _safe(k).startswith('[')}
    return result


def _check_scope(report, checks, changes):
    """A complete report must cover the declared mode, even for shared display tables."""
    automatic = sum(not c.manual for c in checks)
    expected = dict(scope='full', planned=len(checks), total=len(checks), auto_total=automatic,
                    manual=len(checks)-automatic, passed=automatic, all_ok=True)
    for field, value in expected.items():
        actual = report.get(field)
        if type(actual) is not type(value) or actual != value:
            changes.append(dict(source='runtime', field=field, status='different', expected=value))
    rows = report.get('cases', [])
    wanted = Counter((c.device, c.name, c.command, c.kind, c.expect, c.manual,
                      'MANUAL' if c.manual else 'PASS') for c in checks)
    fields = ('device', 'title', 'command', 'kind', 'expect', 'manual', 'status')
    if (any(type(r.get('manual')) is not bool or not all(isinstance(r.get(k), str) for k in fields if k != 'manual')
            for r in rows) or Counter(tuple(r[k] for k in fields) for r in rows) != wanted):
        changes.append(dict(source='runtime', field='cases', status='conflict', automatic=True))


def _runtime(plan, devices, report, changes, *, require_runtime=False):
    from .driver.acceptance import (deny_result, derive_checks, display_snapshot, _eval, ipv4_values,
                                    station_tables, uncovered_items)
    if not isinstance(report, dict):
        raise ValueError('运行记录必须是 JSON 对象')
    cases = report.get('cases', [])
    if not isinstance(cases, list) or not all(isinstance(r, dict) for r in cases):
        raise ValueError('运行记录需要 cases 数组')
    by_command = {}
    for row in cases:
        if not all(isinstance(row.get(k, ''), str) for k in ('device', 'command', 'title', 'output')):
            raise ValueError('运行记录的设备、命令、标题和回显必须是字符串')
        by_command.setdefault((row.get('device'), row.get('command')), []).append(row)
    seen = set()
    has_pc = any(d.model == 'PC' for d in plan.devices)
    if ((require_runtime or 'endpoints' in report) and type(report.get('endpoints')) is not bool
            or (report.get('endpoints') is True and not has_pc)):
        changes.append(dict(source='runtime', field='endpoints', status='invalid'))
    checks = derive_checks(plan, endpoints=devices if has_pc and report.get('endpoints') is True else None)
    if require_runtime:
        _check_scope(report, checks, changes)
    # Repeated assertions may share a table, but never combine inconsistent captures.
    wireless = {}
    for (device, command), rows in by_command.items():
        if command and command.startswith('display '):
            snapshots = {display_snapshot(command, r['output']) for r in rows
                         if r.get('output') and not r.get('manual')}
            if len(snapshots) > 1:
                changes.append(dict(source='runtime', device=device, field=_safe(command),
                                    status='conflict', automatic=True))
                rows.clear()
            elif snapshots and command in ('display ap all', 'display vap all', 'display station all'):
                wireless.setdefault(device, {})[command] = next(iter(snapshots))
    for device, tables in wireless.items():
        try:
            station_tables(tables)
        except ValueError as exc:
            changes.append(dict(source='runtime', device=device, field='display station all',
                                status='conflict', actual=str(exc), automatic=True))
    controls = {c.name: c for c in checks if c.kind == 'control'}
    from .driver import endpoints, terminal
    samples = []
    for c in checks:
        if c.kind == 'pc_ip':
            rows = [r for r in by_command.get((c.device, c.command), []) if r.get('title') == c.name]
            if len(rows) == 1 and not rows[0].get('manual'):
                samples.append((c, rows[0].get('output', '')))
    verified, conflicts = endpoints.verified_addresses(samples)
    for c in checks:
        key = (c.device, c.command)
        seen.add(key)
        matches = by_command.get(key, [])
        exact = [r for r in matches if r.get('title') == c.name]
        # 同一 display 的输出可复判多项。ping 对照和业务探测必须分别取证。
        if not require_runtime and c.command.startswith('display ') and c.kind != 'station':
            row = next((r for r in matches if r.get('output') and not r.get('manual')), {})
        else:
            row = exact[0] if len(exact) == 1 else {}
        if c.pc and (len(exact) != 1 or (c.kind != 'pc_ip' and c.device not in verified)):
            row = {}
        out = row.get('output', '')
        state = 'uncollected'
        actual = None
        if out and not c.manual and not row.get('manual'):
            if c.kind == 'pc_ip':
                ok = c.device in verified
                actual = conflicts.get(c.device)
            else:
                ok = (endpoints.evaluate(c, out, verified.get(c.device)) if c.pc else _eval(c, out)[0])
            if c.kind == 'sysname' and 'vrpcfg.cfg SHA256=' in out:
                dev = devices.get(c.device, {})
                prefix = f"{dev.get('file')} vrpcfg.cfg SHA256={dev.get('config_sha256')} {c.expect} AP="
                ok = (dev.get('model') == 'AC6005' and bool(dev.get('config_sha256'))
                      and out == prefix + str(len(c.ap_names)))
            if c.kind == 'flow' and c.expect == 'deny':
                probe = controls.get(c.name + ' 对照可达')
                refs = [r for r in cases if probe and r.get('device') == probe.device and
                        r.get('command') == probe.command and r.get('title') == probe.name]
                control = (len(refs) == 1 and not refs[0].get('manual') and
                           (endpoints.evaluate(probe, refs[0].get('output', ''), verified.get(probe.device))
                            if probe.pc else _eval(probe, refs[0].get('output', ''))[0]))
                if c.pc:
                    try:
                        terminal.check_remote(c.command.split()[-1], verified[c.device])
                        ok, pending, _ = endpoints.blocked(c, out, control)
                    except ValueError:
                        ok, pending = False, False
                else:
                    ok, pending, _ = deny_result(c, out, control)
                if pending:
                    out = ''
            if ok:
                continue
            if out:
                state = 'different'
                if c.kind == 'ipv4':
                    actual = ipv4_values(out, c.expect.split()[0])
        changes.append(dict(source='runtime', device=c.device, field=c.name, status=state, automatic=not c.manual,
                            expected=_safe(c.expect), actual=actual))
    for row in cases:
        if (row.get('device'), row.get('command')) not in seen:
            changes.append(dict(source='runtime', device=row.get('device'), field=_safe(row.get('command')), status='extra'))
    for item in uncovered_items(plan):
        changes.append(dict(source='runtime', field=item, status='uncollected'))
    return any(not c.manual for c in checks)


def compare(plan, path, *, runtime=None, diff=False, strict=False, require_runtime=False):
    path = Path(path)
    endpoints = []
    snapshot = _read(path, endpoints=endpoints)
    devices, changes = snapshot['devices'], []
    for name, key, issue in mac_issues(devices):
        changes.append(dict(source='disk', device=name, file=path.name, field=key, status='invalid', actual=issue))
    if strict:
        from .native import recover
        from .spec.validate import errors, validate
        for issue in errors(validate(plan)):
            changes.append(dict(source='semantic', field=issue.where, status='invalid', actual=issue.message))
        if changes:
            return dict(ok=False, devices=len(devices), links=len(snapshot['links']), differences=changes)
        try:
            recover(snapshot, endpoints)
        except ValueError as exc:
            changes.append(dict(source='semantic', field='启动配置', status='invalid', actual=str(exc)))
    def change(device, field, expected, actual, file=path.name, *, redacted=False):
        if redacted or expected != actual:
            status = 'missing' if actual is None else 'extra' if expected is None else 'different'
            changes.append(dict(source='disk', device=device, file=file, field=field,
                                status=status, expected=expected, actual=actual))
    for name in sorted(set(devices) - {d.name for d in plan.devices}):
        change(name, 'device', None, devices[name]['model'])
    for d in plan.devices:
        dev = devices.get(d.name)
        if dev is None or dev['model'] != d.model:
            change(d.name, 'model', d.model, dev and dev['model'])
            continue
        if d.spec.console and not dev['console']:
            change(d.name, 'com_port', '1..65535', None)
        if not d.spec.console and dev['console']:
            change(d.name, 'com_port', 0, dev['console'])
        if dev['file'] and d.model != 'Server':
            change(d.name, 'bootmode', '0', dev['bootmode'])
        groups = [(g.sztype, g.name, g.count) for g in d.spec.groups]
        slots = [(n.get('sztype'), n.get('interfacename'), int(n.get('count', 0))) for n in dev['slots']]
        change(d.name, 'slots', groups, slots)
        saved = dev['settings']
        if not strict and d.model == 'PC' and saved.get('simpc_dhcp_state') == '1':
            from .native import check_saved_lease
            try:
                check_saved_lease(*(saved.get('simpc_' + k, '') for k in ('ip','mask','gateway')))
            except ValueError as exc:
                changes.append(dict(source='disk', device=d.name, field='DHCP', status='invalid', actual=str(exc)))
        prev = ' '.join(f'-{k} {v}' for k, v in saved.items())
        # AP 注册和 STA 验收均使用规划派生的 MAC，不能用待查文件自身作为期望值。
        if d.spec.category == 'ap' or d.model == 'STA':
            prev = ''
        options = dict(topo._OPTION.findall(topo.terminal_settings(plan, d, previous=prev)))
        for k, value in options.items():
            change(d.name, k, value, saved.get(k))
        file = dev['file']
        if 'error' in dev or dev.get('missing'):
            change(d.name, 'startup', '可读取的原生配置', dev.get('error'), file or path.name)
        elif d.model == 'Server':
            for k in _card(topo.server_xml(plan, d)):
                change(d.name, k, options[k], dev['startup'].get(k), file)
        elif file:
            expected = _config(compile_startup(plan, d))
            actual = dev['startup']
            if expected != actual:
                from difflib import SequenceMatcher
                for tag, i, j, a, b in SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes():
                    if tag != 'equal':
                        change(d.name, f'vrpcfg.cfg:{a+1}',
                               [_safe(s) for s in expected[i:j]] or None,
                               [_safe(s) for s in actual[a:b]] or None, file, redacted=True)
    links = Counter(_link(l.a, l.a_port, l.b, l.b_port, l.media) for l in plan.links)
    actual = Counter(snapshot['links'])
    for link in sorted(links.keys() | actual.keys()):
        change('', link, links.get(link), actual.get(link))
    if diff or require_runtime:
        automatic = _runtime(plan, devices, {} if runtime is None else runtime, changes, require_runtime=require_runtime)
        if require_runtime:
            from .driver.selection import identity
            key = runtime.get('project_id') if runtime else None
            if key != identity(plan, path, endpoints=bool(runtime and runtime.get('endpoints') is True)):
                changes.append(dict(source='runtime', field='project_id', status='different' if key else 'missing'))
        if require_runtime and not (automatic and runtime and runtime.get('cases')):
            changes.append(dict(source='runtime', field='cases', status='missing'))
    return dict(ok=not any(c['status'] != 'uncollected' or (require_runtime and c.get('automatic')) for c in changes), devices=len(devices),
                links=sum(actual.values()), differences=changes)


def package(plan, path, output):
    path, output = Path(path), Path(output)
    report = compare(plan, path, strict=True)
    if not report['ok']:
        raise ValueError(f'工程回读失败，请先 verify，首项 {report["differences"][0]}')
    if output.suffix.lower() != '.zip' or output.exists() or output.is_symlink():
        raise ValueError('打包需要新的 .zip 文件')
    snapshot = _read(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp) / 'package.zip'
        with ZipFile(bundle, 'x', compression=ZIP_DEFLATED) as z:
            z.write(path, path.name)
            for dev in snapshot['devices'].values():
                folder = topo.device_dir(path.parent, dev['uuid'])
                if folder.is_dir():
                    z.writestr(folder.name + '/', b'')
                if dev['file']:
                    z.write(path.parent / dev['file'], dev['file'])
        with ZipFile(bundle) as z:
            z.extractall(Path(tmp) / 'check')
            if not compare(plan, Path(tmp) / 'check' / path.name, strict=True)['ok']:
                raise ValueError('压缩包解压回读失败')
        os.link(bundle, output)
    return report
