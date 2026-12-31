"""Place, annotate and independently compare two native dual-axis demo projects."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose import injection, inspection
from proteus_compose.injection_binary import _read, _write_dsn
from proteus_compose.injection_route import _part_box
from proteus_compose.instrument_data import GRID_UNIT, _Object
from proteus_compose.instruments import require


def place(board, layout):
    if layout not in ('a', 'b'):
        raise ValueError(layout)
    positions = {}
    for i, dx in enumerate((0, 123)):
        # A groups each axis vertically. B collects controls along the lower edge.
        key_x, key_y = (-112, -7) if layout == 'a' else (-116, -34)
        sw_x, sw_y = (-115, -32) if layout == 'a' else (-76, -34)
        positions[f'U{i+1}'] = [-55 + dx, 28]
        positions[f'U{i+3}'] = [-113 + dx, 31]
        positions[f'M{i+1}'] = [-85 + dx, 26]
        positions[f'SW{i+1}'] = [sw_x + dx, sw_y]
        for j in range(2):
            k, led = 4*i + j + 1, 2*i + j + 1
            x = key_x + dx + j*18
            positions[f'K{k}'] = [x, key_y]
            positions[f'R{k}'] = [x + 5, key_y + 9]
            positions[f'R{k+2}'] = [sw_x + dx + 7 + 9*j, sw_y + 9]
            x = (-80 if layout == 'a' else -103) + dx + 13*j
            y = -31 if layout == 'a' else -7
            positions[f'D{led}'] = [x, y]
            positions[f'R{8+led}'] = [x, y + 9]
    positions['OLED1'] = [-44, -45]
    for row in board['nodes'] + board['components']:
        ref = row['ref']
        if ref in ('R13', 'R14'):
            positions[ref] = [-35 if ref == 'R13' else -26, -31 if row['device'] == 'PULLUP' else -29]
        row['at'] = positions[ref]
    return [-11, 44]


def captions(layout):
    rows = [(-121, 59, 'MASTER AXIS  /  U1 + U3 + M1'), (3, 59, 'SLAVE AXIS  /  U2 + U4 + M2'),
            (-121, 56, 'U3 L293D DRIVER  /  M1 ENCODER MOTOR'), (3, 56, 'U4 L293D DRIVER  /  M2 ENCODER MOTOR'),
            (-22, 51, 'HOST UART  /  9600 8N1'), (-42, -52, 'OLED1  /  I2C 3.3 V')]
    for i, x in enumerate((-118, 5)):
        k, d = 4*i + 1, 2*i + 1
        keys = f'K{k} HOME   K{k+1} LIMIT   SW{i+1} FEEDBACK'
        lights = f'D{d} CLAMP   D{d+1} ALARM'
        if layout == 'a':
            rows.append((x, -33, f'{keys}   {lights}'))
        else:
            rows.extend([(x+6, -33, f'K{k} HOME'), (x+24, -33, f'K{k+1} LIMIT'),
                         (x+44, -33, f'SW{i+1} FEEDBACK'), (x+6, -37, lights)])
    return rows


def text_record(x, y, label):
    if not label or not label.isascii() or not label.isprintable():
        raise ValueError('Expected printable ASCII text')
    # 8.17 2D text, default font 1.4 x 0.8 grids. Sizes count from the outer length field.
    style = struct.pack('<BBIBIIIBIBB13xIII36s', 4, 2, 25, 0, 63500, 0, 1, 0,
                        0xaac8c8, 2, 127, 0x0a000004, 355600, 203200, b'Default Font')
    body = style + label.encode('ascii') + b'\0'
    return struct.pack('<BiiIII', 0x20, round(x*GRID_UNIT), round(y*GRID_UNIT), 0,
                       len(body)+8, len(body)+9) + body


def annotate(files, labels):
    dsn, cdb = files['ROOT.DSN'], files['ROOT.CDB']
    scanner, sheet, _, _ = _read(dsn, cdb)
    stop = sheet.object_offsets[-1]
    records = [_Object(0, text_record(*row), ()) for row in labels]
    updated = _write_dsn(dsn, scanner.root_offset, [stop], records)
    _, check, _, _ = _read(updated, cdb)
    actual = [(*row['position'], row['text']) for row in check.annotations]
    if actual != labels or _write_dsn(updated, scanner.root_offset, [stop, check.object_offsets[-1]], []) != dsn:
        raise ValueError('Native annotations did not round-trip')
    return files | {'ROOT.DSN': updated}


def _index(data):
    rows = data['components'] + data['terminals'] + data['generators']
    parts = {row['ref']: row for row in rows}
    require(data['complete'] and len(parts) == len(rows), 'Incomplete readback or duplicate references')
    return parts


def compare(left, right):
    """Compare complete pin partitions including isolated pins, independently of routing IDs."""
    a, b = _index(left), _index(right)
    require(a.keys() == b.keys(), f'Changed references: {sorted(a.keys() ^ b.keys())}')
    require(left['power'] == right['power'], 'Power rails or bindings differ')

    def pinout(row):
        return sorted((p['name'], p['number'], p['type'], p['role'], p['pads']) for p in row['pins'])

    moved = []
    for ref, part in a.items():
        for key in ('device', 'kind', 'part', 'properties', 'ncPads'):
            require(part[key] == b[ref][key], f'{ref}: changed {key}')
        require(pinout(part) == pinout(b[ref]), f'{ref}: changed pinout')
        if part['position'] != b[ref]['position'] and part['kind'] != 'terminal':
            moved.append(ref)

    def nets(data):
        return Counter((n['rail'], tuple(sorted(n['pins'])), tuple(sorted(n['terminals']))) for n in data['nets'])

    expected, actual = nets(left), nets(right)
    if expected != actual:
        raise ValueError(f'Net mismatch: missing {next(iter(expected-actual), None)}, extra {next(iter(actual-expected), None)}')

    def routes(data):
        wires = {w['dsnOffset']: w['points'] for w in data['wires']}
        result = {}
        for n in data['nets']:
            paths = [wires[o] for o in n['wireOffsets']]
            if paths and not n['rail']:
                # Ignore whole-network translations, path direction and serialization order.
                x0, y0 = min(p for path in paths for p in path)
                shapes = [tuple((x-x0, y-y0) for x, y in path) for path in paths]
                result[tuple(sorted(n['pins']))] = sorted(min(s, s[::-1]) for s in shapes)
        return result

    ra, rb = routes(left), routes(right)
    changed = [pins for pins in sorted(ra.keys() | rb.keys()) if ra.get(pins) != rb.get(pins)]
    return dict(equivalent=True, parts=len(left['components']), terminals=len(left['terminals']),
                nets=expected.total(), moved=moved, rerouted=changed)


def _overlap(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def audit(data, dsn, boxes=()):
    """Check body, actuator and display clearances on the centered, routed root sheet."""
    parts = _index(data)
    engine = inspection._engine()
    scanner = engine.EmbeddedScanner(dsn)
    bodies = {ref: [v / GRID_UNIT for v in _part_box(engine, scanner, row)] for ref, row in parts.items()}
    controls, displays = {}, {}
    for ref, row in parts.items():
        x, y = row['position']
        if row['device'] == 'BUTTON':
            controls[ref] = [x-1.5, y-.5, x+1.5, y+2.5]
        elif row['device'] == 'SW-SPDT':
            controls[ref] = [x-1.5, y-2, x+2, y+2]
        elif row['device'] in ('OLED12864I2C', 'LED-GREEN', 'LED-RED', '$IVIRTUAL TERMINAL'):
            displays[ref] = bodies[ref]
    annotations = {f'white:{i}': box for i, box in enumerate(boxes)}
    for label in data.get('annotations', []):
        x, y = label['position']
        # Default Font, 0.8-grid nominal width, padded for the native renderer.
        annotations[f'text:{label["dsnOffset"]}'] = [x-.3, y-1.4, round(x+.95*len(label['text'])+.3, 3), y+1.4]
    segments = []
    for wire in data['wires']:
        for i, ((x, y), (u, v)) in enumerate(zip(wire['points'], wire['points'][1:])):
            require((x == u) != (y == v), f'Invalid wire at {wire["dsnOffset"]}')
            segments.append((f'wire:{wire["dsnOffset"]}:{i}', [min(x, u), min(y, v), max(x, u), max(y, v)]))
    terminals = {row['ref'] for row in data['terminals']}
    issues = collisions(bodies, controls, displays, annotations, segments, terminals)
    return dict(status='fail' if issues else 'pass', controls=controls, displays=displays,
                annotations=annotations, segments=len(segments), issues=issues)


def collisions(bodies, controls, displays, annotations, segments, terminals=()):
    # Perpendicular crossings and T junctions are legal. Shared lengths hide a second trace.
    issues = []
    runs = defaultdict(list)
    for name, (x, y, u, v) in segments:
        if x == u:
            runs['vertical', x].append((y, v, name))
        else:
            runs['horizontal', y].append((x, u, name))
    for intervals in runs.values():
        intervals.sort()
        for (_, end, first), (start, _, second) in zip(intervals, intervals[1:]):
            if end > start:
                issues.append([first, second])

    targets = [(f'body:{ref}', box) for ref, box in bodies.items()
               if ref not in terminals and ref not in controls and ref not in displays]
    targets += [(f'control:{k}', v) for k, v in controls.items()]
    targets += [(f'display:{k}', v) for k, v in displays.items()]
    targets += list(annotations.items())
    for i, (name, area) in enumerate(targets):
        for other, rect in targets[:i]:
            if _overlap(area, rect):
                issues.append([name, other])
        # Supply wires end at their own terminal. Reserve terminal bodies for labels and controls.
        if not name.startswith('body:'):
            for ref in sorted(terminals):
                if _overlap(area, bodies[ref]):
                    issues.append([name, 'body:'+ref])
        for wire, rect in segments:
            if _overlap(area, rect):
                issues.append([name, wire])
    return issues


def review(a, b):
    """Re-read the actual project archives. No dependency on saved build reports."""
    projects = {}
    report = {}
    for layout, path in [('a', a), ('b', b)]:
        data, files = injection._read(path)
        projects[layout] = data
        labels = [(*row['position'], row['text']) for row in data.get('annotations', [])]
        require(labels == captions(layout), f'Unexpected layout {layout} annotations')
        geometry = audit(data, files['ROOT.DSN'])
        require(not geometry['issues'], f"{layout}: {geometry['issues'][:3]}")
        require(set(geometry['controls']) == {'K1','K2','K5','K6','SW1','SW2'} and
                'OLED1' in geometry['displays'], 'Missing controls or display')
        report[layout] = dict(sha256=data['source']['sha256'], geometry=geometry, firmware=data['firmware'])
        if layout == 'a':
            case = json.loads((ROOT / 'examples/demo/board/white-box.json').read_text(encoding='utf-8'))
            blocked = audit(data, files['ROOT.DSN'], case['boxes'])
            require(case['expected'] in blocked['issues'], 'White box did not obstruct SW1')
            report['counterexample'] = blocked
    report['comparison'] = result = compare(projects['a'], projects['b'])
    require(result['rerouted'] and set(report['a']['geometry']['controls']) <= set(result['moved']),
            'Expected distinct control placement and routing')
    report['sameFirmware'] = (report['a']['firmware'] == report['b']['firmware'] and
                              len(report['a']['firmware']) == 2 and
                              all(f['status'] == 'present' for f in report['a']['firmware']))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('a', type=Path, help='Layout A Demo.pdsprj')
    parser.add_argument('b', type=Path, help='Layout B Demo.pdsprj')
    parser.add_argument('-o', '--out', type=Path, required=True, help='New JSON report')
    args = parser.parse_args()
    result = review(args.a, args.b)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    summary = result['comparison']
    print(args.out, summary['nets'], 'equivalent nets,', len(summary['rerouted']),
          'rerouted signals, same firmware:', result['sameFirmware'])
