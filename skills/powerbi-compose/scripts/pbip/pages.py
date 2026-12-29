"""按 PBIR 内部名取证。截图与操作记录一起搬迁，离线复核无需启动 Desktop。"""

import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zipfile import BadZipFile

from .fingerprints import digest_file, fingerprint
from .inspection import inspect_structure
from .page_driver import METHOD, desktop_copy
from .page_detail import validate_detail, matrix_states, targets, forecast_properties, verify_detail
from .readback import unique_keys
from .spec import _load_spec, page_name


def _names(items, where):
    if (not isinstance(items, list) or not all(isinstance(v, str) and v.strip() for v in items)
            or len(items) != len(set(items))):
        raise ValueError(f'{where} 应为无重复的名称数组')
    return items


def load_plan(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_keys) if path else {}
    return _validate_plan(data)


def _validate_plan(data):
    if not isinstance(data, dict) or set(data) - {'includeHidden', 'sequence', 'matrix', 'expanded', 'forecasts', 'focus', 'visibleOnly', 'fullTables', 'expectedEmpty'}:
        raise ValueError('页面计划含未知字段，请核对 includeHidden 和 sequence 等选项')
    validate_detail(data)
    _names(data.get('includeHidden', []), 'includeHidden')
    if 'sequence' in data:
        seq = data['sequence']
        if not isinstance(seq, dict) or set(seq) != {'page', 'slicer', 'cards', 'initial', 'select', 'clear'}:
            raise ValueError('sequence 需要 page、slicer、cards、initial、select、clear')
        if not _names(seq['select'], 'select') or not _names(seq['cards'], 'cards'):
            raise ValueError('select 和 cards 不能为空')
        _names([seq['initial'], *seq['select'], seq['clear']], '操作步骤')
        _names([seq['slicer'], *seq['cards']], '视觉')
        _names([seq['page']], 'page')
        if any(x.startswith('-') for x in seq['select']):
            raise ValueError('不支持以 - 起始的切片器项')
    return data


def _inventory(pbix, plan, expected):
    structure = inspect_structure(pbix)
    include = set(plan.get('includeHidden', []))
    pages = []
    for name in structure['pagesMetadata']['pageOrder']:
        node = structure['pages'][name]
        info = node['definition']
        hidden = info.get('visibility') == 'HiddenInViewMode'
        visuals = {k: v['visual']['visualType'] for k, v in node['visuals'].items()}
        pages.append(dict(page=name, display=info['displayName'], hidden=hidden, visuals=visuals,
                          required=not hidden or name in include, status='未执行' if not hidden or name in include else '跳过'))
        forecasts = targets(plan, name, 'forecasts')
        if forecasts:
            pages[-1]['forecast'] = {v: forecast_properties(node['visuals'][v]['visual']) for v in forecasts}
    seq = plan.get('sequence') or plan.get('matrix')
    for vis in plan.get('expectedEmpty', {}):
        if not any(p['page'] == seq['page'] and p['visuals'].get(vis) == 'tableEx' for p in pages):
            raise ValueError(f'缺少预期空表目标 {vis}')
    if seq and any(p['page'] == seq['page'] and not p['required'] for p in pages):
        raise ValueError('交互页已隐藏，需在 includeHidden 中明确指定')
    for kind in ('expanded','forecasts','focus','visibleOnly','fullTables'):
        for target in plan.get(kind, []):
            page, vis = target.split('/')
            if not any(p['page'] == page and p['required'] and vis in p['visuals'] for p in pages):
                raise ValueError(f'缺少必验目标 {target}')
            if kind == 'fullTables' and not any(p['page'] == page and p['visuals'][vis] in ('pivotTable','tableEx') for p in pages):
                raise ValueError(f'{target} 需要表格或矩阵')
    for name in dict.fromkeys([*expected, *sorted(include), *([seq['page']] if seq else [])]):
        if name not in structure['pages']:
            pages.append(dict(page=name, required=True, status='缺失'))
    return pages


