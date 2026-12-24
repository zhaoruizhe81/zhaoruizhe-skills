"""Compare stock Renode and PR 1125 with the stage-one Keil binaries."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
from urllib.request import urlopen


BUILD = '1.17.1+20261123gite91f8232b'
RAW = 'https://raw.githubusercontent.com/renode/renode/'
SVD = 'https://dl.antmicro.com/projects/renode/svd/STM32F103.svd.gz'
SOURCES = {
    'stm32f103.repl': (RAW + 'e91f8232b77f0b73d8f0804da6d2b231be4af046/platforms/cpus/stm32f103.repl',
                       '63c4a3f5ec1d349a2dfa9e219c0952f78fcc887d31b6669bff217816bb750c31'),
    'stm32f103x8.repl': (RAW + '9efb56e59cbd48e25f1c5b409a11afc035a2a9de/platforms/cpus/stm32f103x8.repl',
                         '31ced2f2d26e714326155fc9c953bd464ac9e9ce09a75d0a836fb29ae50e26c3'),
    'STM32F103.svd.gz': (SVD, 'c8f03172f4dee4c233b450a7ac49d7e44e75fb4097e8c462b0d028489a39b5ec'),
}
FIRMWARE = {
    'blink.elf': 'b4000f3dcf589af06b1588e67983f81f7e0fab28ffb5d9004ca0637af1f78a93',
    'hse_blink.axf': 'bfed6fbd4781c12dd35ad3091beae2a7013d3d846caf7c83ea4a0f41afd85230',
    'button.elf': '780a8ac59a836a85260260e0a4b725c97a8182b355cd6381148247b84e9c00c1',
}
MODELS = {'stock': 'stm32f103.repl', 'pr1125': 'stm32f103x8.repl'}
FLAGS = ['--disable-gui', '--console', '--plain', '--config', 'local.cfg', 'case.resc', '-e', 'quit']
CASES = [(name, fw) for name in MODELS for fw in FIRMWARE]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs(args):
    files = {}
    for name, (url, digest) in SOURCES.items():
        path = args.sources / name
        if args.fetch and not path.exists():
            with urlopen(url, timeout=20) as source:
                data = source.read(100_000)
            if sha(data) != digest:
                raise ValueError(f'unexpected download: {url}')
            args.sources.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as target:
                target.write(data)
        data = path.read_bytes()
        if sha(data) != digest:
            raise ValueError(f'unexpected platform input: {path}')
        if name.endswith('.gz'):
            files['chip.svd'] = gzip.decompress(data)
        else:
            files[name] = data.replace(SVD.encode(), b'./chip.svd')
    for name, digest in FIRMWARE.items():
        files[name] = (args.firmware / name).read_bytes()
        if sha(files[name]) != digest:
            raise ValueError(f'unexpected firmware: {name}')
    return files


def schedule(model, fw):
    # Absolute guest timestamps in us. Stock HSE spins on RCC_CFGR.SWS.
    if fw == 'button.elf':
        return [1000, 2000, 4000, 6000]
    if model == 'stock' and fw == 'hse_blink.axf':
        return [1000, 1100]
    return [1000, 27777, 27778, 56000, 84000, 112000]


def monitor(model, fw):
    commands = [
        'mach create', f'machine LoadPlatformDescription @./{MODELS[model]}',
        f'sysbus LoadELF @./{fw}', 'logLevel 3 sysbus',
        'python "m = monitor.Machine"', 'python "r = m.SystemBus.ReadDoubleWord"',
        '''python "print 'META', r(0), r(4), r(0x08000000), r(0x08000004), '''
        '''m['sysbus.sram'].Size, m['sysbus.flash'].Size, m['sysbus.nvic'].Frequency, m['sysbus.timer2'].Frequency"''',
        '''sysbus SetHookBeforePeripheralWrite gpioPortC "print 'GPIOC', '''
        '''machine.ElapsedVirtualTime.TimeElapsed.TotalNanoseconds, offset, value"''',
    ]
    if fw == 'button.elf':
        commands.append('''sysbus SetHookAfterPeripheralRead gpioPortA "print 'GPIOA', '''
                        '''machine.ElapsedVirtualTime.TimeElapsed.TotalNanoseconds, offset, value"''')
    now = 0
    for end in schedule(model, fw):
        if fw == 'button.elf' and now in (0, 2000, 4000):
            commands.append(f'gpioPortA OnGPIO 0 {now != 2000}')
        commands.append(f'emulation RunFor "0.{end - now:06d}"')
        # Read GPIOA directly to keep our monitor read out of the CPU bus hook.
        commands.append('''python "print 'SAMPLE', m.ElapsedVirtualTime.TimeElapsed.TotalNanoseconds, '''
                        '''m['sysbus.cpu'].PC, r(0x40021000), r(0x40021004), r(0x40021018), '''
                        '''r(0x40011004), r(0x40011008), r(0x4001100c), '''
                        '''int(m['sysbus.gpioPortC'].Connections[13].IsSet), r(0xe000e014), '''
                        '''m['sysbus.gpioPortA'].ReadDoubleWord(8)"''')
        now = end
    # Monitor-only controls after the last firmware sample. Keep SW unchanged.
    timer = '''python "print 'TIM2', m.ElapsedVirtualTime.TimeElapsed.TotalNanoseconds, r(0x40000024), r(0x40021004)"'''
    commands += [
        'sysbus WriteDoubleWord 0x4002101c 1', 'sysbus WriteDoubleWord 0x4000002c 0xffff',
        'sysbus WriteDoubleWord 0x40000028 0', 'sysbus WriteDoubleWord 0x40000024 0',
        'sysbus WriteDoubleWord 0x40000000 1', timer, 'emulation RunFor "0.000100"', timer,
        'python "m.SystemBus.WriteDoubleWord(0x40021004, (r(0x40021004) & 3) | 0x80)"',
        'emulation RunFor "0.000100"', timer,
        'sysbus WriteDoubleWord 0x08010000 0xa55aa55a',
        'sysbus WriteDoubleWord 0x20005000 0x5aa55aa5',
        '''python "print 'BOUNDS', r(0x08010000), r(0x20005000)"''', 'quit',
    ]
    return ('\n'.join(commands) + '\n').encode()


def observations(log, model, fw):
    if BUILD not in log or 'Renode is quitting' not in log or '[ERROR]' in log:
        raise ValueError('unexpected build, execution error or incomplete log')
    reset = re.search(r'Setting initial values: PC = (0x\w+), SP = (0x\w+)', log)
    if not reset or tuple(int(v, 16) for v in reset.groups()) != (0x08000041, 0x20005000):
        raise ValueError('missing or wrong reset PC/SP')
    widths = {'META': 8, 'GPIOA': 3, 'GPIOC': 3, 'SAMPLE': 11, 'TIM2': 3, 'BOUNDS': 2}
    rows = {key: [] for key in widths}
    # Renode's logger may insert a scheduler notice between a hook label and its values.
    log = re.sub(r'\[\d{2}:\d{2}:\d{2}\.\d+\] \[INFO\] machine-0: Machine (?:resumed|paused|started)\.\r?\n', '', log)
    for line in log.splitlines():
        parts = line.split()
        if parts and parts[0] in rows:
            if len(parts) != widths[parts[0]] + 1:
                raise ValueError(f'incomplete row: {line}')
            rows[parts[0]].append([int(x, 0) for x in parts[1:]])
    times = [t * 1000 for t in schedule(model, fw)]
    if ([s[0] for s in rows['SAMPLE']] != times
            or [t[0] for t in rows['TIM2']] != [times[-1] + n * 100000 for n in range(3)]
            or len(rows['META']) != 1 or len(rows['BOUNDS']) != 1 or not rows['GPIOC']
            or (fw == 'button.elf' and sum(row[1] == 8 for row in rows['GPIOA']) != 5)):
        raise ValueError('missing observations or virtual time mismatch')
    return rows


def summarize(folder, record):
    if (BUILD not in record['version'] or record['flags'] != FLAGS
            or record['sources'] != {name: list(value) for name, value in SOURCES.items()}
            or any(record['localSha256'][k] != v for k, v in FIRMWARE.items())
            or len(record['runs']) != record['repeat'] * len(CASES)):
        raise ValueError('unexpected engine, inputs or run count')
    summary = {}
    for model, fw in CASES:
        name = f'{model}-{Path(fw).stem}'
        runs = []
        for i in range(1, record['repeat'] + 1):
            fname = f'{name}-{i}.log'
            raw = (folder / fname).read_bytes()
            if record['runs'][fname] != {'sha256': sha(raw), 'exitCode': 0, 'rescSha256': sha(monitor(model, fw))}:
                raise ValueError(f'log, command digest or exit code mismatch: {fname}')
            runs.append(observations(raw.decode('utf-8', 'replace'), model, fw))
        if not runs or any(run != runs[0] for run in runs):
            raise ValueError(f'no runs or inconsistent observations: {name}')
        sample, timer = runs[0]['SAMPLE'], runs[0]['TIM2']
        summary[name] = {
            'pc13': [s[8] for s in sample], 'lastPC': hex(sample[-1][1]),
            'systickReload': sample[-1][9], 'cfgr': hex(sample[-1][3]),
            'odrWriteNs': [t for t, off, value in runs[0]['GPIOC'] if off == 12],
            'tim2Increments': [b[1] - a[1] for a, b in zip(timer, timer[1:])],
            'cfgrAfterHpre': hex(timer[-1][2]),
        }
    return summary


def collect(args, files):
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    exe = args.renode.resolve(strict=True)
    record = {'system': platform.system(), 'release': platform.version(), 'arch': platform.machine(),
              'python': platform.python_version(), 'repeat': args.repeat, 'flags': FLAGS,
              'sources': {name: list(value) for name, value in SOURCES.items()},
              'localSha256': {key: sha(data) for key, data in files.items()}, 'runs': {}}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        env = dict(os.environ, TEMP=tmp, TMP=tmp, TMPDIR=tmp, APPDATA=tmp, LOCALAPPDATA=tmp)
        for name, data in files.items():
            (Path(tmp) / name).write_bytes(data)
        version = subprocess.check_output([exe, '--disable-gui', '--console', '--version'],
                                          cwd=tmp, env=env, timeout=120, text=True)
        if BUILD not in version:
            raise ValueError(version)
        record['version'] = version.strip()
        for i in range(1, args.repeat + 1):
            for model, fw in CASES:
                label = f'{model}-{Path(fw).stem}-{i}.log'
                resc = monitor(model, fw)
                (Path(tmp) / 'case.resc').write_bytes(resc)
                result = subprocess.run([exe, *FLAGS], cwd=tmp, env=env, timeout=30,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                (folder / label).write_bytes(result.stdout)
                result.check_returncode()
                observations(result.stdout.decode('utf-8', 'replace'), model, fw)
                record['runs'][label] = {'sha256': sha(result.stdout), 'exitCode': result.returncode,
                                         'rescSha256': sha(resc)}
    record['summary'] = summarize(folder, record)
    (folder / 'capture.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    return record['summary']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, help='Directory for two original REPL files and SVD.gz')
    parser.add_argument('--fetch', action='store_true', help='Download missing pinned platform inputs')
    parser.add_argument('--firmware', type=Path, default=Path('examples/stm32/firmware'))
    parser.add_argument('--renode', type=Path, help='Path to the 1.17.1 executable')
    parser.add_argument('--repeat', type=int, default=3)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--review', type=Path, help='Verify an existing capture offline')
    mode.add_argument('--inputs-only', action='store_true', help='Check inputs without executing Renode')
    mode.add_argument('-o', '--output', type=Path, help='New capture directory')
    args = parser.parse_args()
    if args.fetch and not args.sources:
        parser.error('--fetch requires --sources')
    if args.review:
        record = json.loads((args.review / 'capture.json').read_text(encoding='utf-8'))
        if args.sources and {k: sha(v) for k, v in inputs(args).items()} != record['localSha256']:
            raise ValueError('local platform or firmware differs from capture')
        result = summarize(args.review, record)
        if result != record['summary']:
            raise ValueError('saved summary does not match raw observations')
    else:
        if not args.sources or (args.output and (not args.renode or args.repeat < 1)):
            parser.error('require --sources and, for collection, --renode and positive --repeat')
        files = inputs(args)
        result = {k: sha(v) for k, v in files.items()} if args.inputs_only else collect(args, files)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
