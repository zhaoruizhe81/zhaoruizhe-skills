"""在空目录构建并独立回读四键八灯的 220 Ω、330 Ω 和原版复测工程。"""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose import cli
from proteus_compose.pipeline import digest, dump

EXAMPLE = ROOT / 'examples/e1_key'
DEVICES = {'U1': 'AT89C51', 'Y1': 'CRYSTAL', 'C1': 'CAP', 'C2': 'CAP',
           **{f'K{i}': 'BUTTON' for i in range(1, 5)},
           **{f'LED{i}': 'LED-GREEN' for i in range(1, 9)},
           **{f'R{i}': 'RES' for i in range(1, 13)}}
EXPECTED = {f'R{i}.VALUE': ['220', '330'] for i in range(1, 9)}


def snapshot(components, nets):
    terminals, devices, fields = {}, {}, {}
    for ref, c in components:
        if ref in terminals or ref in devices:
            raise ValueError(f'重复位号 {ref}')
        if c['kind'] == 'terminal':
            terminals[ref] = '@' + c['device']
            continue
        devices[ref] = c['device']
        for key in ('device', 'kind', 'part'):
            fields[f'{ref}.{key}'] = c[key]
        fields.update({f'{ref}.{k}': v for k, v in c['properties'].items()})

    # 终端位号由回读器重新分配，保留终端类型及每个网络的全部端点。
    connections = Counter()
    for net in nets:
        supply = net['supply'] if 'supply' in net else {
            'POWER': 'VCC', 'GROUND': 'GND', 'SIGNAL': None}[net['type'].split()[0]]
        pins = sorted(terminals.get(p.split('.', 1)[0], p) for p in net['pins'])
        connections[(supply or 'SIGNAL', *pins)] += 1
    return devices, fields, connections


def changes(before, after):
    return {k: [before.get(k), after.get(k)] for k in before.keys() | after.keys()
            if before.get(k) != after.get(k)}


def diff(before, after, *, declared_only=False):
    _, left, old = before
    _, right, new = after
    # DSN 还包含库默认属性。跨版本比较时保留这些属性。
    if declared_only:
        right = {k: right.get(k) for k in left}
    result = changes(left, right)
    if old != new:
        result['nets'] = {'removed': sorted((old - new).elements()),
                          'added': sorted((new - old).elements())}
    return result


def inspect(project):
    from core.project_inspector import ProteusProjectInspector

    model = json.loads(project.with_suffix('.resolved.json').read_text(encoding='utf-8'))
    actual = ProteusProjectInspector().inspect_pdsprj(project, strict=True)
    return {'resolved': snapshot(model['components'].items(), model['nets']),
            'readback': snapshot(((c.ref, vars(c)) for c in actual.components), actual.reconstructed_nets)}


def accept(out, report, *, snapshots=False):
    source = EXAMPLE / 'manifest.json'
    firmware = EXAMPLE / 'firmware/e1_key.hex'
    report['sourceHexSha256'] = digest(firmware)
    revised = out / '330/input/manifest.json'
    (revised.parent / 'firmware').mkdir(parents=True)
    manifest = json.loads(source.read_text(encoding='utf-8'))
    lights = next(m for m in manifest['modules'] if m['type'] == 'led_bar')
    lights['resistanceOhm'] = 330
    dump(revised, manifest)
    shutil.copyfile(firmware, revised.parent / 'firmware/e1_key.hex')

    errors = report['errors']
    for case, path in [('220', source), ('330', revised), ('repeat', source)]:
        project = out / case / 'e1_key.pdsprj'
        run = report['runs'][case] = {'project': str(project.relative_to(out))}
        args = ['compose', str(path), '-o', str(project)]
        if snapshots:
            args.append('--snapshots')
        code = cli.main(args)
        if code:
            errors.append(f'{case} compose 退出码 {code}')
            return code
        for suffix in ('.preview.png', '.report.json'):
            if not project.with_suffix(suffix).stat().st_size:
                raise ValueError(f'{case} 产物为空 {suffix}')
        if snapshots:
            run['snapshots'] = {kind: digest(project.with_suffix(f'.{kind}.json'))
                                for kind in ('electrical', 'scene')}
            if case == 'repeat' and run['snapshots'] != report['runs']['220']['snapshots']:
                errors.append('原版快照重复生成不一致')
        run['hexSha256'] = digest(project.with_suffix('.hex'))
        if run['hexSha256'] != report['sourceHexSha256']:
            errors.append(f'{case} HEX 摘要不符')
        views = inspect(project)
        run['resolvedToReadback'] = diff(views['resolved'], views['readback'], declared_only=True)
        if run['resolvedToReadback']:
            errors.append(f'{case} 回读与模型不一致')
        if case == '220':
            baseline = views
        for name, view in views.items():
            devices, fields, nets = view
            info = run[name] = {'componentCount': len(devices), 'netCount': nets.total(),
                                'deviceDiff': changes(DEVICES, devices)}
            if info['deviceDiff'] or not nets or fields.get('U1.PROGRAM') != firmware.name:
                errors.append(f'{case} {name} 器件、网络或固件引用异常')
            if case != '220':
                info['diffFrom220'] = diff(baseline[name], view)
                if info['diffFrom220'] != (EXPECTED if case == '330' else {}):
                    errors.append(f'{case} {name} 与 220 差异不符')
    return int(bool(errors))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('build'))
    parser.add_argument('--snapshots', action='store_true', help='同时导出并比较电气与场景快照')
    args = parser.parse_args(argv)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error(f'请指定空目录，保留已有结果 {out}')
    report = {'runs': {}, 'errors': []}
    try:
        code = accept(out, report, snapshots=args.snapshots)
    except Exception as exc:
        report['errors'].append(f'{type(exc).__name__}: {exc}')
        code = 2
    report['exitCode'] = code
    dump(out / 'acceptance.json', report)
    print(out / 'acceptance.json', *report['errors'], sep='\n')
    return code


if __name__ == '__main__':
    sys.exit(main())