def _tabs(pages, tabs):
    names = [p['display'] for p in pages]
    _names(names, '页面显示名，驱动按显示名关联 PBIR，重名有歧义')
    if [p['name'] for p in tabs] != names or [p['index'] for p in tabs] != list(range(len(pages))):
        raise ValueError(f'Desktop 页签与 PBIX 页序不符，期望 {names}，实际 {[p["name"] for p in tabs]}')
    for page, tab in zip(pages, tabs):
        if tab['hidden'] != page['hidden']:
            raise ValueError(f'{page["page"]} 页面隐藏状态不符')


def _number(text):
    units = {'': 1, '千': 1000, '万': 10000, '百万': 1000000, '亿': 100000000, '%': Decimal('.01')}
    match = re.fullmatch(r'([+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?)\s*(千|万|百万|亿|%)?', text.strip())
    if not match:
        raise ValueError(f'卡片读数格式无法确认 {text!r}')
    value = Decimal(match[1].replace(',', '')) * units[match[2] or '']
    return int(value) if value == int(value) else float(value)


def _mapping(page, legend):
    index = {v['id']: v['index'] for v in legend if v.get('id')}
    if (len(index) != len(legend) or len(set(index.values())) != len(index) or
            {v.get('id'): v['type'] for v in legend} != page['visuals'] or not index):
        raise ValueError(f'{page["page"]} 实际视觉与 PBIR 不一致、标识缺失或未渲染')
    return index


def _read_state(page, seq, action, index, reads):
    by_index = {v['index']: v for v in reads}
    if len(by_index) != len(reads):
        raise ValueError('存在重复的视觉读数编号')
    selected = by_index.get(index[seq['slicer']], {}).get('selected')
    if selected != ([action] if action else []):
        raise ValueError(f'实际选中项不符 {selected}')
    raw = {}
    for name in seq['cards']:
        card = by_index.get(index[name], {})
        if card.get('kind') != 'card' or len(card.get('values', [])) != 1:
            raise ValueError(f'{name} 缺少唯一的可见卡片读数')
        raw[f'{page["page"]}/{name}'] = card['values'][0]['value']
    return selected, raw, {k: _number(v) for k, v in raw.items()}


def _states(seq, focus=()):
    if not seq:
        states = [('页面', None)]
    elif 'slicers' in seq:
        states = matrix_states(seq)
    else:
        states = [(seq['initial'], None), *((x, x) for x in seq['select']), (seq['clear'], '')]
    return states + [('焦点模式', {'focus': vis}) for vis in focus]


def _capture_page(driver, page, tab, seq, doc, folder):
    evidence = doc['pageEvidence']
    frames = evidence['frames']
    index = None
    matrix = seq if seq and 'slicers' in seq else None
    if matrix:
        if (page['visuals'].get(matrix['visual']) != 'pivotTable' or
                any(page['visuals'].get(s) != 'slicer' for s in matrix['slicers'])):
            raise ValueError('双选需要两个切片器和一个矩阵')
    elif seq:
        for name, kind in [(seq['slicer'], 'slicer'), *((v, 'card') for v in seq['cards'])]:
            if page['visuals'].get(name) != kind:
                raise ValueError(f'{name} 缺失或类型不是 {kind}')
    for step, action in _states(seq, targets(evidence['plan'], page['page'], 'focus')):
        file = folder / f'{len(frames)+1:03d}.png'
        frame = dict(page=page['page'], step=step, action=action, image=file.name,
                     pbixSha256=doc['pbixSha256'], method=METHOD)
        frames.append(frame)
        if isinstance(action, dict):
            focus = driver.focus(tab, index[action['focus']], file)
            frame.update(**focus, capturedAt=datetime.now(timezone.utc).isoformat(), display=page['display'],
                         visualIndex=index, fingerprint=fingerprint(file))
            continue
        control = (action[0] if matrix else seq['slicer']) if index and seq else None
        full = targets(evidence['plan'], page['page'], 'fullTables')
        options = {'full':full} if full else {}
        display, shot, reads = driver.frame(tab, file, action, index[control] if control else None, **options)
        frame.update(capturedAt=datetime.now(timezone.utc).isoformat(), display=display,
                     size=shot['size'], fingerprint=fingerprint(file))
        if display != page['display']:
            raise ValueError(f'截图页错误 {display}')
        current = _mapping(page, shot['legend'])
        if index is not None and current != index:
            raise ValueError('操作过程中视觉编号变化')
        index = frame['visualIndex'] = current
        if 'detail' in shot:
            data = {v['index']: v for v in shot['detail']}
            frame['detail'] = {v:data[i] for v,i in index.items() if data[i]['errors'] or
                               page['visuals'][v] in ('pivotTable','tableEx') or
                               v in targets(evidence['plan'], page['page'], 'forecasts')}
        if matrix:
            items = {v['index']:v for v in reads}
            frame['selected'] = {s:items[index[s]]['selected'] for s in matrix['slicers']}
        elif seq:
            selected, raw, actual = _read_state(page, seq, action, index, reads)
            frame.update(selected=selected, raw=raw)
            doc['steps'].append(dict(step=step, actual=actual, note=file.name))
    page['status'] = '已采集'


