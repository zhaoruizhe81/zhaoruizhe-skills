"""依据布线后的世界坐标绘制静态原理图。符号自绘，导线和端口取自场景。"""

from __future__ import annotations

from dataclasses import dataclass
import math
from xml.etree import ElementTree as ET

from .svg_geometry import INK, STROKE, Point, Sheet, add, bounds, fmt, line, point, text_width, wires


VALUE = '#354f6b'
POWER = '#a13827'
GREEN = '#00734c'
TERMINALS = ('POWER', 'GROUND')
LEDS = {'LED-GREEN': GREEN, 'LED-RED': '#bd233e'}
PASSIVES = ('RES', 'PULLUP', 'CAP', 'CRYSTAL', 'BUTTON', *LEDS)
BLOCKS = ('AT89C51', 'STM32F103C8', 'BLUEPILL', '74LS160', '74LS10', '7SEG-BCD', '7SEG-COM-ANODE', '7SEG-MPX2-CC')
BLOCKS += tuple('STM32F401'+package+size for package in 'CRV' for size in 'BCDE')


@dataclass
class Pin:
    name: str
    number: str
    net: str
    root: Point
    tip: Point

    def outward(self):
        x, y = self.root
        tx, ty = self.tip
        return (tx > x) - (tx < x), (ty > y) - (ty < y)


def _transform(group, xy, dx, dy):
    # 局部 x 轴由实际引脚决定，已变换的坐标不再套用元件 rotation。
    matrix = ' '.join(map(fmt, (dx, dy, -dy, dx, *xy)))
    return add(group, 'g', transform=f'matrix({matrix})')


def _terminal(group, device, pin):
    dx, dy = pin.outward()
    symbol = _transform(group, pin.root, -dx, -dy)
    if device == 'POWER':
        add(symbol, 'polygon', points='0,-10 19,0 0,10', stroke=POWER)
    else:
        for x, half in ((0, 18), (8, 11), (16, 4)):
            line(symbol, (x, -half), (x, half))


def _diode(symbol, half, color):
    fill = '#ecfaf4' if color == GREEN else '#fff0f2'
    add(symbol, 'circle', cx=0, cy=0, r=19, stroke=color, fill=fill, stroke_width=1.6)
    line(symbol, (-half, 0), (-10, 0))
    line(symbol, (10, 0), (half, 0))
    add(symbol, 'polygon', points='-10,-12 10,0 -10,12', fill=color, stroke=color)
    line(symbol, (10, -12), (10, 12), stroke_width=3, data_role='cathode')
    for x in (-9, 5):
        line(symbol, (x, -21), (x - 11, -37), stroke=color)
        add(symbol, 'polygon', points=f'{x-12},-39 {x-4},-34 {x-11},-29',
            stroke='none', fill=color)


def _passive(sheet, group, device, box, pins):
    a, b = (pins['A'], pins['K']) if device in LEDS else pins.values()
    x, y = a.root
    dx, dy = b.root[0] - x, b.root[1] - y
    length = math.hypot(dx, dy)
    if not length or (dx and dy):
        raise ValueError(f"{group.get('data-ref')} 两个引脚根部重合或不在同一轴上")
    cx, cy = x + dx / 2, y + dy / 2
    if device == 'BUTTON':
        # 键帽在不对称包围盒的宽侧，左右镜像不应把键帽移到下方。
        if dx:
            dx = length if cy - box[1] >= box[3] - cy else -length
        else:
            dy = length if box[2] - cx >= cx - box[0] else -length
    ux, uy = dx / length, dy / length
    symbol = _transform(group, (cx, cy), ux, uy)
    half = length / 2
    if device in ('RES', 'PULLUP'):
        add(symbol, 'rect', x=-half, y=-8, width=length, height=16, fill='white')
    elif device == 'BUTTON':
        for side in (-1, 1):
            add(symbol, 'circle', cx=side * half, cy=0, r=5, fill='white')
        line(symbol, (-half, -14), (half, -14), stroke_width=3)
        add(symbol, 'path', d='M-14 -14 V-24 H14 V-14')
    elif device in LEDS:
        _diode(symbol, half, LEDS[device])
        sheet.reserve(bounds([(cx + ux * a - uy * b, cy + uy * a + ux * b)
                              for a in (-21, 5) for b in (-39, -21)], 1))
    else:
        gap, height = (5.5, 17) if device == 'CAP' else (half, 27)
        for side in (-1, 1):
            edge = side * gap
            if device == 'CAP':
                line(symbol, (side * half, 0), (edge, 0))
            line(symbol, (edge, -height), (edge, height), stroke_width=3.2)
        if device == 'CRYSTAL':
            add(symbol, 'rect', x=-half / 2, y=-19, width=half, height=38, fill='#ecf3f8')


