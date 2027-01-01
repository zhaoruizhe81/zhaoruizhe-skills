"""Review a scene snapshot and annotate its offline SVG without changing the drawing."""

from __future__ import annotations

from collections import defaultdict
from itertools import chain, combinations, pairwise
import math
from xml.etree import ElementTree as ET

from .evidence_io import fingerprint
from .svg import render
from .svg_geometry import GRID, STROKE, add, bounds, line, point, text_width


REGION_COLORS = ('#266679', '#59529a', '#376752', '#8b586d')
KEEPOUT_COLOR = '#156983'
VERIFIED_COLOR = '#b12240'
SUGGESTION_COLOR = '#90500f'
DIRECTIONS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}
RULE_LABELS = {
    'wire-body': '穿过器件',
    'text-overlap': '文字遮挡',
    'region-outside': '超出分区',
    'region-intrusion': '分区交叠',
    'instrument-clearance': '仪表区被占用',
    'orientation': '器件方向',
}


def _object(value, fields, where):
    if not isinstance(value, dict) or value.keys() - fields:
        raise ValueError(f'{where}: 字段无效，允许 {", ".join(sorted(fields))}')
    return value


def _array(value, where):
    if not isinstance(value, list):
        raise ValueError(f'{where}: 需要数组')
    return value


def _names(value, where):
    rows = _array(value, where)
    if any(not isinstance(item, str) or not item.strip() for item in rows) or len(set(rows)) != len(rows):
        raise ValueError(f'{where}: 需要不重复的非空字符串')
    return set(rows)


def _box(raw, where):
    if (not isinstance(raw, (list, tuple)) or len(raw) != 4
            or any(type(x) not in (int, float) or not math.isfinite(x * GRID) for x in raw)
            or not (raw[0] < raw[2] and raw[1] < raw[3])):
        raise ValueError(f'{where}: 需要 [xmin, ymin, xmax, ymax]，宽高均为正')
    return bounds([point(raw[:2], where), point(raw[2:], where)])


def _rows(config, key, fields):
    seen = set()
    for index, row in enumerate(_array(config.get(key, []), f'/{key}')):
        where = f'/{key}/{index}'
        _object(row, fields | {'id'}, where)
        name = row.get('id')
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f'{where}/id: 需要唯一的非空 ID')
        seen.add(name)
        yield name, row, where


def _select(row, key, available, where):
    selectors = _names(row.get(key, []), f'{where}/{key}')
    unknown = selectors - available
    if unknown:
        raise ValueError(f'{where}/{key}: 快照中没有 {", ".join(sorted(unknown))}')
    return selectors


def _label(row, name, where):
    label = row.get('label', name)
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f'{where}/label: 需要非空文字')
    return label


def _grow(box, by):
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def _envelope(boxes, pad=0):
    return bounds([corner for box in boxes for corner in (box[:2], box[2:])], pad)


def _intersection(a, b):
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    if left < right and top < bottom:
        return left, top, right, bottom
    return None


def _contains(outer, inner):
    return all(x <= y for x, y in zip(outer[:2], inner[:2])) and all(
        x >= y for x, y in zip(outer[2:], inner[2:]))


def _clip(a, b, box):
    """A positive length of an orthogonal segment through the strict interior."""
    x0, y0, x1, y1 = box
    if a[1] == b[1] and y0 < a[1] < y1:
        lo, hi = max(x0, min(a[0], b[0])), min(x1, max(a[0], b[0]))
        if lo < hi:
            return (lo, a[1]), (hi, a[1])
    elif a[0] == b[0] and x0 < a[0] < x1:
        lo, hi = max(y0, min(a[1], b[1])), min(y1, max(a[1], b[1]))
        if lo < hi:
            return (a[0], lo), (a[0], hi)
    return None


def _finding(rule, target, message, *, boxes=(), segments=(), **evidence):
    return dict(rule=rule, target=target, message=message, boxes=list(boxes),
                segments=list(segments), evidence=evidence)