def check_frames(doc, folder):
    """重读 PNG 身份和状态序列，不信任旧的通过标记。"""
    evidence = doc['pageEvidence']
    plan = evidence['plan']
    frames = evidence['frames']
    seen, steps, i = {}, [], 0
    for page in evidence['pages']:
        if not page['required']:
            continue
        if page['status'] != '已采集':
            raise ValueError(f'{page["page"]} {page["status"]}')
        seq = plan.get('sequence') or plan.get('matrix')
        if seq and seq['page'] != page['page']:
            seq = None
        initial = indices = None
        matrix = seq if seq and 'slicers' in seq else None
        selected = {k:[] for k in matrix['slicers']} if matrix else {}
        previous = {}
        for step, action in _states(seq, targets(plan, page['page'], 'focus')):
            frame = frames[i]
            i += 1
            name = f'{i:03d}.png'
            path = folder / name
            if (frame['image'] != name or frame['page'] != page['page'] or frame['display'] != page['display'] or
                    frame['step'] != step or frame['action'] != action or frame['method'] != METHOD or
                    frame['pbixSha256'] != doc['pbixSha256'] or not datetime.fromisoformat(frame['capturedAt']).tzinfo):
                raise ValueError(f'{name} 页面、操作或文件身份不符')
            mapping = frame['visualIndex']
            if (not mapping or set(mapping) != set(page['visuals']) or
                    not all(type(v) is int and v >= 0 for v in mapping.values()) or
                    len(set(mapping.values())) != len(mapping) or (indices is not None and indices != mapping)):
                raise ValueError(f'{name} 视觉索引与页面不符')
            indices = mapping
            if path.is_symlink() or fingerprint(path) != frame['fingerprint']:
                raise ValueError(f'{name} 截图指纹不符')
            with path.open('rb') as stream:
                header = stream.read(24)
            if (header[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' or
                    [int.from_bytes(header[j:j+4], 'big') for j in (16, 20)] != frame['size']):
                raise ValueError(f'{name} PNG 头或尺寸异常')
            identity = frame['fingerprint']['sha256']
            if isinstance(action, dict):
                if identity in seen or frame.get('returned') is not True or not frame.get('label'):
                    raise ValueError(f'{name} 焦点模式图片重复或未确认返回')
                seen[identity] = (page['page'], action['focus'])
                continue
            for vis, data in frame.get('detail', {}).items():
                if vis not in mapping or data['index'] != mapping[vis]:
                    raise ValueError(f'{name} {vis} 单元格与视觉编号不符')
            verify_detail(frame, page, plan, matrix, selected, previous)
            state = (page['page'], tuple(tuple(v) for v in selected.values()) if matrix else action or None)
            if identity in seen and (not seq or seen[identity] != state):
                raise ValueError(f'{name} 重复画面，前次为 {seen[identity]}')
            seen[identity] = state
            if seq and not matrix:
                if frame['selected'] != ([action] if action else []):
                    raise ValueError(f'{name} 选中状态不符')
                raw = frame['raw']
                if set(raw) != {f"{page['page']}/{v}" for v in seq['cards']}:
                    raise ValueError(f'{name} 卡片读数缺项')
                actual = {k: _number(v) for k, v in raw.items()}
                if initial is None:
                    initial = actual
                if action == '' and actual != initial:
                    raise ValueError(f'清除后未恢复初始值 {initial}，实际 {actual}')
                steps.append(dict(step=step, actual=actual, note=name))
    if not i or len(frames) != i or doc['steps'] != steps:
        raise ValueError('截图数量、卡片原文与操作记录不符或没有可验收的页面')


def page_issues(doc, folder, pbix):
    try:
        evidence = doc['pageEvidence']
        if not isinstance(evidence['errors'], list) or not all(isinstance(e, str) for e in evidence['errors']):
            raise ValueError('页面诊断格式无效')
        if evidence['errors']:
            return evidence['errors']
        config = _validate_plan(evidence['plan'])
        pages = _inventory(pbix, config, [])
        if (any(p['status'] == '缺失' for p in pages) or
                [{**p, 'status': '已采集' if p['required'] else '跳过'} for p in pages] != evidence['pages']):
            raise ValueError('页面清单与最终 PBIX 不一致')
        check_frames(doc, folder)
    except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError, BadZipFile) as exc:
        return [f'页面证据待验 {exc}']
    return []