def _symbol(sheet, group, device, box, pins):
    ref = group.get('data-ref')
    for pin in pins.values():
        color = POWER if device == 'POWER' else INK
        line(group, pin.root, pin.tip, stroke=color, stroke_width=STROKE,
             data_pin=f'{ref}.{pin.name}', data_number=pin.number, data_net=pin.net)
    if device in TERMINALS and len(pins) == 1:
        _terminal(group, device, next(iter(pins.values())))
    elif (device in PASSIVES and len(pins) == 2
          and (device not in LEDS or pins.keys() == {'A', 'K'})):
        _passive(sheet, group, device, box, pins)
    else:
        x, y, right, bottom = box
        rect = add(group, 'rect', x=x, y=y, width=right - x, height=bottom - y, fill='#f1f6fa')
        if device == 'CLOCK' and len(pins) == 1:
            cx, cy = (x + right) / 2, (y + bottom) / 2
            w, h = (right - x) * .17, (bottom - y) * .2
            add(group, 'path', d=f'M{cx-2*w} {cy+h} h{w} v{-2*h} h{2*w} v{2*h} h{w}',
                fill='none', stroke_width=3)
        elif device in ('7SEG-COM-ANODE', '7SEG-MPX2-CC'):
            # Unlit segments indicate the package layout, never a sampled reading.
            dual = device == '7SEG-MPX2-CC'
            center = (x+right)/2 if dual else (x+right)/2+8
            size = min((right-x)/(32 if dual else 21), (bottom-y)/31)
            for offset in ((-7, 7) if dual else (0,)):
                digit = add(group, 'g', transform=f'translate({center+offset*size} {(y+bottom)/2-7}) scale({size})',
                            fill='#c8d6e0', stroke='none')
                for top in (-9, -.75, 7.5):
                    add(digit, 'rect', x=-3.2, y=top, width=6.4, height=1.5, rx=.5)
                for left in (-5, 3.5):
                    for top in (-7.4, .8):
                        add(digit, 'rect', x=left, y=top, width=1.5, height=6.6, rx=.5)
                if dual:
                    add(digit, 'circle', cx=6.4, cy=8.2, r=.75)
        elif device in ('BUZZER', 'SOUNDER') and len(pins) == 2:
            cx, cy = (x + right) / 2, (y + bottom) / 2
            size = min(right-x, bottom-y) / 2
            add(group, 'path', d='M-7 -3 H-4 L1 -7 V7 L-4 3 H-7 Z M3 -4 Q7 0 3 4 M5 -6 Q11 0 5 6',
                transform=f'translate({cx} {cy}) scale({size/10})', fill='none', stroke_width=1.25)
        elif device not in BLOCKS:
            rect.attrib.update({'stroke': POWER, 'stroke-dasharray': '7 5', 'fill': '#fff5ed'})
            group.set('data-symbol', 'unknown')
            sheet.report['unknownSymbols'].append({'ref': ref, 'device': device})
            sheet.report['warnings'].append(f'{ref} 缺少符号或必要引脚 {device}')


