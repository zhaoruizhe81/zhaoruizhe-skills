"""Multi-controller manifests, pinned program bindings and native publication."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil

from . import pipeline as p
from .arm_image import load_arm_image
from .multi_manifest import connections, is_v3, load_manifest, validate_v3
from .profiles import profile_for
from .stm32 import add_system, oscillator


def _program(node):
    return Path(node['firmware']).name


def _bindings(data):
    return {n['ref']: dict(program=_program(n), sha256=n['firmwareSha256'], profile=n['profile'],
                           package=n['package'], device=n['device'], origin=f'/nodes/{i}')
            for i, n in enumerate(data['nodes'])}


def firmware(data, directory, *, adjacent=False):
    """Check bytes per node even for a shared image with different capacity limits."""
    result = _bindings(data)
    for node in data['nodes']:
        ref = node['ref']
        info = result[ref]
        path = directory / (info['program'] if adjacent else node['firmware'])
        label = f"{info['origin']}/firmware ({ref}, {path})"
        if (adjacent and path.is_symlink()) or not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError(f'{label}: 路径越界或相邻文件是链接')
        if not path.is_file():
            raise FileNotFoundError(f'{label}: 缺少固件文件')
        raw = path.read_bytes()
        actual = sha256(raw).hexdigest()
        if actual != info['sha256']:
            raise ValueError(f"{label}: SHA-256 预期 {info['sha256']}，实际 {actual}")
        profile = profile_for({'mcu': node})
        try:
            image = load_arm_image(raw, path.suffix, profile)
        except ValueError as exc:
            raise ValueError(f'{label}: {exc}') from exc
        info.update(imageBytes=len(image), programBytes=profile['programBytes'],
                    firstAddress=min(image), lastAddress=max(image), status='pass')
    return result


def _copy(data, src, dest, *, adjacent=False):
    copied = set()
    for node in data['nodes']:
        name = _program(node)
        if name not in copied:
            source = src / (name if adjacent else node['firmware'])
            with source.open('rb') as original, (dest / name).open('xb') as target:
                shutil.copyfileobj(original, target)
            copied.add(name)
    return firmware(data, dest, adjacent=True)


def _check_parts(data, by_ref):
    bindings = _bindings(data)
    for node in data['nodes']:
        ref = node['ref']
        item = bindings[ref]
        device, properties = by_ref.get(ref, (None, {}))
        expected = {'PROGRAM': item['program'], 'PACKAGE': item['package'], 'OSC': oscillator(node),
                    'VDD': 'VCC', 'device': item['device']}
        if node['device'] == 'STM32F103C8':
            expected['CLOCK_SCALE'] = 'Off'
        actual = dict(properties, device=device)
        for key, value in expected.items():
            if value != actual.get(key):
                raise ValueError(f"{item['origin']} {ref}.{key} 预期 {value!r}，实际 {actual.get(key)!r}")
    extra = {ref for ref, (_, props) in by_ref.items() if 'PROGRAM' in props} - bindings.keys()
    if extra:
        raise ValueError(f'存在清单未声明的 PROGRAM 位号 {sorted(extra)}')


def check_sdf_bindings(data, sdf):
    """Check per-node program names even when all networks match."""
    from .instruments import _parse_sdf
    _check_parts(data, _parse_sdf(sdf)[1])


def check_bindings(data, project):
    """Read both DSN and CDB before accepting a project for measurement."""
    from .injection import _read
    extracted, _ = _read(project, p.digest(project))
    by_ref = {part['ref']: (part['device'], part['properties']) for part in extracted['components']}
    if len(by_ref) != len(extracted['components']):
        raise ValueError('工程存在重复位号')
    _check_parts(data, by_ref)
    power = extracted['power']
    if (any(power['bindings'].get(name) != 'VCC/VDD' for name in ('VCC', 'VDD')) or
            power['rails'].get('VCC/VDD') != '3.3,POWER' or power['bindings'].get('VSS') != 'GND'):
        raise ValueError('/vccRail: 工程供电与共用 3V3 声明不符')
    firmware(data, project.parent, adjacent=True)
    return extracted


def preflight(args, report):
    """Optional --manifest gate for inject/run/wave. Keep their replay keys intact."""
    source = args.manifest.resolve()
    data = p.check(report, 'syntax', lambda: load_manifest(source))
    project = args.project.absolute()
    result = p.check(report, 'binding', lambda: check_bindings(data, project))
    report['nodeBindings'] = dict(manifestSha256=p.digest(source), projectSha256=result['source']['sha256'],
                                  nodes=_bindings(data))


def _component(spec):
    if 'package' not in spec:
        return spec
    return dict(spec, properties=dict(spec.get('properties', {}), PACKAGE=spec['package']))


def build_circuit(data):
    from .expansion import ManifestSchematic
    sch = ManifestSchematic(dict(data, mcu=data['nodes'][0]))
    sch.stub_len_grids = data.get('layout', {}).get('stubLengthGrids', sch.stub_len_grids)
    # Explicit endpoints are resolved against their own profiles, including the peer's.
    for i, node in enumerate(data['nodes']):
        sch.origin = f'/nodes/{i}'
        add_system(sch, node, _program(node), offset=node['at'], prefix=node['prefix'])
    for i, spec in enumerate(data.get('components', [])):
        sch.origin = f'/components/{i}'
        sch.add_component(_component(spec))
    sch.add_connections(connections(data, numbers=True))
    sch.check_positions()
    return sch


def electrical(data, sch):
    from . import snapshots as s
    from .signals import CircuitMap
    # Reuse pin, library and rail extraction, then validate each package with its own
    # single-node view. Peer GPIOs are identified by pad number, never by this node's aliases.
    raw = s.electrical(dict(data, mcu=data['nodes'][0]), sch, sch.origins)
    names = {tuple(sorted(map(str, n.pins))): n.name for n in sch.nets if not n.is_power and not n.is_ground}
    for net in raw['nets']:
        key = tuple(net['pins'])
        if key in names:
            net['name'] = names[key]
    wiring = connections(data, numbers=True)
    parts = raw['components']
    for i, node in enumerate(data['nodes']):
        ref = node['ref']
        view = dict(wiring, mcu=node, vccRail=data['vccRail'],
                    components=[_component(spec) for spec in data.get('components', [])])
        try:
            CircuitMap(view).verify(dict(raw, components={**parts, ref: dict(parts[ref], origin='/mcu')}))
        except (KeyError, ValueError) as exc:
            raise ValueError(f'/nodes/{i} ({ref}) 快照核对失败，{exc}') from exc
    fields = {k: raw[k] for k in ('name', 'libraries', 'components', 'nets')}
    fields.update(manifest=data, inputs=dict(raw['inputs'], manifest=s.fingerprint(data)))
    return s.seal('electrical', designId=s.fingerprint(fields), **fields)


def _verify(args, data, sch, run, report):
    from . import verify
    from .net_targets import check_sdf
    project = args.project.absolute()
    copy = run / project.name
    originals = {project.name: report['inputs']['project']}
    originals.update({_program(n): n['firmwareSha256'] for n in data['nodes']})
    try:
        p.check(report, 'firmwareCopy', lambda: _copy(data, project.parent, run, adjacent=True))
        shutil.copyfile(project, copy)
        if p.digest(copy) != originals[project.name]:
            raise ValueError('验证副本与工程摘要不符')
        report['readback'] = p.check(report, 'readback', lambda: p.readback(copy, sch))
        extracted = p.check(report, 'binding', lambda: check_bindings(data, copy))
        verify.desktop(copy, sch, report, frames=args.frames)
        sdf = copy.with_suffix('.SDF')
        p.check(report, 'rawSdf', lambda: check_sdf(sdf, copy.name, extracted))
        p.check(report, 'sdfBindings', lambda: check_sdf_bindings(data, sdf))
        report['rawCounts'] = extracted['counts']
        p.check(report, 'firmwareAfter', lambda: firmware(data, run, adjacent=True))
    finally:
        report['originalsUnchanged'] = all((project.parent / name).is_file() and
                                           p.digest(project.parent / name) == sha for name, sha in originals.items())
        if not report['originalsUnchanged']:
            raise ValueError('验证期间工程或固件原件发生变化')


def execute(args, report, run):
    source = args.manifest.resolve()
    data = p.check(report, 'syntax', lambda: load_manifest(source))
    report['inputs']['manifest'] = p.digest(source)
    report['nodes'] = _bindings(data)
    if getattr(args, 'syntax_only', False):
        return
    if args.command != 'snapshot':
        report['nodes'] = p.check(report, 'firmware', lambda: firmware(data, source.parent))
        report['inputs']['firmware'] = {r: b['sha256'] for r, b in report['nodes'].items()}
    if args.command == 'verify':
        if args.project.suffix.lower() != '.pdsprj':
            raise ValueError('需要 .pdsprj 工程文件')
        checked = p.check(report, 'binding', lambda: check_bindings(data, args.project.absolute()))
        report['inputs']['project'] = checked['source']['sha256']
    p.check(report, 'library', lambda: p.environment(report, args.command == 'compose', with_firmware='arm'))
    sch = p.check(report, 'expand', lambda: build_circuit(data))
    elec = None
    if args.command == 'snapshot' or getattr(args, 'snapshots', False):
        elec = p.check(report, 'snapshot', lambda: electrical(data, sch))
        report['designId'] = elec['designId']
    if args.command == 'snapshot':
        from .offline import export
        return export(args, report, sch, elec)
    if args.command == 'verify':
        return _verify(args, data, sch, run, report)
    model = p.resolved({'schemaVersion': 2}, sch, sch.origins)
    model.update(schemaVersion=3, nodes=data['nodes'], bindings=report['nodes'])
    if args.command == 'validate':
        return
    if args.command != 'compose' or args.output.suffix.lower() != '.pdsprj':
        raise ValueError('compose -o 需要指定 .pdsprj 文件')
    output = args.output.absolute()
    stage = run / 'stage'
    stage.mkdir()
    p.check(report, 'firmwareCopy', lambda: _copy(data, source.parent, stage))
    p.generate(stage, output, None, sch, model, report, elec)
    checked = p.check(report, 'binding', lambda: check_bindings(data, stage / output.name))
    report['rawCounts'] = checked['counts']
    p.check(report, 'publish', lambda: p.publish(stage, output, report, args.replace, sch))