def _wires(scene):
    for i, route in enumerate(scene['routes']):
        owners = {pin.split('.', 1)[0] for pin in route.get('pins', ())}
        for j, values in enumerate(route['polylines']):
            points = [point(p, f'/routes/{i}/polylines/{j}') for p in values]
            pieces = [(a, b) for a, b in pairwise(points) if a != b]
            if pieces:
                yield i, j, route['net'], owners, pieces


def _wire_findings(wires, bodies, components):
    for i, j, net, owners, pieces in wires:
        for ref, body in bodies.items():
            if ref in owners or components[ref]['kind'] == 'terminal':
                continue
            spans = [span for a, b in pieces if (span := _clip(a, b, body))]
            if spans:
                yield _finding('wire-body', ref, f'导线中心线进入其他器件 {ref} 的快照包围盒。',
                               segments=spans, boxes=[body], ref=ref, net=net, route=i, polyline=j)


def _obstacles(scene, bodies, wires):
    for ref, box in bodies.items():
        comp = scene['components'][ref]
        yield box, dict(kind='body', ref=ref)
        for name, pin in sorted(comp['pins'].items()):
            if not pin['hidden']:
                endpoint = f'{ref}.{name}'
                box = bounds([point(pin[k], endpoint) for k in ('root', 'tip')], STROKE / 2)
                yield box, dict(kind='pin', ref=ref, pin=name, net=pin['net'])
    for i, j, net, _, pieces in wires:
        for a, b in pieces:
            yield bounds((a, b), STROKE / 2), dict(kind='wire', net=net, route=i, polyline=j)
    for i, route in enumerate(scene['routes']):
        for raw in route['junctions']:
            xy = point(raw, f'/routes/{i}/junctions')
            yield bounds([xy], 4.6), dict(kind='junction', net=route['net'], route=i)


def _text_findings(labels, obstacles):
    prior = []
    for label in labels:
        ref, text, role = (label[k] for k in ('ref', 'text', 'role'))
        hits = []
        for box, item in chain(obstacles, prior):
            if item['kind'] == 'body' and item['ref'] == label['inside']:
                continue
            overlap = _intersection(box, label['box'])
            if overlap:
                hits.append(dict(item, box=overlap))
        if hits:
            yield _finding('text-overlap', f'{ref} · {text}', f'文字 {ref}「{text}」的估算字框与图面重叠。',
                           boxes=[label['box']], ref=ref, text=text, role=role, overlaps=hits)
        prior.append((label['box'], dict(kind='text', ref=ref, text=text, role=role)))


def _regions(config, components, footprints):
    by_module = defaultdict(set)
    for ref, comp in components.items():
        if comp.get('module'):
            by_module[comp['module']].add(ref)
    result, claimed, configured_ids = [], set(), set()
    for name, row, where in _rows(config, 'regions', {'label', 'modules', 'refs', 'box'}):
        selected = _select(row, 'refs', components.keys(), where)
        for module in _select(row, 'modules', by_module.keys(), where):
            selected.update(by_module[module])
        if not selected or selected & claimed:
            raise ValueError(f'{where}: 需要选中器件，每个位号只归属一个分区')
        label = _label(row, name, where)
        box = (_box(row['box'], f'{where}/box') if 'box' in row
               else _envelope([footprints[ref] for ref in selected], 14))
        result.append(dict(id=name, label=label, source='config', refs=sorted(selected), box=box))
        claimed.update(selected)
        configured_ids.add(name)
    if config.get('inferRegions', True):
        for module, refs in sorted(by_module.items()):
            remaining = sorted(refs - claimed)
            if sum(components[ref]['kind'] != 'terminal' for ref in remaining) >= 2:
                name = f'module:{module}'
                if name in configured_ids:
                    raise ValueError(f'/regions: 分区 ID {name} 与自动分区重复')
                box = _envelope([footprints[ref] for ref in remaining], 14)
                result.append(dict(id=name, label=module, source='module', refs=remaining, box=box))
    return result


