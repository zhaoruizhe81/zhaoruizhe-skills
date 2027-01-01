"""Evidence-backed CM3 layouts shared by preflight, desktop capture and replay."""
import re
from copy import deepcopy
from pathlib import Path

from . import watch_display as display, watch_pixels as pixels
from .evidence_io import EvidenceMissing, canonical, digest, evidence_file, fingerprint, sha
from .validation import fields, integer, require
from .validation import read_snapshot_json as read_json

_PDS = dict(version=[8, 17, 37159, 0], sha256='0c867df27ff9f472290ae7a0441650ce2b3608988e5f05884241e89b824e561e',
            screen=[1920, 1080], language='zh-CN')
_ARCHIVE = {'single': '5095ed5be797a98ed4fc28edc93119d282abea03f058562b6544d2c9c5de0097',
            'dual': '46eaffdc6f2e209ee635ad4b9856a387628c92bec1a4e7a724cdf93d16104570'}
_FRAMES = {'single': '7d60698672aa6a614b46a1f02e7eeef612eb48180772558ddf948852d5a902a8',
           'dual': '907c0045ea48db4a7945a94651214eb70ad0127bd95d9bcc3c6d89ef2049327e'}
_BUILTIN_RGB = {'3d17f77e6f6277c0dd02656438c1f2df780d0e2d4a9046146a4aab203ac6369b',
                'd84ed305de54147c8aeb802384ef12ddf5fd103a539aa1a66abdbb48f0a83908'}
_LABELS = {'zh-CN': ('原理图绘制', '调试', '停止仿真'), 'en-US': ('Schematic Capture', 'Debug', 'Stop Simulation')}


def _need(test, message):
    if not test:
        raise EvidenceMissing(message)


def _sha(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), '需要完整的小写 SHA-256')
    return value


def menu_item(menu, path, cmd):
    matches = [r for r in menu if r['path'] == path or r['command'] == cmd]
    if (len(matches) != 1 or matches[0]['path'] != path or matches[0]['command'] != cmd
            or matches[0]['flags'] & 11):
        raise EvidenceMissing(f'调试菜单缺少唯一可用项 {path}')
    return matches[0]


def _builtin():
    layouts = {}
    for mode, origin in _ARCHIVE.items():
        dual = mode == 'dual'
        panes = [dict(path=['调试', f'{3+i}. CM3', f'{title} - U{i+1}'], command=644+38*i+offset)
                 for i in range(2 if dual else 1)
                 for offset, title in ((0, '3. Registers'), (3, '6. RAM at 0x20000000'))]
        layouts[mode] = dict(sourceSha256=origin, frameSha256=_FRAMES[mode], rects=pixels.default_rects(dual),
                             panes=panes, breakpoint=not dual)
    return dict(id='builtin', pds=deepcopy(_PDS),
                titleSuffix=' - Proteus 8 Professional - 原理图绘制', frame=[1920, 1032], bar=[274, 1012, 674, 1027],
                stop=dict(path=['调试', '停止仿真'], command=582), layouts=layouts)


def summary(profile):
    return dict(id=profile['id'], sha256=fingerprint(profile), pds=profile['pds'], frame=profile['frame'],
                layouts={mode: dict(sourceSha256=data['sourceSha256'], breakpoint=data['breakpoint'])
                         for mode, data in profile['layouts'].items()})


def layout(profile, dual, bp=None):
    mode = 'dual' if dual else 'single'
    selected = profile['layouts'].get(mode)
    if dual and bp and selected:
        from . import watch_joint
        target = bp['node'] if isinstance(bp, dict) else 'U1'
        if selected['breakpoint']:
            return watch_joint.target_layout(selected, target)
        return watch_joint.layout(profile, selected, target)
    _need(selected and (not bp or selected['breakpoint']), f'{profile["id"]} 缺少 {mode} 布局或源码断点标定')
    return selected


def _identity(pds, *, measured=False, query=False):
    fields(pds, '/pds', ('version', 'sha256', 'screen', 'language') + (('dpi',) if measured else ()))
    if measured:
        integer(pds['dpi'], 48, 960, '/pds/dpi')
    _sha(pds['sha256'])
    for key, count, low in [('version', 4, 0), ('screen', 2, 1)]:
        values = pds[key]
        require(isinstance(values, list) and len(values) == count, f'校准 {key} 维度不符')
        for n in values:
            integer(n, low, 65535, key)
    require(isinstance(pds['language'], str) and pds['language'] in _LABELS, '未知的 PDS 界面语言')
    if not query:
        require(pds['sha256'] != _PDS['sha256'] or pds['version'] == _PDS['version'], '同一 PDS 文件版本矛盾')


