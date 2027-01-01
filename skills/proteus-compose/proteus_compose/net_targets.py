"""Resolve targets against one complete extraction, without renaming physical rails."""

from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath
import re

from .validation import require

MARKERS = {'PR', 'PT', 'GT', 'IT', 'OT'}
PIN_TYPES = {'IO', 'BI', 'IP', 'OP', 'PP', 'PS', 'TS', 'OC', 'OE', 'NC'}
FIELD = re.compile(r'(?:[^",]|"(?:[^"]|"")*")*')


def sdf_name(text):
    name = text.strip().upper()
    if name.startswith('$II2C'):
        device, marker, suffix = name.partition('#')
        return ' '.join(device.split()) + marker + suffix.strip()
    return name


def sdf_fields(line):
    # SDF also quotes property values after KEY=, which csv.reader treats as plain text.
    data = []
    pos = 0
    while True:
        field = FIELD.match(line, pos)
        pos = field.end()
        data.append(field[0].strip())
        if pos == len(line):
            return data
        require(line[pos] == ',', f'invalid SDF field {line!r}')
        pos += 1


def sdf_unquote(text):
    return text[1:-1].replace('""', '"') if text.startswith('"') and text.endswith('"') else text


def _count(text):
    require(re.fullmatch(r'[0-9]+', text), f'invalid SDF count {text!r}')
    return int(text)


def parse_sdf(path):
    lines = Path(path).read_text(encoding='latin1').splitlines()
    require(lines and lines[0].startswith('ISIS SCHEMATIC DESCRIPTION FORMAT '), 'invalid SDF header')
    designs = [row.partition(':')[2].strip() for row in lines[:12] if row.startswith('Design:')]
    require(len(designs) == 1 and designs[0].lower().endswith('.pdsprj'), 'invalid SDF Design')
    sections = {}
    rows = None
    for line in lines[1:]:
        line = line.strip()
        if line.startswith('*'):
            label, sep, count = line.partition(',')
            rows = []
            if label in {'*PARTLIST', '*NETLIST'}:
                require(sep and label not in sections, f'invalid or duplicate {label}')
                sections[label] = (_count(count.strip()), rows)
        elif rows is not None and line:
            rows.append(sdf_fields(line))
    require({'*PARTLIST', '*NETLIST'} <= sections.keys(), 'SDF requires PARTLIST and NETLIST')
    part_count, rows = sections['*PARTLIST']
    require(part_count == len(rows), 'SDF PARTLIST count mismatch')
    parts = {}
    for row in rows:
        require(len(row) >= 3 and all(row[:2]), f'invalid SDF part {row}')
        ref, device = (sdf_name(sdf_unquote(x)) for x in row[:2])
        pairs = [col.partition('=') for col in row[3:] if '=' in col]
        properties = {key.strip().upper(): sdf_unquote(value.strip()) for key, _, value in pairs}
        require(ref not in parts and len(pairs) == len(properties), f'duplicate SDF part or property {ref}')
        parts[ref] = (device, properties)
    net_count, rows = sections['*NETLIST']
    nets = {}
    endpoints = []
    remaining = 0
    for index, row in enumerate(rows):
        if remaining:
            require(len(row) in (2, 3), f'invalid SDF endpoint {row}')
            ref, kind, *pin = (sdf_name(sdf_unquote(x)) for x in row)
            require(ref and (kind in MARKERS if not pin else pin[0] and kind in PIN_TYPES),
                    f'invalid SDF endpoint {row}')
            endpoints.append((ref, kind, pin[0] if pin else ''))
            remaining -= 1
            continue
        require(len(row) >= 2 and row[0], f'invalid SDF network {row}')
        name = sdf_unquote(row[0]).upper()
        remaining = _count(row[1])
        require(name not in nets and remaining and index + remaining < len(rows), f'invalid SDF network {row}')
        nets[name] = endpoints = []
    require(net_count == len(nets), 'SDF NETLIST count mismatch')
    return designs[0], parts, nets


class Targets:
    def __init__(self, extracted):
        require(extracted.get('complete') and extracted.get('nets'), '需要完整的工程网络回读')
        self.nets = {n['id']: n for n in extracted['nets']}
        self.names = defaultdict(set)
        self.pins = defaultdict(set)
        self.visible = defaultdict(list)
        bindings = extracted['power']['bindings']
        self.hidden_rails = {rail for label, rail in [('VDD', 'VCC/VDD'), ('GND', 'GND')]
                             if bindings.get(label) == rail}
        for net_id, net in self.nets.items():
            self.names[net_id.casefold()].add(net_id)
            if net['rail']:
                for name in (net['rail'], '@RAIL.' + net['rail']):
                    self.names[name.casefold()].add(net_id)
        for row in extracted['components'] + extracted['generators'] + extracted['terminals']:
            for pin in row['pins']:
                ep = row['ref'], pin['name']
                names = ['.'.join(ep)]
                if row['kind'] == 'terminal':
                    names.append(row['ref'])
                if pin['role'] == 'visible':
                    self.visible[pin['net']].append(ep)
                for name in names:
                    self.names[name.casefold()].add(pin['net'])
                    if pin['role'] == 'visible':
                        self.pins[name.casefold()].add(ep)

    def net(self, text):
        require(isinstance(text, str) and text.strip(), '网络目标须为非空字符串')
        ids = self.names.get(text.strip().casefold())
        require(ids, f'工程中不存在目标 {text!r}')
        require(len(ids) == 1, f'网络目标有歧义 {text!r}')
        return self.nets[next(iter(ids))]

    def endpoint(self, text):
        net = self.net(text)
        exact = self.pins.get(text.strip().casefold())
        if exact:
            require(len(exact) == 1, f'引脚有歧义 {text!r}')
            return next(iter(exact))
        candidates = self.visible[net['id']]
        if not candidates and net['rail'] in self.hidden_rails:
            return '@RAIL', net['rail']
        require(candidates, f'{text!r} 所在网络 {net["id"]} 无可见引脚或端子')
        return candidates[0]


def check_sdf(path, design, extracted):
    title, parts, nets = parse_sdf(path)
    require(PureWindowsPath(title).name.casefold() == str(design).casefold(),
            f'SDF Design 不符 {title!r} / {design!r}')
    require(extracted.get('complete'), '需要完整的工程回读')
    expected = {d['ref']: d['device'] for d in extracted['components']}
    require(expected == {ref: p[0] for ref, p in parts.items()}, 'SDF 器件位号或型号与工程不符')
    expected_nets = Counter((n['rail'], tuple(sorted(n['pins']))) for n in extracted['nets'])
    actual = Counter()
    for name, entries in nets.items():
        rail = name if any(kind == 'PR' for _, kind, _ in entries) else None
        pins = tuple(sorted(f'{ref}.{pin}' for ref, _, pin in entries if pin))
        actual[rail, pins] += 1
    require(expected_nets == actual, f'SDF 网络与工程不符，缺少 {(expected_nets-actual).total()} 网，'
                                     f'多出 {(actual-expected_nets).total()} 网')
