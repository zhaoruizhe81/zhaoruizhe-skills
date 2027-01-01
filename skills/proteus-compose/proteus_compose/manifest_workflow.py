"""Manifest expansion, checks, snapshots and publication shared by CLI and MCP."""

from .evidence_io import digest


def execute(args, report, run):
    if args.command in ('check', 'render'):
        from .offline import consume
        return consume(args, report)
    from . import pipeline as p
    from .manifest import load_manifest
    source = args.manifest.resolve()
    if source.is_file():
        report['inputs']['manifest'] = digest(source)
    manifest = p.check(report, 'syntax', lambda: load_manifest(source))
    if getattr(args, 'syntax_only', False):
        return
    if manifest.get('schemaVersion') == 3:
        from . import multi
        return multi.execute(args, report, run)
    fw = None
    if 'mcu' not in manifest:
        report['checks']['firmware']['reason'] = '无 MCU，固件检查不适用'
    elif args.command != 'snapshot':
        fw = p.check(report, 'firmware', lambda: p.firmware(source, manifest))
        report['inputs']['firmware'] = digest(fw)
    from .stm32 import is_arm
    arm = is_arm(manifest)
    p.check(report, 'library', lambda: p.environment(report, args.command == 'compose',
                                                     with_firmware='arm' if arm else 'mcu' in manifest))
    from .circuit import build_circuit
    sch, origins = p.check(report, 'expand', lambda: build_circuit(manifest))
    elec = None
    if args.command == 'snapshot' or getattr(args, 'snapshots', False):
        from .snapshots import electrical
        elec = p.check(report, 'snapshot', lambda: electrical(manifest, sch, origins))
        report['designId'] = elec['designId']
    if args.command == 'snapshot':
        from .offline import export
        return export(args, report, sch, elec)
    model = p.resolved(manifest, sch, origins)
    if args.command == 'validate':
        return
    if args.command == 'verify':
        from .verify import verify
        verify(args.project.absolute(), fw, sch, run, report, frames=args.frames)
        return
    output = args.output.absolute()
    if output.suffix.lower() != '.pdsprj':
        raise ValueError('-o 需要指定 .pdsprj 文件')
    stage = run / 'stage'
    stage.mkdir()
    p.generate(stage, output, fw, sch, model, report, elec)
    p.check(report, 'publish', lambda: p.publish(stage, output, report, args.replace, sch))