def _region_findings(regions, components, bodies):
    for region in regions:
        name, box = region['id'], region['box']
        for ref in region['refs']:
            if not _contains(box, bodies[ref]):
                yield _finding('region-outside', ref, f'{ref} 的包围盒超出分区「{region["label"]}」。',
                               boxes=[bodies[ref]], ref=ref, region=name)
    for a, b in combinations(regions, 2):
        shared = _intersection(a['box'], b['box'])
        if not shared:
            continue
        refs = [ref for ref in (*a['refs'], *b['refs']) if components[ref]['kind'] != 'terminal'
                and _intersection(shared, bodies[ref])]
        if refs:
            yield _finding('region-intrusion', f'{a["label"]} / {b["label"]}', '分区的交叠面积内有器件。',
                           boxes=[shared], regions=[a['id'], b['id']], refs=refs)


def _keepouts(config, scene, obstacles, labels):
    components = scene['components']
    nets = {r['net'] for r in scene['routes']}
    for name, row, where in _rows(config, 'instrumentKeepouts', {'label', 'box', 'allowRefs', 'allowNets'}):
        box = _box(row.get('box'), f'{where}/box')
        refs = _select(row, 'allowRefs', components.keys(), where)
        allowed_nets = _select(row, 'allowNets', nets, where)
        hits = []
        for occupied, item in obstacles:
            if item.get('ref') in refs or (item['kind'] in ('wire', 'junction') and item['net'] in allowed_nets):
                continue
            if overlap := _intersection(box, occupied):
                hits.append(dict(item, box=overlap))
        for label in labels:
            if label['ref'] not in refs and (overlap := _intersection(box, label['box'])):
                hits.append(dict(kind='text', ref=label['ref'], text=label['text'], box=overlap))
        yield dict(id=name, label=_label(row, name, where), box=box, allowRefs=sorted(refs),
                   allowNets=sorted(allowed_nets), occupied=hits)


def _orientations(config, components, bodies):
    devices = {comp['device'] for comp in components.values()}
    for name, row, where in _rows(config, 'orientations', {'refs', 'devices', 'rotation', 'pin', 'direction'}):
        refs = _select(row, 'refs', components.keys(), where)
        chosen = _select(row, 'devices', devices, where)
        refs.update(ref for ref, comp in components.items() if comp['device'] in chosen)
        if not refs:
            raise ValueError(f'{where}: 需要用 refs 或 devices 选中器件')
        raw = row.get('rotation')
        if 'rotation' in row:
            if type(raw) is not int or raw not in (0, 90, 180, 270) or {'pin', 'direction'} & row.keys():
                raise ValueError(f'{where}: rotation 需要 0、90、180 或 270，与 pin/direction 二选一')
        else:
            raw, pin = row.get('direction'), row.get('pin')
            if not isinstance(raw, str) or raw not in DIRECTIONS or not isinstance(pin, str) or not pin:
                raise ValueError(f'{where}: 需要 pin 与 left、right、up 或 down')
        for ref in sorted(refs):
            comp = components[ref]
            evidence = dict(ref=ref, preference=name, preferred=raw)
            if 'rotation' in row:
                actual = comp['rotation']
                detail = f'旋转角度建议为 {raw}°，当前为 {actual}°。'
            else:
                data = comp['pins'].get(pin)
                if not data or data['hidden']:
                    raise ValueError(f'{where}/pin: {ref}.{pin} 缺失或不可见')
                a, b = (point(data[k], f'{ref}.{pin}') for k in ('root', 'tip'))
                vector = tuple((q > p) - (q < p) for p, q in zip(a, b))
                actual = next((direction for direction, delta in DIRECTIONS.items() if delta == vector), None)
                evidence['pin'] = pin
                detail = f'{pin} 引脚建议朝 {raw}，当前为 {actual or "未定义"}。'
            if actual != raw:
                yield _finding('orientation', ref, f'{ref} {detail}', boxes=[bodies[ref]], actual=actual, **evidence)