def _pin_labels(sheet, group, pins):
    ref = group.get('data-ref')
    for pin in pins.values():
        x, y = pin.root
        dx, dy = pin.outward()
        vertical = bool(dy)
        pitch = min([20] + [math.dist(pin.root, p.root) for p in pins.values()
                            if p is not pin and p.outward() == (dx, dy)])
        size = min(16.5, max(8, (pitch - 1.5) / 1.08))
        label = pin.name.replace('$', '')
        advance = .62 * size
        offset = len(label) * advance / 2 + 9
        center = (x - dx * offset, y - dy * offset)
        sheet.text(group, label, size, [center], role='pin-name', inside=ref,
                   mono=True, vertical=vertical)
        # Proteus 的 $...$ 标记低有效。保留完整可检索文本，只在对应后缀上画横线。
        if pin.name.count('$') == 2:
            start, active, _ = pin.name.split('$')
            lo = (len(start) - len(label) / 2) * advance
            hi = lo + len(active) * advance
            a, b = center
            if vertical:
                line(group, (a - size * .52, b - lo), (a - size * .52, b - hi), stroke_width=1.2)
            else:
                line(group, (a + lo, b - size * .52), (a + hi, b - size * .52), stroke_width=1.2)
        if pin.number:
            mx, my = (x + pin.tip[0]) / 2, (y + pin.tip[1]) / 2
            positions = [(mx - d, my) if vertical else (mx, my - d)
                         for d in (pitch / 2, -pitch / 2)]
            sheet.text(group, pin.number, min(size * .79, 13), positions,
                       role='pin-number', color=VALUE, mono=True, vertical=vertical)


def _positions(box, width, size, sides, preferred=None):
    if preferred is not None:
        yield preferred
    left, top, right, bottom = box
    cx, cy = (left + right) / 2, (top + bottom) / 2
    for space in (5, 13, 26, 43, 66):
        for side in sides:
            for shift in (0, -.5, .5, -1, 1, -2, 2):
                if side in 'TB':
                    y = top - size / 2 - space if side == 'T' else bottom + size / 2 + space
                    yield cx + shift * size, y
                else:
                    x = left - width / 2 - space if side == 'L' else right + width / 2 + space
                    yield x, cy + shift * size


def _labels(sheet, group, comp, box, pins):
    device, ref = comp['device'], group.get('data-ref')
    props = comp['properties']
    value = str(props.get('VALUE') or props.get('FREQ') or '')
    unknown = group.get('data-symbol') == 'unknown'
    if device in TERMINALS and not unknown:
        if device == 'POWER':
            pin = next(iter(pins.values()))
            label = props.get('LABEL') or value or pin.net or 'VCC'
            if label == 'VDD':
                label = '3V3'
            sheet.text(group, label, 16, _positions(box, len(label) * 13, 16, 'TLRB'),
                       role='supply', color=POWER, bold=True)
        return
    if device in BLOCKS or device == 'PULLUP':
        value = device
    elif device == 'CLOCK' and not unknown:
        value = props.get('CLOCK', 'CLOCK')
    elif unknown:
        value = f'? {device}' + (f'  {value}' if value else '')
    elif device == 'RES' and value and value[-1] in '0123456789kKM':
        value += ' Ω' if value[-1].isdigit() else 'Ω'
    vertical = len(pins) == 2 and len({p.root[0] for p in pins.values()}) == 1
    if device in LEDS and not unknown:
        for pin in pins.values():
            x, y = ((a + b) / 2 for a, b in zip(pin.root, pin.tip))
            dx, dy = pin.outward()
            x, y = x + 4 * dx, y + 4 * dy
            offsets = (-16, 16, -32, 32)
            positions = [(x + d, y) if vertical else (x, y + d) for d in offsets]
            sheet.text(group, pin.name, 14, positions, role='polarity', color=LEDS[device], bold=True)
    sides = 'RLBT' if vertical else 'TBLR'
    size = 21 if device not in LEDS else 19
    ref_pos = value_pos = None
    if device == 'CAP' and value and not vertical:
        # 晶振两侧的电容常紧邻走线。将位号与数值排成一行，优先占用空旷的一侧。
        cx = (box[0] + box[2]) / 2
        w1, w2 = text_width(ref, size), text_width(value, 18)
        half = (w1 + w2 + 10) / 2
        candidates = ((cx + offset, y) for offset in (0, -10, 10, -20, 20)
                      for y in (box[1] - 16, box[3] + 16))
        for x, y in candidates:
            if sheet.free((x - half - 1, y - 12, x + half + 1, y + 12)):
                ref_pos = x - w2 / 2 - 5, y
                value_pos = x + w1 / 2 + 5, y
                break
    sheet.text(group, ref, size, _positions(box, text_width(ref, size), size, sides, ref_pos),
               role='ref', bold=True)
    if value:
        size = 20 if device == 'AT89C51' else 18
        positions = _positions(box, text_width(value, size), size, 'RLTB' if vertical else 'BTLR', value_pos)
        sheet.text(group, value, size, positions, role='value', color=POWER if unknown else VALUE)


