"""Build the two-controller board independently of the single-MCU manifest schema."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts'), str(ROOT / 'vendor/proteus-auto')]

from core.dsn_builder import DsnBuilder
from proteus_compose import pipeline
from proteus_compose.arm_image import load_arm_image
from proteus_compose.engine import sha
from proteus_compose.expansion import ManifestSchematic
from proteus_compose.profiles import profile_for
from proteus_compose.stm32 import add_system

BOARD = ROOT / 'examples/dual/board.json'


def schematic(board):
    controller = board['controller']
    master, slave = board['nodes']
    if [(n['ref'], n['firmware']) for n in (master, slave)] != [('U1', 'Master.hex'), ('U2', 'Slave.hex')]:
        raise ValueError('Expected U1/Master.hex and U2/Slave.hex')
    # Both nodes share one package and rail map. U2 uses literal library pin names.
    sch = ManifestSchematic(dict(board, mcu=controller | master))
    sch.stub_len_grids = board['layout']['stubLengthGrids']
    for i, node in enumerate(board['nodes']):
        sch.origin = f'/nodes/{i}'
        add_system(sch, controller | node, node['firmware'], offset=node['at'], prefix=node['prefix'])
    for i, spec in enumerate(board['components']):
        sch.origin = f'/components/{i}'
        sch.add_component(spec)
    sch.add_connections(board)
    sch.check_positions()
    check_wiring(sch, board)
    return sch


def check_wiring(sch, board):
    nets = [set(map(str, n.pins)) for n in sch.nets]
    connected = set().union(*nets)
    ports = profile_for({'mcu': board['controller']})['ports']
    for ref, peer in [('U1', 'U2'), ('U2', 'U1')]:
        for tx, rx in [('PB6', 'PB7'), ('PA15', 'PB15')]:
            if {f'{ref}.{tx}', f'{peer}.{rx}'} not in nets:
                raise ValueError(f'Expected {ref}.{tx} -> {peer}.{rx}')
        fp = sch.components[ref].footprint
        for port in ('PA', 'PB'):
            for bit, number in enumerate(ports[port]['pins']):
                if number is not None and fp.get_pin(str(number)).name != f'{port}{bit}':
                    raise ValueError(f'{ref}.{port}{bit} does not match pin {number}')
        for group in board['unconnected'].values():
            for pin in group:
                if f'{ref}.{pin}' in connected:
                    raise ValueError(f'{ref}.{pin} must remain open')


def build(firmware, out):
    if out.exists():
        raise FileExistsError(f'Use a new output directory: {out}')
    board = json.loads(BOARD.read_text(encoding='utf-8'))
    profile = profile_for({'mcu': board['controller']})
    images = {}
    for name in ('Master.hex', 'Slave.hex'):
        images[name] = (firmware / name).read_bytes()
        load_arm_image(images[name], '.hex', profile)
    report = {}
    pipeline.environment(report, need_template=True, with_firmware=False)
    sch = schematic(board)
    sch.layout_and_route()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'Dual'
        stage.mkdir()
        project = stage / 'Dual.pdsprj'
        for name, data in images.items():
            (stage / name).write_bytes(data)
            if pipeline.digest(stage / name) != sha(data):
                raise ValueError(f'Firmware copy differs: {name}')
        DsnBuilder().build_pdsprj(sch, project)
        report['readback'] = pipeline.readback(project, sch)
        report['artifacts'] = {p.name: pipeline.digest(p) for p in stage.iterdir()}
        model = pipeline.resolved({'schemaVersion': 2}, sch, sch.origins)
        pipeline.dump(stage / 'Dual.resolved.json', model)
        pipeline.dump(stage / 'Dual.report.json', report)
        stage.rename(out)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, default=BOARD.parent, help='Directory with Master.hex and Slave.hex')
    parser.add_argument('-o', '--out', type=Path, required=True, help='New output directory')
    args = parser.parse_args()
    result = build(args.firmware, args.out)
    print(args.out / 'Dual.pdsprj', result['readback'])