def review(scene: dict, config: dict | None = None) -> tuple[str, str, dict]:
    """Return the clean SVG, annotated SVG and a deterministic review report."""
    config = {} if config is None else config
    _object(config, {'schemaVersion', 'inferRegions', 'regions', 'instrumentKeepouts', 'orientations'}, '/')
    if config and (type(config.get('schemaVersion')) is not int or config['schemaVersion'] != 1):
        raise ValueError('/schemaVersion: 需要版本 1')
    if type(config.get('inferRegions', True)) is not bool:
        raise ValueError('/inferRegions: 需要布尔值')

    labels = []
    clean, render_report = render(scene, layout_labels=labels)
    components = scene['components']
    bodies = {ref: bounds([point(comp['bbox'][:2], ref), point(comp['bbox'][2:], ref)])
              for ref, comp in sorted(components.items())}
    wires = list(_wires(scene))
    obstacles = list(_obstacles(scene, bodies, wires))
    footprint_boxes = defaultdict(list)
    for box, item in obstacles:
        if item['kind'] in ('body', 'pin'):
            footprint_boxes[item['ref']].append(box)
    for label in labels:
        footprint_boxes[label['ref']].append(label['box'])
    footprints = {ref: _envelope(boxes) for ref, boxes in footprint_boxes.items()}
    regions = _regions(config, components, footprints)
    keepouts = list(_keepouts(config, scene, obstacles, labels))
    verified = list(_wire_findings(wires, bodies, components))
    suggestions = [*_text_findings(labels, obstacles), *_region_findings(regions, components, bodies)]
    for zone in keepouts:
        if zone['occupied']:
            suggestions.append(_finding('instrument-clearance', zone['label'], '仪表预留区内已有图面元素。',
                                        boxes=[hit['box'] for hit in zone['occupied']], zone=zone['id'],
                                        hits=len(zone['occupied'])))
    suggestions.extend(_orientations(config, components, bodies))
    for prefix, group in (('V', verified), ('S', suggestions)):
        for i, finding in enumerate(group, 1):
            finding['id'] = f'{prefix}{i}'

    report = dict(schemaVersion=1, kind='layout-review', name=scene['name'], designId=scene.get('designId'),
                  sceneDigest=scene.get('digest'), configDigest=fingerprint(config),
                  coordinates=dict(units='svg-px', perGrid=GRID, yAxis='down', boxOrder='left top right bottom'),
                  status='fail' if verified else 'pass', verified=verified, suggestions=suggestions,
                  regions=regions, instrumentKeepouts=keepouts, render=render_report)
    return clean, _marked_svg(clean, report), report


def _rect(group, box, **style):
    x, y, right, bottom = box
    return add(group, 'rect', x=x, y=y, width=right-x, height=bottom-y, **style)


def _text(group, x, y, value, size, *, color='#233c50', bold=False, width=290):
    if text_width(value, size) > width:
        while text_width(value + '…', size) > width:
            value = value[:-1]
        value += '…'
    add(group, 'text', x=x, y=y, font_size=size, fill=color, font_weight=700 if bold else 400).text = value


def _zones(svg, zones):
    layer = ET.Element('g', id='layout-zones', attrib={'stroke-width': '1.8'})
    for key, item, color in zones:
        box = item['box']
        keepout = 'occupied' in item
        group = add(layer, 'g', id=key)
        add(group, 'title').text = item['label']
        _rect(group, box, rx=6, fill=color, fill_opacity=.045, stroke=color,
              stroke_opacity=.7, stroke_dasharray='5 5' if keepout else '12 5')
    svg.insert(2, layer)


def _findings(svg, report):
    layer = add(svg, 'g', id='layout-findings', fill='none')
    for key, color in (('verified', VERIFIED_COLOR), ('suggestions', SUGGESTION_COLOR)):
        for item in report[key]:
            group = add(layer, 'g', id=item['id'], stroke=color, data_rule=item['rule'])
            add(group, 'title').text = f'{item["id"]} · {item["message"]}'
            for box in item['boxes']:
                _rect(group, _grow(box, 2), rx=3, stroke_dasharray='7 5' if key == 'suggestions' else 'none',
                      stroke_width=1.8, fill=color, fill_opacity=.055)
            for a, b in item['segments']:
                line(group, a, b, stroke_width=5)


