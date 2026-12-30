"""Build a separate stimulus project, then use the normal passive wave command."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/proteus-auto')]
from proteus_compose import injection
from proteus_compose.cli import main
from proteus_compose.instruments import JointStimulus, InstrumentPlan, require
from proteus_compose.pipeline import digest

DRIVER = ROOT / 'scripts/vsm' / JointStimulus.dll
DRIVER_SHA = '812c62f3ac7bc16048023924efb17140acca2c718a1c75f5abbe063d4df9cea5'
PINS = dict(
    RX='PA3',
    HOME='PB3',
    MIN='PB4',
    MAX='PB5',
    LOW='PA0',
    TX='PA2',
    A='PA8',
    B='PA9',
    FWD='PB0',
    REV='PB1',
    PWM='PA6',
    SCL='PB8',
    SDA='PB9',
    OSCL='PB6',
    OSDA='PB7',
    ALARM='PB10',
)
MS = 10**9
SCENES = {
    'motion': (
        7500,
        [
            (350, '450\r'),
            (2400, 'Q'),
            (2600, '-365\r'),
            (5300, 'Q'),
            (5500, '900\r'),
            (6100, '1000\r'),
            (6250, 'Q'),
            (6500, '-900\r'),
            (7100, '-1000\r'),
            (7250, 'Q'),
        ],
        [('HOME', 120, 160), ('MAX', 5900, 5950), ('MIN', 6900, 6950)],
    ),
    'save': (
        3460,
        [(350, '-365\r'), (2400, 'Q'), (2850, '450\r'), (3100, 'Q')],
        [('HOME', 120, 160), ('LOW', 2600, 2760)],
    ),
    'recover': (3000, [(180, 'Q'), (350, '450\r'), (2700, 'Q')], []),
    'wp': (710, [(300, 'Q'), (460, 'C')], [('HOME', 120, 160)]),
    'boot': (300, [(165, 'Q')], []),
    'cycle': (1320, [(270, '-90\r'), (790, 'Q'), (1100, 'Q')], [('HOME', 120, 160), ('LOW', 925, 1050)]),
    'resume': (1320, [(175, 'Q'), (325, '90\r'), (1170, 'Q')], []),
    'step': (2470, [(350, '450\r'), (2300, 'Q')], [('HOME', 120, 160)]),
    'compare': (
        1000,
        [(250, 'Q'), (350, '-1000\r'), (500, 'Q'), (650, '0\r'), (800, 'Q')],
        [('HOME', 120, 160)],
    ),
}


def stimulus(scene):
    end, commands, pulses = SCENES[scene]
    events = [(10 + i, i, 1) for i in range(4)]
    for name, lo, hi in pulses:
        channel = list(PINS).index(name)
        events.extend([(lo * MS, channel, 0), (hi * MS, channel, 2 if name == 'LOW' else 1)])
    for ms, text in commands:
        for i, ch in enumerate(text.encode('ascii')):
            frame = (ch << 1) | 512
            for bit in range(10):
                events.append((ms * MS + (i * 10 + bit) * 10**12 // 9600, 0, (frame >> bit) & 1))
    return ''.join(f'{t} {n} {v}\n' for t, n, v in sorted(events))


def plan(scene):
    names = 'RX HOME MIN MAX TX A B ALARM FWD REV SCL SDA PWM'
    if scene in ('wp', 'compare'):
        names = 'RX HOME TX ALARM SCL SDA OSCL OSDA'
    return dict(
        schemaVersion=1, endPs=SCENES[scene][0] * MS, channels={n: 'U1.' + PINS[n] for n in names.split()}
    )


def drivers(scene, before):
    rows = []
    for i, (a, b) in enumerate([('RX', 'HOME'), ('MIN', 'MAX'), ('LOW', None)]):
        if a == 'LOW' and scene not in ('save', 'cycle', 'resume'):
            break
        pins = dict(RXD=None, CTS=None, TXD='U1.' + PINS[a], RTS='U1.' + PINS[b] if b else None)
        rows.append(
            dict(
                ref=f'STIM{i}',
                kind='virtualTerminal',
                pins=pins,
                config=dict(BAUDRATE=9600, DATABITS=8, PARITY='NONE', STOPBITS=1),
            )
        )
    bound, positions, records = injection._bind(rows, before)
    devices = tuple(
        JointStimulus(t.ref, t.kind, t.pins, dict(PRQGROUP=i), t.sdf_ref)
        for i, t in enumerate(bound.instruments)
    )
    return InstrumentPlan(devices, None), positions, records


def prepare(source, folder, scene):
    folder.mkdir(parents=True)
    script = folder / 'input.txt'
    script.write_bytes(stimulus(scene).encode('ascii'))
    (folder / 'wave.json').write_bytes(json.dumps(plan(scene), indent=2).encode('ascii'))
    args = argparse.Namespace(project=source, out=folder / 'bench', plan=script)
    paths = dict(project=source, plan=script)
    report = dict(command='bench', checks={}, inputs={k: digest(p) for k, p in paths.items()})
    project, *_ = injection._prepare(args, report, paths, lambda _, b: drivers(scene, b))
    return project


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('project', type=Path)
    p.add_argument('scene', choices=SCENES)
    p.add_argument('-o', '--out', type=Path, required=True)
    args = p.parse_args()
    folder = args.out.resolve()
    require(digest(DRIVER) == DRIVER_SHA, '输入模型摘要不符')
    project = prepare(args.project, folder, args.scene)
    os.environ['PRQ_JOINT_INPUT'] = str(folder / 'input.txt')
    os.environ['PATH'] = str(DRIVER.parent) + os.pathsep + os.environ['PATH']
    start = time.monotonic()
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        code = main(
            [
                'wave',
                str(project),
                '--plan',
                str(folder / 'wave.json'),
                '-o',
                str(folder / 'capture'),
                '--timeout',
                '1200',
            ]
        )
    result = json.loads(buf.getvalue())
    print(code, result['stage'], result.get('error'), flush=True)
    if not code:
        from proteus_compose.digital_wave import read_vcd
        from proteus_compose.motion import uart

        log = dict(
            scene=args.scene,
            driver=DRIVER_SHA,
            input=digest(folder / 'input.txt'),
            source=digest(args.project),
            elapsed=time.monotonic() - start,
            report=digest(folder / 'capture/wave.report.json'),
        )
        (folder / 'bench.json').write_bytes(json.dumps(log, indent=2).encode('ascii'))
        signals = read_vcd((folder / 'capture/wave.vcd').read_text())[0]
        print(log['elapsed'], {k: len(v) for k, v in signals.items()})
        for key in ('RX', 'TX'):
            print(key, bytes(x for _, x in uart(signals[key])))
    return code


if __name__ == '__main__':
    sys.exit(run())