def _source(root, item):
    fields(item, '/sources', ('path', 'sha256'))
    name = item['path']
    require(isinstance(name, str) and all(re.fullmatch(r'[\w-][\w .-]*', s) and not s.endswith((' ', '.'))
                                         for s in name.split('/')), '校准来源须为索引目录内的相对路径')
    path = root
    for part in name.split('/'):
        path = path / part
        require(not path.is_symlink(), '校准来源不允许符号链接')
    require(path.resolve().is_relative_to(root.resolve()), '校准来源越界')
    origin = _sha(item['sha256'])
    raw = read_json(evidence_file(path.parent, path.name, origin))
    _need(raw['complete'] is True and raw['stage'] == 'review' and not raw.get('warnings') and not raw.get('error'),
          '校准来源采集未完成')
    pds = raw['pds']
    # Only pinned C17 captures can supply geometry without a recorded screen and language.
    if origin in _ARCHIVE.values():
        pds = deepcopy(_PDS)
    else:
        require(type(raw['version']) is int and (raw['command'], raw['version']) in
                (('watch', 3), ('watch', 4), ('watch-calibration', 1), ('watch-calibration', 2)), '未知的校准采集格式')
        if raw['command'] == 'watch':
            receipt = read_json(evidence_file(path.parent, 'watch.report.json'))
            require(receipt['source'] == 'native' and receipt['traceSha256'] == origin
                    and receipt['checks']['calibration'] == 'pass' and receipt['calibration'] == raw['calibration']
                    and display.identity(raw['calibration']['pds']) == display.identity(pds),
                    '校准来源缺少对应的实采回执或身份矛盾')
    measured = (raw['command'], raw['version']) in (('watch', 4), ('watch-calibration', 2))
    _identity(pds, measured=measured)
    frame_sha = _sha(raw['files']['read-2.png'])
    require(frame_sha not in _FRAMES.values() or display.identity(pds) == display.identity(_PDS),
            '内置标定原图不能标为另一环境')
    suffix, debug, stop = _LABELS[pds['language']]
    title = f' - Proteus {pds["version"][0]} Professional - {suffix}'
    _need(raw['title'].endswith(title), '校准来源与 PDS 主窗口语言或版本不符')

    files = {path: origin}

    def checked(file):
        sha = _sha(raw['files'][file])
        source = evidence_file(path.parent, file, sha)
        files[source] = sha
        return source

    menu = read_json(checked('debug-menu.json'))
    stopped = raw['stop']
    cmd = stopped['item']['command']
    integer(cmd, 1, 65534, 'stop.command')
    stop_path = [debug, stop]
    _need(stopped['issued'] is True and stopped['item'] == menu_item(menu, stop_path, cmd), '校准停止菜单不符')
    opened = raw['opened']
    require(isinstance(opened, list) and len(opened) in (2, 4), '需要完整的单或双节点采集')
    dual = len(opened) == 4
    panes = []
    for index, labels in enumerate(opened):
        ref = 'U' + str(index//2 + 1)
        window = ('Registers' if index % 2 == 0 else 'RAM at 0x20000000') + ' - ' + ref
        _need(isinstance(labels, list) and len(labels) == 3 and labels[0] == debug
              and re.fullmatch(r'\d+\. CM3', labels[1]) and re.fullmatch(r'\d+\. '+re.escape(window), labels[2]),
              '校准菜单与语言、CM3 窗口或位号不符')
        matches = [m['command'] for m in menu if m['path'] == labels]
        _need(len(matches) == 1, '校准菜单缺少唯一命令')
        integer(matches[0], 1, 65534, 'pane.command')
        menu_item(menu, labels, matches[0])
        panes.append(dict(path=labels, command=matches[0]))
    frame, bar, rects, target, rgb = _measure(checked, raw, dual, pds)
    require(all(digest(f) == sha for f, sha in files.items()), '校准来源在读取期间变化')
    common = dict(pds=pds, titleSuffix=title, stop=dict(path=stop_path, command=cmd), frame=frame, bar=bar)
    data = dict(sourceSha256=origin, frameSha256=frame_sha, rects=rects, panes=panes, breakpoint=bool(target))
    if measured:
        data['rgbSha256'] = rgb
    if dual and target:
        data['breakpointNode'] = target
    return common, 'dual' if dual else 'single', data


def _measure(checked, raw, dual, pds):
    from PIL import Image

    windows = read_json(checked('read-2.json'))
    roots = [w for w in windows if not w['root']]
    mains = [w['hwnd'] for w in roots if w['title'] == raw['title'] and w['cls'] == 'LX_APPLN_DClkNoDC']
    _need(len(mains) == 1, '校准主窗口不唯一')
    with Image.open(checked('read-2.png')) as im, Image.open(checked('read-2-time.png')) as clock:
        w, h = im.size
        _need(im.format == clock.format == 'PNG' and clock.size == (400, 15) and w*h <= 33554432
              and w == pds['screen'][0] and h <= pds['screen'][1],
              '校准帧与主屏尺寸或格式不符')
        frame, clock = im.convert('RGB'), clock.convert('RGB')
    rgb = sha(frame.tobytes())
    require(rgb not in _BUILTIN_RGB or display.identity(pds) == display.identity(_PDS), '内置标定像素不能标为另一环境')
    if 'dpi' in pds:
        _need(raw['frame'] == [w, h], '实测主窗和标定原图尺寸不符')
        _need(len({row['hwnd'] for row in roots}) == len(roots), '校准工具窗句柄重复')
        display.verify(raw, checked, [w, h], mains[0])
    pixels.paused_ns(clock)
    bars = []
    for row in windows:
        x, y, r, b = row['rect']
        if (row['root'] == mains[0] and row['cls'] == 'LX_APPLN_NoDC' and all(type(n) is int for n in row['rect'])
                and 0 <= x < r <= w and 0 <= y < b <= h
                and (r-x, b-y) == clock.size and frame.crop(row['rect']).tobytes() == clock.tobytes()):
            bars.append(row['rect'])
    _need(len(bars) == 1, '校准帧缺少唯一的独立暂停时间栏')
    rects = {}
    for title, (left, top, right, bottom) in pixels.default_rects(dual).items():
        hits = [row['rect'] for row in roots if row['title'] == 'CM3\\'+title and row['cls'] == 'QTool']
        _need(len(hits) == 1, f'校准窗口缺失或重复 {title}')
        x, y, r, b = rects[title] = hits[0]
        _need(all(type(n) is int for n in hits[0]) and 0 <= x < r <= w and 0 <= y < b <= h
              and (r-x, b-y) == (right-left, bottom-top), f'未校准的窗口尺寸 {title}')
    for ref in ('U1', 'U2') if dual else ('U1',):
        pixels.registers(frame, roots, ref, dual=dual, names=('PC',), rects=rects)
        pixels.memory(frame, roots, ref, dual, pixels.SRAM, 1, rects=rects)
    target = None
    bp = (not dual or 'dpi' in pds) and 'breakpoint.png' in raw['files']
    if bp:
        point = read_json(checked('plan.json'))['breakpoint']
        target = point.get('node', 'U1')
        _need(target == 'U1' or (dual and target == 'U2'), '校准断点位号不符')
        integer(point['line'], 1, 28, 'breakpoint.line')
        for key in ('fileLabelSha256', 'rowSha256'):
            _sha(point[key])
        source = pixels.source_row(frame, roots, point, False, rects=rects)
        with Image.open(checked('breakpoint.png')) as after:
            _need(after.format == 'PNG' and after.size == frame.size, '校准断点帧尺寸或格式不符')
            rows = [row for row in read_json(checked('breakpoint.json')) if not row['root']]
            _need(pixels.source_row(after.convert('RGB'), rows, point, True, rects=rects) == source, '断点窗口变化')
    return [w, h], bars[0], rects, target, rgb


def load(calibration=None):
    if calibration is None:
        return [_builtin()]
    path = Path(calibration)
    doc = read_json(path)
    fields(doc, '', ('version', 'profiles'))
    integer(doc['version'], 1, 2, '/version')
    entries = doc['profiles']
    require(isinstance(entries, list) and entries, '校准索引需要至少一个配置')
    profiles, frames = [], set()
    for entry in entries:
        if entry == 'builtin':
            profile = _builtin()
        else:
            fields(entry, '/profiles', ('id', 'sources'))
            name, sources = entry['id'], entry['sources']
            require(isinstance(name, str) and name != 'builtin' and re.fullmatch(r'[\w.-]{1,64}', name), '校准 ID 无效')
            require(isinstance(sources, list) and 1 <= len(sources) <= 2, '需要单节点或双节点校准来源')
            profile = dict(id=name, layouts={})
            for item in sources:
                try:
                    common, mode, data = _source(path.parent, item)
                except (KeyError, AttributeError, IndexError, TypeError) as exc:
                    raise ValueError(f'{name} 校准来源字段不完整 {exc}') from exc
                if doc['version'] == 2:
                    _need('dpi' in common['pds'], 'v2 索引的外部标定需要逐帧 DPI 记录')
                require(not profile['layouts'] or all(profile[k] == v for k, v in common.items()), '同一配置来源冲突')
                require(mode not in profile['layouts'], '重复的校准布局')
                profile.update(common)
                profile['layouts'][mode] = data
        for other in profiles:
            require(other['id'] != profile['id'], '重复的校准 ID')
            _need(display.identity(other['pds']) != display.identity(profile['pds']) or other['frame'] != profile['frame'],
                  'PDS 校准配置匹配歧义')
            if other['pds']['sha256'] == profile['pds']['sha256']:
                require(other['pds']['version'] == profile['pds']['version'], '同一 PDS 文件版本矛盾')
        for data in profile['layouts'].values():
            fingerprints = {data['frameSha256'], data.get('rgbSha256', data['frameSha256'])}
            require(frames.isdisjoint(fingerprints), '不同校准配置复用了同一原图')
            frames.update(fingerprints)
        profiles.append(profile)
    return profiles


def candidates(pds, profiles):
    keys = ['version', 'sha256', 'screen', *(k for k in ('language', 'dpi') if k in pds)]
    identity = canonical({k: pds.get(k) for k in keys})
    found = [p for p in profiles if canonical({k: display.identity(p['pds'])[k] for k in keys}) == identity
             and ('frame' not in pds or canonical(pds['frame']) == canonical(p['frame']))]
    _need(found, '该 PDS 版本、文件摘要、主屏、窗口尺寸、DPI 或语言未校准')
    return found


def preflight(pds, calibration=None):
    if 'file' in pds and 'dpi' not in pds:
        try:
            pds = {**pds, **display.measure()}
        except EvidenceMissing as exc:
            raise EvidenceMissing(f'DPI 未校准，{exc}') from exc
    found = candidates(pds, load(calibration))
    return dict(candidates=[summary(p) for p in found], languageVerified='language' in pds,
                dpiVerified='dpi' in pds, frameVerified='frame' in pds, dpi=pds.get('dpi'), screen=pds['screen'])


def catalog(args, report):
    report['source'] = 'catalog'
    if any((args.manifest, args.plan, args.out, args.firmware, args.sim, args.replay)):
        raise ValueError('标定查询仅接受 --calibration 和一种查询模式')
    profiles = load(args.calibration)
    report['checks'].update(structure='pass', calibration='untested', execution='untested')
    if args.list_calibrations:
        report['profiles'] = [summary(p) for p in profiles]
        report['environments'] = {p['id']: dict(display.identity(p['pds']), frame=p['frame']) for p in profiles}
    else:
        report['checks']['environmentMatch'] = 'untested'
        query = read_json(args.match_environment)
        report['environment'] = query
        keys = ('version', 'sha256', 'language', 'screen', 'dpi', 'frame')
        fields(query, '', (), keys + ('layout', 'breakpoint', 'node'))
        missing = [k for k in keys if query.get(k) is None]
        _need(not missing, f'环境未确认 {missing}')
        _need(isinstance(query['language'], str) and query['language'] in _LABELS, '界面语言未校准')
        _identity({k: query[k] for k in keys if k != 'frame'}, measured=True, query=True)
        frame = query['frame']
        require(isinstance(frame, list) and len(frame) == 2, 'frame 需要宽、高')
        for value in frame:
            integer(value, 1, 65535, 'frame')
        found = candidates(query, profiles)
        _need(len(found) == 1, '环境缺少唯一校准配置')
        profile, = found
        if any(k in query for k in ('layout', 'breakpoint', 'node')):
            require(query.get('layout') in ('single', 'dual') and type(query.get('breakpoint', False)) is bool,
                    '指定布局应为 single 或 dual，breakpoint 应为布尔值')
            target = query.get('node', 'U1')
            dual = query['layout'] == 'dual'
            require('node' not in query or query.get('breakpoint'), 'node 只用于请求断点的布局')
            _need(target == 'U1' or (dual and target == 'U2'), '未标定该断点位号')
            data = layout(profile, dual, {'node':target} if query.get('breakpoint') else None)
            report['layout'] = dict(rects=data['rects'], breakpoint=data['breakpoint'],
                                    composed=bool(query.get('breakpoint') and not profile['layouts'][query['layout']]['breakpoint']))
            if query.get('breakpoint'):
                report['layout']['node'] = target
        report['match'] = summary(profile)
        report['checks']['environmentMatch'] = 'pass'
    report['stage'] = 'complete'
    return 0


def select(pds, profiles, stem, title):
    found = [p for p in candidates(pds, profiles) if title == stem + p['titleSuffix']]
    _need(len(found) == 1, 'PDS 标题与界面语言缺少唯一校准配置')
    return found[0]


def historical(pds, profiles):
    old = {k: _PDS[k] for k in ('version', 'sha256')}
    _need(fingerprint(pds) == fingerprint(old) and any(p['id'] == 'builtin' for p in profiles),
          '未绑定配置的历史采集仅支持内置 8.17 中文版')
    return _builtin()