def _legend(svg, report, zones, x, y):
    panel = add(svg, 'g', id='layout-legend')
    card = add(panel, 'rect', x=x, y=y, width=336, rx=13, fill='#f5f8fa', stroke='#cfdae1')
    left = x + 20
    _text(panel, left, y + 34, '版面复核', 23, bold=True)
    _text(panel, left, y + 58, report['name'], 14, color='#486272')
    for col, (key, title, color) in enumerate((('verified', '已证实', VERIFIED_COLOR),
                                               ('suggestions', '建议', SUGGESTION_COLOR))):
        cx = left + col * 152
        _rect(panel, (cx, y + 76, cx + 144, y + 137), rx=7, fill='white', stroke='#dbe4e9')
        _text(panel, cx + 12, y + 103, str(len(report[key])), 24, color=color, bold=True)
        _text(panel, cx + 12, y + 123, title, 13)
    cursor = y + 166
    if zones:
        _text(panel, left, cursor, '功能分区与仪表预留', 14, bold=True)
        cursor += 22
        for key, item, color in zones[:8]:
            link = add(panel, 'a', href=f'#{key}')
            line(link, (left, cursor - 4), (left + 19, cursor - 4), stroke=color, stroke_width=2.5,
                 stroke_dasharray='4 3' if 'occupied' in item else 'none')
            _text(link, left + 29, cursor, item['label'], 14, width=267)
            cursor += 21
        if len(zones) > 8:
            _text(panel, left, cursor, f'另有 {len(zones) - 8} 处，见 JSON 报告', 13, color='#486272')
            cursor += 21
        cursor += 12
    findings = report['verified'] + report['suggestions']
    if findings:
        _text(panel, left, cursor, '复核项', 14, bold=True)
        cursor += 23
        for item in findings[:8]:
            issue = item['id']
            color = VERIFIED_COLOR if issue.startswith('V') else SUGGESTION_COLOR
            link = add(panel, 'a', href=f'#{issue}')
            _text(link, left, cursor, issue, 13, color=color, bold=True, width=40)
            _text(link, left + 45, cursor, RULE_LABELS[item['rule']], 14, bold=True, width=251)
            _text(link, left + 45, cursor + 17, item['target'], 13, width=251)
            cursor += 40
        if len(findings) > 8:
            _text(panel, left, cursor, f'另有 {len(findings) - 8} 项，见 JSON 报告', 13, color='#486272')
            cursor += 21
    card.set('height', str(cursor - y + 7))
    return cursor + 7


def _marked_svg(clean, report):
    svg = ET.fromstring(clean)
    for node in svg.iter():
        node.tag = node.tag.split('}', 1)[-1]
    svg.set('xmlns', 'http://www.w3.org/2000/svg')
    add(svg, 'style').text = (
        '#layout-findings > g:target rect { stroke-width: 5px; fill-opacity: .15; } '
        '#layout-zones > g:target rect { stroke-width: 5px; fill-opacity: .1; } '
        '#layout-legend a:hover text { text-decoration: underline; }'
    )
    zones = [(f'region-{i+1}', item, REGION_COLORS[i % len(REGION_COLORS)])
             for i, item in enumerate(report['regions'])]
    zones.extend((f'keepout-{i+1}', item, SUGGESTION_COLOR if item['occupied'] else KEEPOUT_COLOR)
                 for i, item in enumerate(report['instrumentKeepouts']))
    _zones(svg, zones)
    _findings(svg, report)
    x, y, w, h = report['render']['viewBox']
    drawing = (x, y, x + w, y + h)
    distant = [item['box'] for _, item, _ in zones if not _contains(drawing, item['box'])]
    left, top, right, bottom = _envelope([drawing, *[_grow(box, 16) for box in distant]])
    legend_x = right + 18
    legend_bottom = _legend(svg, report, zones, legend_x, top + 16)
    width, height = math.ceil(legend_x + 352 - left), math.ceil(max(legend_bottom + 16, bottom) - top)
    svg.attrib.update(viewBox=f'{left} {top} {width} {height}', width=str(width), height=str(height))
    svg[0].attrib.update(x=str(left), y=str(top), width=str(width), height=str(height))
    ET.indent(svg)
    return ET.tostring(svg, encoding='unicode') + '\n'