def capture_pages(pbix, out, *, plan=None, spec=None):
    pbix, out = pbix.resolve(), out.absolute()
    if pbix.suffix.lower() != '.pbix' or not pbix.is_file():
        raise ValueError('需要已存在的 PBIR 格式 PBIX')
    config = load_plan(plan)
    expected = [page_name(i, p) for i, p in enumerate(_load_spec(spec)[1]['pages'])] if spec else []
    digest = digest_file(pbix)
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve()
    evidence = dict(plan=config, pages=[], frames=[], errors=[])
    doc = dict(source=os.path.relpath(pbix, out) if pbix.anchor == out.anchor else str(pbix),
               pbixSha256=digest, steps=[], pageEvidence=evidence)
    errors = evidence['errors']
    try:
        pages = evidence['pages'] = _inventory(pbix, config, expected)
        if missing := [p['page'] for p in pages if p['status'] == '缺失']:
            raise ValueError(f'缺失页面 {missing}')
        if (config.get('sequence') or config.get('matrix', {})).get('page') in [p['page'] for p in pages if not p['required']]:
            raise ValueError('操作目标是隐藏页，请显式指定 includeHidden')
        with desktop_copy(pbix, digest) as driver:
            try:
                tabs = driver.pages()
            finally:
                retries = getattr(driver, 'startup_retries', None)
                if isinstance(retries, list) and retries:
                    evidence['startupRetries'] = retries
            _tabs(pages, tabs)
            for page, tab in zip(pages, tabs):
                if not page['required']:
                    continue
                seq = config.get('sequence') or config.get('matrix')
                try:
                    _capture_page(driver, page, tab, seq if seq and seq['page'] == page['page'] else None, doc, out)
                except Exception as exc:  # 保存驱动诊断，后续页面不沿用未知的选择状态。
                    page['status'] = '失败'
                    raise ValueError(f'{page["page"]} {type(exc).__name__} {exc}') from exc
        check_frames(doc, out)
    except Exception as exc:
        errors.append(f'{type(exc).__name__} {exc}')
    if not pbix.is_file() or digest_file(pbix) != digest:
        errors.append('原文件指纹变化，作废全部页面证据')
    with (out / 'observations.json').open('x', encoding='utf-8') as stream:
        json.dump(doc, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return doc
