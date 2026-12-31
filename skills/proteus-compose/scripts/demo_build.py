"""Clean CubeMX / ARMCC5 rebuild and offline verification of both demo controllers."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples.demo.firmware.tools import wire
from examples.demo.firmware.tools.wire import NODES, check, paths
from proteus_compose.arm_image import load_arm_image
from proteus_compose.toolchain import _profile, _stop

SOURCE = ROOT / 'examples/demo/firmware'
PROFILE = _profile('STM32F401CCU6')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(root):
    inputs = [root / 'App' / f for f in wire.APP]
    wire.check_app(root / 'App')
    boards = {}
    for name in NODES:
        ioc, project = paths(root, name)
        boards[name] = wire.check_ioc(ioc, name)
        wire.check_project(project, name)
        inputs.extend([ioc, project])
    hashes = {}
    for path in inputs:
        data = path.read_bytes().replace(b'\r\n', b'\n')
        check(data.strip(), f'Empty input {path}')
        hashes[path.relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()
    return {'inputsLF': hashes, 'boards': boards}


def run(cmd, cwd, console):
    options = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
    with console.open('xb') as stream:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stream,
                                stderr=subprocess.STDOUT, **options)
        try:
            code = proc.wait(timeout=180)
        except BaseException:
            if proc.poll() is None:
                _stop(proc)
            raise
    if code != 0:
        raise OSError(f'{cmd[0]} exited {code}, see {console.parent}')


def generate(cube, out, name):
    # Generate into a separate tree. Only the rewired project can enter the compiler tree.
    ioc, project = paths(out / 'work/cube', name)
    ioc.parent.mkdir(parents=True)
    shutil.copyfile(paths(out / 'work', name)[0], ioc)
    check(re.fullmatch(r'[A-Za-z0-9_./:\\-]+', str(ioc)), 'CubeMX needs a short ASCII output path without spaces')
    script = ioc.parent / 'generate.txt'
    script.write_text(f'config load {ioc}\nproject generate noFirmwareDownload\nexit\n', encoding='ascii')
    run([cube.parent / 'jre/bin/java.exe', '--add-exports=java.desktop/sun.awt=ALL-UNNAMED',
         '--add-opens=java.desktop/java.awt=ALL-UNNAMED', '-jar', cube, '-q', script],
        cube.parent, out / f'{name}-cube.log')
    wire.check_ioc(ioc, name)
    main = (ioc.parent / 'Src/main.c').read_text(encoding='utf-8-sig')
    for assignment in ('SYSCLKSource = RCC_SYSCLKSOURCE_HSI', 'AHBCLKDivider = RCC_SYSCLK_DIV1',
                       'APB1CLKDivider = RCC_HCLK_DIV1', 'APB2CLKDivider = RCC_HCLK_DIV1',
                       'htim3.Init.Prescaler = 15', 'htim3.Init.Period = 999',
                       'huart1.Init.BaudRate = 115200', 'huart2.Init.BaudRate = 9600'):
        check(assignment + ';' in main, f'{name} CubeMX missing {assignment}')
    dest = paths(out / 'work', name)[1]
    shutil.copyfile(project, dest)
    wire.wire(dest, name)
    wire.check_project(dest, name)
    # Keep the two small generated inputs for replay even when work/ is discarded.
    shutil.copyfile(ioc, out / f'{name}-cube.ioc')
    shutil.copyfile(dest, out / f'{name}-wired.uvprojx')


def read_log(path, name):
    text = path.read_text(encoding='utf-8-sig', errors='replace')
    compiler = re.findall(r"Using Compiler '([^']+)'", text)
    check(len(compiler) == 1 and compiler[0].startswith('V5.'), f'{name} ARMCC5 compiler log')
    check(re.findall(r"Rebuild target '([^']+)'", text) == [name], f'{name} rebuild target')
    units = re.findall(r'^\s*(assembling|compiling) (.+?)\.\.\.\s*$', text, re.M)
    expected = [('assembling' if kind == '2' else 'compiling', f)
                for f, kind in wire.files(name).items() if kind != '5']
    check(sorted(units) == sorted(expected), f'{name} actual build units {units}')
    summary = re.findall(r'(\d+) Error\(s\),\s*(\d+) Warning\(s\)', text)
    check(summary == [('0', '0')] and 'FromELF: creating hex file' in text
          and f'{name}.axf" - 0 Error' in text, f'{name} incomplete or failed build log')
    return {'compiler': compiler[0], 'compiled': [f for _, f in units], 'logSha256': digest(path)}


def image(path, name):
    flash = load_arm_image(path.read_bytes(), '.hex', PROFILE)
    data = bytes(flash.get(i, 255) for i in range(min(flash), max(flash) + 1))
    for role in NODES:
        marker = f'{role.upper()} READY UART\r\n'.encode('ascii')
        check((marker in data) == (name == role), f'{name} unexpected UART startup identity')
    return flash


def evidence(out, cube):
    targets = {}
    for name, node in NODES.items():
        log = read_log(out / f'{name}-build.log', name)
        fw = out / f'{name}.hex'
        flash = image(fw, name)
        row = dict(log, node=node, program=fw.name, sha256=digest(fw), loadedBytes=len(flash),
                   scatter='App/link.sct', target=name)
        if cube:
            ioc, project = out / f'{name}-cube.ioc', out / f'{name}-wired.uvprojx'
            wire.check_ioc(ioc, name)
            wire.check_project(project, name)
            row['cube'] = {p.name: digest(p) for p in [ioc, project, out / f'{name}-cube.log']}
        targets[f'U{node}'] = row
    return targets


def build(out, uv4, cube=None, source=SOURCE):
    out = out.resolve()
    check(not out.is_relative_to(source.resolve()), 'Build outside the firmware source directory')
    report = inspect(source)
    out.mkdir(parents=True, exist_ok=False)
    work = out / 'work'
    for rel in report['inputsLF']:
        dest = work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, dest)
    check(inspect(work) == report, 'Inputs changed during copy')
    for name in NODES:
        if cube:
            generate(cube.resolve(), out, name)
        _, project = paths(work, name)
        objects = project.parent / name
        objects.mkdir()
        log = out / f'{name}-build.log'
        run([uv4.resolve(), '-r', project, '-t', name, '-o', log], project.parent, work / f'{name}-uv4.log')
        read_log(log, name)
        flash = image(objects / f'{name}.hex', name)
        axf = load_arm_image((objects / f'{name}.axf').read_bytes(), '.axf', PROFILE)
        check(flash == axf, f'{name} AXF/HEX mismatch')
    for name in NODES:
        shutil.copyfile(paths(work, name)[1].parent / name / f'{name}.hex', out / f'{name}.hex')
    report.update(cubemx=bool(cube), targets=evidence(out, bool(cube)))
    (out / 'build.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return report


def check_binding(project, targets):
    from proteus_compose.injection import _read
    sheet, _ = _read(project)
    for ref, row in targets.items():
        devices = [part for part in sheet['components'] if part['ref'] == ref]
        check(len(devices) == 1 and devices[0]['device'] == 'STM32F401CC', f'{ref} device')
        props = devices[0]['properties']
        check(props.get('PROGRAM') == row['program'] and props.get('OSC') == '0', f'{ref} PROGRAM or HSI')
        check(digest(project.parent / row['program']) == row['sha256'], f'{ref} firmware digest')


def review(out, source=SOURCE):
    saved = json.loads((out / 'build.json').read_text(encoding='utf-8'))
    check(isinstance(saved, dict) and isinstance(saved.get('cubemx'), bool), 'Invalid build.json')
    cube = saved['cubemx']
    expected = dict(inspect(source), cubemx=cube, targets=evidence(out, cube))
    check(saved == expected, f'Inputs, build logs or bindings differ from {out / "build.json"}')
    return expected


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Check repository inputs only')
    mode.add_argument('--review', type=Path, help='Directory containing build.json and native logs')
    mode.add_argument('-o', '--out', type=Path, help='New directory for both clean builds')
    cli.add_argument('--uv4', type=Path, help='UV4.exe')
    cli.add_argument('--cubemx', type=Path, help='STM32CubeMX.exe to regenerate both MDK projects first')
    cli.add_argument('--compare', type=Path, help='Another build directory to review and compare')
    cli.add_argument('--project', type=Path, help='Verify PROGRAM and adjacent HEX in a .pdsprj')
    args = cli.parse_args(argv)
    if bool(args.out) != bool(args.uv4) or (args.cubemx and not args.out):
        cli.error('Use --uv4 with -o, optionally adding --cubemx')
    if args.check and (args.compare or args.project):
        cli.error('Use --compare or --project with --review or -o')
    try:
        if args.check:
            report = inspect(SOURCE)
        else:
            report = review(args.review) if args.review else build(args.out, args.uv4, args.cubemx)
            if args.compare:
                check(not args.compare.samefile(args.review or args.out), 'Use two distinct build directories')
                other = review(args.compare)
                for ref, row in report['targets'].items():
                    check(row['sha256'] == other['targets'][ref]['sha256'], f'{ref} rebuild differs')
            if args.project:
                check_binding(args.project, report['targets'])
        print(json.dumps(report.get('targets', report['boards']), indent=2))
        return 0
    except (ValueError, ET.ParseError, FileExistsError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
