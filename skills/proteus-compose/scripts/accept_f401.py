"""Build F401 package variants or run the real examples, negative controls and replays."""
import argparse
from contextlib import redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from accept_arm import read, run_cases, save
from proteus_compose.profiles import profile_for
from proteus_compose.engine import sha

BASE = ROOT / 'examples' / 'stm32f401'
PROJECTS = ('button', 'blink', 'pll', 'pll25')


def packages(out):
    from proteus_compose.cli import main

    def command(*args):
        log = io.StringIO()
        with redirect_stdout(log):
            code = main(list(map(str, args)))
        if code:
            raise RuntimeError(f'{args}: {log.getvalue()[-1000:]}')

    out.mkdir(parents=True)
    rows = {}
    for size, suffix in [('C','U6'), ('R','T6'), ('V','T6')]:
        for density in 'BCDE':
            device = 'STM32F401'+size+density
            key = (device+suffix).lower()
            d = out / key
            d.mkdir()
            data = read(BASE/'button.json')
            data['name'] = key
            data['mcu'].update(profile=key, device=device, firmware='button.hex')
            (d/'button.hex').write_bytes((BASE/'firmware/button.hex').read_bytes())
            manifest = d/'manifest.json'
            save(manifest, data)
            proj = d/'project'/(key+'.pdsprj')
            command('compose', manifest, '--snapshots', '-o', proj)
            command('check', proj.with_suffix('.electrical.json'), '--manifest', manifest,
                    '-o', proj.with_suffix('.erc.json'))
            command('render', proj.with_suffix('.scene.json'), '--manifest', manifest,
                    '-o', proj.with_suffix('.svg'))
            p = profile_for(data)
            rows[key] = dict(device=device, package=p['package'], flash=p['programBytes'],
                             sram=p['sramBytes'], project=sha(proj.read_bytes()))
            print(device, p['package'], 'OK', flush=True)
    save(out/'packages.json', rows)


def cases():
    table = {}
    for name in PROJECTS:
        scenario = 'pll' if name == 'pll25' else name
        path = BASE/(name+'.json')
        table[name] = path, read(BASE/'scenarios'/(scenario+'.json')), None
        if scenario == 'pll':
            table[name+'-timeout'] = path, read(BASE/'scenarios/no-hse.json'), None
    for name in ('bus', 'digital', 'sensors', 'displays', 'motors'):
        table[name] = BASE/'lab'/(name+'.manifest.json'), read(BASE/'lab'/(name+'.json')), None

    def variant(name, original, reject=None):
        path, scenario, _ = table[original]
        spec = deepcopy(scenario)
        spec['name'] = name
        table[name] = path, spec, reject
        return spec

    alt = variant('reply', 'bus')
    alt['bus']['uart']['rx'][0]['byte'] = 0x12
    alt['bus']['i2c']['devices']['0x50']['read'] = [0x12, 0x34]
    alt['bus']['spi']['read'] = [0xab, 0xcd]
    alt['expect'][0].update(rx=[0x12], tx=[85, 1, 0xed])
    alt['expect'][1]['read'] = [0x12, 0x34]
    alt['expect'][2]['read'] = [0xab, 0xcd]
    for row, val in zip(alt['expect'][3:], [0x12, 0x1234, 0xabcd]):
        row['value'] = val

    for name, original, index, patch in [
        ('wrong-led', 'button', 3, dict(state='off')),
        ('wrong-apb', 'pll25', 0, dict(pclk1Hz=84000000)),
        ('wrong-prescaler', 'pll', 8, dict(psc=41)),
        ('wrong-edge', 'pll', 9, dict(edge='rising')),
        ('wrong-duty', 'pll25', 10, dict(dutyPercent=50)),
        ('wrong-byte', 'bus', 0, dict(tx=[85, 1, 91])),
        ('wrong-address', 'bus', 1, dict(address=81)),
        ('wrong-mode', 'bus', 2, dict(mode=3)),
        ('wrong-key', 'digital', 5, dict(pressedKeys=['3'])),
        ('wrong-digits', 'digital', 6, dict(display='13')),
        ('wrong-page', 'displays', 1, dict(page=3)),
        ('wrong-text', 'displays', 2, dict(lines=['STM32F103','LCD 4-bit'])),
        ('wrong-servo', 'motors', 0, dict(pulseUs=1800)),
        ('wrong-step', 'motors', 1, dict(steps=9)),
        ('reverse-dc', 'motors', 2, dict(direction=1)),
    ]:
        variant(name, original, index)['expect'][index].update(patch)
    variant('wrong-vref', 'sensors', 0)['sensors']['adc']['vrefMv'] = 3400
    for sensor, index, fault, offset, ram in [('ds18b20', 1, 'badChecksum', 7, (32768, 3)),
                                               ('dht11', 2, 'timeout', 9, (32768, 32768, 2))]:
        spec = variant(sensor+'-'+fault, 'sensors', index)
        spec['sensors'][sensor]['fault'] = fault
        for i, value in enumerate(ram, offset):
            spec['expect'][i]['value'] = value
    return table


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('-o', '--out', type=Path, required=True)
    ap.add_argument('--projects', type=Path, default=ROOT/'build/stm32f401/out')
    ap.add_argument('--rounds', type=int, default=3)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--review', type=Path)
    mode.add_argument('--build', action='store_true', help='Generate all 12 package variants with Proteus libraries')
    args = ap.parse_args()
    if args.rounds < 1 or args.out.exists():
        ap.error('choose a new output directory and at least one round')
    if args.build:
        return packages(args.out)
    snapshots = {BASE/(n+'.json'): args.projects/n/(n+'.electrical.json') for n in PROJECTS}
    run_cases(args, cases(), snapshots)


if __name__ == '__main__':
    main()