def _annotations(svg, issues, endpoints, report):
    colors = {'error': '#c21e37', 'warning': '#b75402', 'untested': '#7348a1', 'info': '#1864b2'}
    overlay = add(svg, 'g', id='erc', fill='none')
    by_pin = {}
    for issue in issues:
        if issue['severity'] not in colors:
            raise ValueError(f"未知 ERC 严重性 {issue['severity']}")
        for ep in issue['pins']:
            by_pin.setdefault(ep, []).append(issue)
    for ep, hits in sorted(by_pin.items()):
        if ep not in endpoints:
            report['unplacedIssues'].append(ep)
            continue
        x, y = endpoints[ep]
        severity = next(s for s in colors if any(i['severity'] == s for i in hits))
        marker = add(overlay, 'g', data_endpoint=ep, data_severity=severity)
        add(marker, 'title').text = '\n'.join(f"{ep} · {i['rule']} · {i['message']}" for i in hits)
        add(marker, 'circle', cx=x, cy=y, r=7, stroke='white', stroke_width=5)
        add(marker, 'circle', cx=x, cy=y, r=7, stroke=colors[severity], stroke_width=3.5)
    report['markers'] = len(overlay)
    ET.indent(overlay)
    overlay.tail = '\n'


class _LayoutSheet(Sheet):
    def __init__(self, report, labels):
        super().__init__(report)
        self.layout_labels = labels

    def text(self, group, value, size, positions, **options):
        text = super().text(group, value, size, positions, **options)
        box, _ = self.boxes[-1]
        self.layout_labels.append(dict(ref=group.get('data-ref'), text=value, role=options['role'],
                                       inside=options.get('inside'), box=box))
        return text


def render(scene: dict, issues: list | None = None, *, layout_labels: list | None = None) -> tuple[str, dict]:
    """返回可独立打开的 SVG 与几何报告。调用方在传入 issues 前核对报告的 designId。"""
    report = dict(warnings=[], unknownSymbols=[], unplacedIssues=[], markers=0)
    sheet = Sheet(report) if layout_labels is None else _LayoutSheet(report, layout_labels)
    svg = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', attrib={
        'font-family': 'Arial, Helvetica, DejaVu Sans, sans-serif',
        'stroke-linejoin': 'round', 'stroke-linecap': 'round',
    })
    add(svg, 'title').text = scene['name']
    bodies = ET.Element('g', {'id': 'components', 'stroke': INK, 'stroke-width': '2.6', 'fill': 'none'})
    symbols, tips, endpoints = [], {}, {}
    terminals = 0
    for ref, comp in sorted(scene['components'].items()):
        device = comp['device']
        terminals += comp['kind'] == 'terminal'
        group = add(bodies, 'g', data_ref=ref, data_device=device)
        bbox = comp['bbox']
        box = bounds([point(bbox[:2], ref), point(bbox[2:], ref)])
        sheet.reserve(box, body=ref)
        pins = {}
        for name, data in sorted(comp['pins'].items()):
            if data['hidden']:
                continue
            ep = f'{ref}.{name}'
            root, tip = point(data['root'], ep), point(data['tip'], ep)
            if root[0] != tip[0] and root[1] != tip[1]:
                raise ValueError(f'{ep} 引脚非正交')
            pins[name] = Pin(name, data['number'], data['net'], root, tip)
            sheet.reserve(bounds([root, tip], STROKE / 2))
            endpoints[ep] = tip
            tips.setdefault(data['net'], []).append((ep, tip))
        _symbol(sheet, group, device, box, pins)
        symbols.append((group, comp, box, pins))

    wires(svg, sheet, scene['routes'], tips)
    svg.append(bodies)
    for group, comp, box, pins in symbols:
        if comp['device'] in BLOCKS:
            _pin_labels(sheet, group, pins)
    for args in symbols:
        _labels(sheet, *args)
    sheet.frame(svg)
    report.update(components=len(symbols) - terminals, terminals=terminals, visiblePins=len(endpoints))
    # 底图独立排版，移除诊断层后连 XML 空白也保持一致。
    ET.indent(svg)
    if issues:
        _annotations(svg, issues, endpoints, report)
    return ET.tostring(svg, encoding='unicode') + '\n', report
