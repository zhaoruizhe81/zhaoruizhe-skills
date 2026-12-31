"""Build a standalone STM32F401 dual-axis demonstration in a new directory."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts'), str(ROOT / 'vendor/proteus-auto')]

import build_dual
import demo_layout
from core.dsn_builder import DsnBuilder
from proteus_compose import injection, pipeline
from proteus_compose.arm_image import load_arm_image
from proteus_compose.engine import sha
from proteus_compose.injection_binary import inject
from proteus_compose.injection_route import make_router
from proteus_compose.instruments import require
from proteus_compose.profiles import profile_for


def make_board(layout='a', pull='digital', fixture=False):
    if pull not in ('digital', 'resistor'):
        raise ValueError(pull)
    board = json.loads(build_dual.BOARD.read_text(encoding='utf-8'))
    board.update(name='Demo', unconnected={})
    remove = {'K3', 'K4', 'K7', 'K8'}
    parts = board['components'] = [c for c in board['components'] if c['ref'] not in remove]
    nets = board['nets'] = [n for n in board['nets'] if not any(
        p.split('.')[0] in remove for p in (n['pins'] if isinstance(n, dict) else n))]

    def add(ref, device, **kw):
        parts.append(dict(ref=ref, device=device, **kw))

    for i in (1, 2):
        u, sw, r = f'U{i}', f'SW{i}', 4*i - 1
        add(sw, 'SW-SPDT', properties={'STATE': '0'})
        nets.extend([dict(name=f'CLAMP_OK{i}', pins=[f'{u}.PB5', f'{sw}.NO', f'R{r}.2']),
                     dict(name=f'OPEN_OK{i}', pins=[f'{u}.PB8', f'{sw}.NC', f'R{r+1}.2']),
                     ['GND', f'{sw}.COM']])
        nets.extend(['GND', f'{u}.{pin}'] for pin in ('PA4', 'PA5', 'PA7', 'PB12'))
        for j, (pin, color, name) in enumerate((('PB9', 'GREEN', 'CLAMP'), ('PB10', 'RED', 'ALARM'))):
            n = 2*i - 1 + j
            add(f'D{n}', f'LED-{color}', rotation=90)
            add(f'R{8+n}', 'RES', rotation=90, value='1k')
            nets.extend([dict(name=f'{name}{i}', pins=[f'{u}.{pin}', f'R{8+n}.1']),
                         [f'R{8+n}.2', f'D{n}.A'], ['GND', f'D{n}.K']])
    add('OLED1', 'OLED12864I2C')
    for r in ('R13', 'R14'):
        if pull == 'digital':
            add(r, 'PULLUP', rotation=90)
        else:
            add(r, 'RES', rotation=90, value='4.7k')
        nets.append(['3V3', f'{r}.1'])
    nets.extend([['VCC', 'OLED1.VCC'], ['GND', 'OLED1.GND'],
                 dict(name='OLED_SCL', pins=['U1.PB13', 'OLED1.SCL', 'R13.2']),
                 dict(name='OLED_SDA', pins=['U1.PB14', 'OLED1.SDA', 'R14.2']),
                 dict(name='HOST_RX_9600', pins=['U1.PA3', 'U2.PA3'])])
    at = demo_layout.place(board, layout)
    if fixture:
        remove = {'SW1', 'SW2', 'R3', 'R4', 'R7', 'R8'}
        floating = ['PA4', 'PA5', 'PA7', 'PB12', 'PB5', 'PB8', 'PA2']
        board['unconnected'] = {'stimulus': floating}
        board['components'] = [part for part in parts if part['ref'] not in remove]
        open_pins = {f'U{i}.{pin}' for i in (1, 2) for pin in floating}
        board['nets'] = [n for n in nets if not any(p.split('.')[0] in remove or p in open_pins
                         for p in (n['pins'] if isinstance(n, dict) else n))]
        return board
    board['instrument'] = dict(ref='VT1', kind='virtualTerminal', at=at,
                               pins=dict(RXD='U1.PA2', TXD='U1.PA3', RTS=None, CTS=None),
                               config=dict(BAUDRATE=9600, DATABITS=8, PARITY='NONE', STOPBITS=1))
    return board


def verify(data, board, pull):
    parts = {c['ref']: c for c in data['components']}
    by_pin = {p: n for n in data['nets'] for p in n['pins']}
    controls = ['K1', 'K2', 'K5', 'K6']
    host = []
    if 'instrument' in board:
        term, = data['instruments']
        vt = term['ref']
        require(term['properties']['MODDLL'].upper() == 'VTERM.DLL' and all(
            term['properties'][k] == str(v) for k, v in board['instrument']['config'].items()), 'VT1 config')
        controls.extend(['SW1', 'SW2'])
        host = [['U1.PA2', vt+'.RXD'], ['U2.PA2'], [vt+'.RTS'], [vt+'.CTS']]
    else:
        require(not data['instruments'] and not data.get('annotations') and
                not set(parts).intersection({'SW1', 'SW2', 'R3', 'R4', 'R7', 'R8'}), 'Fixture isolation')
        host = [[f'U{i}.{pin}'] for i in (1, 2) for pin in board['unconnected']['stimulus']]
    require(data['power']['rails'] == {'VCC/VDD': '3.3,POWER', '+5V': '5,POWER', 'GND': '0,POWER'}, 'Power rails')
    rails = {'3V3': 'VCC/VDD', 'VCC': 'VCC/VDD', '5V': '+5V', 'GND': 'GND'}
    for net in board['nets'] + host:
        pins = net['pins'] if isinstance(net, dict) else net
        if pins[0] in rails:
            require(all(by_pin[p]['rail'] == rails[pins[0]] for p in pins[1:]), f'Rail: {pins}')
        else:
            expected = pins + ([vt+'.TXD'] if 'instrument' in board and 'U1.PA3' in pins else [])
            n = by_pin[pins[0]]
            require(not n['rail'] and sorted(n['pins']) == sorted(expected), f'Net: {expected}')
    for ref in controls:
        require(parts[ref]['properties']['STATE'] == '0', ref)
    for ref in ('R13', 'R14'):
        c = parts[ref]
        if pull == 'digital':
            require(c['device'] == 'PULLUP' and c['properties']['PRIMITIVE'] == 'DIGITAL,RESISTOR', ref)
        else:
            require(c['device'] == 'RES' and c['properties']['VALUE'] == '4.7k', ref)


def build(firmware, out, layout='a', pull='digital', fixture=False):
    if out.exists():
        raise FileExistsError(f'Use a new output directory: {out}')
    board = make_board(layout, pull, fixture)
    profile = profile_for({'mcu': board['controller']})
    images = {name: (firmware / name).read_bytes() for name in ('Master.hex', 'Slave.hex')}
    for image in images.values():
        load_arm_image(image, '.hex', profile)
    pipeline.environment({}, need_template=True, with_firmware=False)
    sch = build_dual.schematic(board)
    sch.layout_and_route()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'Demo'
        stage.mkdir()
        for name, image in images.items():
            (stage / name).write_bytes(image)
        base, project = stage / 'base.pdsprj', stage / 'Demo.pdsprj'
        DsnBuilder().build_pdsprj(sch, base)
        report = dict(layout=layout, pull=pull, fixture=fixture, readback=pipeline.readback(base, sch),
                      nativeOpen='untested', nativeSdf='untested', simulation='untested')
        if fixture:
            base.rename(project)
            data, saved = injection._read(project)
        else:
            before, files = injection._read(base)
            plan, positions, records = injection._bind([board['instrument']], before)
            wired = inject(files, list(plan.instruments), make_router(before, positions))
            final = demo_layout.annotate(wired, demo_layout.captions(layout))
            with ZipFile(base) as src, ZipFile(project, 'x') as dst:
                for name, blob in final.items():
                    dst.writestr(src.getinfo(name), blob)
            data, saved = injection._read(project)
            require(saved == final, 'Project archive mismatch')
            report['instrumentReadback'] = injection._readback(before, data, plan, positions, records)
            report['electricalBytesIdentical'] = True
            base.unlink()
        verify(data, board, pull)
        report['geometry'] = geometry = demo_layout.audit(data, saved['ROOT.DSN'])
        require(not geometry['issues'], f"Geometry conflicts: {geometry['issues'][:3]}")
        require(data['firmware'] == [dict(ref=n['ref'], program=n['firmware'], status='present',
                                         sha256=sha(images[n['firmware']])) for n in board['nodes']], 'HEX bindings')
        data['source']['path'] = project.name
        pipeline.dump(stage / 'board.json', board)
        pipeline.dump(stage / 'Demo.extract.json', data)
        report.update(counts=data['counts'], firmware=data['firmware'], annotations=data.get('annotations', []),
                      artifacts={p.name: pipeline.digest(p) for p in stage.iterdir()})
        pipeline.dump(stage / 'Demo.report.json', report)
        stage.rename(out)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True, help='Directory containing Master.hex and Slave.hex')
    parser.add_argument('--layout', choices=('a', 'b'), default='a')
    parser.add_argument('--pull', choices=('digital', 'resistor'), default='digital')
    parser.add_argument('--fixture', action='store_true', help='Leave UART, feedback and fault inputs for prq run')
    parser.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.firmware, args.out, args.layout, args.pull, args.fixture)
    print(args.out / 'Demo.pdsprj', result['counts'])
