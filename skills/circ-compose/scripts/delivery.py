"""Select verified layouts and publish only files produced in this run."""

import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from verification import check


def choose_layout(raw, saved, spec, env, strategy, *, goals=None):
    import layout
    design = spec['design']
    eligible = design['kind'] == 'ram' and design['banks'] == 4 and design['lanes'] == 2
    strategies = layout.STRATEGIES if eligible else layout.general_strategies()
    if strategy != 'auto' and strategy not in strategies:
        raise ValueError(f'unknown layout {strategy!r}, choose auto or {list(strategies)}')
    choices = strategies if strategy == 'auto' else [strategy]
    if 'steps' not in spec and design['kind'] in ('ram', 'logic', 'counter', 'adder'):
        from testgen import generate
        spec['steps'] = generate(design)
    if 'steps' not in spec and strategy != 'layered':
        raise ValueError('layout comparison requires steps with independent expected outputs')
    results, accepted = {}, []
    for name in choices:
        directory = raw.parent / name
        directory.mkdir()
        candidate, normalized = directory / 'input.circ', directory / 'checked.circ'
        shutil.copyfile(raw, candidate)
        try:
            apply = layout.apply if eligible else layout.apply_general
            apply(candidate, name)
            report = check(candidate, normalized, spec.get('steps'), env, goals=goals)
            if strategy != 'layered' and (report['connectivity'] != 'passed' or report['simulation'] != 'passed'):
                raise ValueError('layout comparison requires verified connectivity and simulation')
        except (ValueError, RuntimeError, SystemExit) as exc:
            results[name] = {'rejected': str(exc)}
            continue
        stats = report['layout']
        score = (*layout.score(stats), stats['wireLength'])
        results[name] = {'score': score, 'metrics': stats, 'assertions': report['assertions']}
        accepted.append((score, name, normalized, report))
    if not accepted:
        raise ValueError(f'no valid layout: {results}')
    _, selected, winner, report = min(accepted, key=lambda item: item[0])
    winner.replace(saved)
    summary = {'accepted': len(accepted), 'attempted': len(choices),
               'status': 'compared' if len(accepted) > 1 else 'single-candidate'}
    return dict(report, selectedLayout=selected, candidates=results, layoutComparison=summary)


def check_destination(dest, extension):
    if dest.suffix.lower() != extension or os.path.lexists(dest):
        raise ValueError(f'choose a new {extension} path: {dest}')


def publish(files):
    """Hard-link from destination-local staging, rolling back only links we created."""
    from contextlib import ExitStack
    with ExitStack() as stack:
        staged = []
        for src, dest, extension in files:
            check_destination(dest, extension)
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = Path(stack.enter_context(TemporaryDirectory(dir=dest.parent))) / 'ready'
            shutil.copyfile(src, temp)
            staged.append((temp, dest))
        created = []
        try:
            for src, dest in staged:
                os.link(src, dest)
                created.append((src, dest))
        except OSError:
            for src, dest in reversed(created):
                if dest.exists() and dest.samefile(src):
                    dest.unlink()
            raise


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def write_rows(rows, out):
    with TemporaryDirectory() as temp:
        path = Path(temp) / 'rows.json'
        write_json(path, rows)
        publish([(path, out, '.json')])
    return {'output': str(out), 'steps': len(rows),
            'assertions': sum(len(r.get('expect', {})) for r in rows)}


def image_paths(folder, report, names):
    # Never interpret a circuit label from XML as a path. Prefix with a unique index.
    for index, name in enumerate(names, 1):
        if name not in report['circuits']:
            raise ValueError(f'unknown circuit {name}')
        slug = re.sub(r'[^\w-]+', '_', name)[:50]
        yield name, folder / f'{index:02d}-{slug}.png'


def render(saved, name, png):
    from logisim import jar
    jar.render_png(saved, name, png)
    with png.open('rb') as image:
        header = image.read(24)
        if len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR':
            raise ValueError(f'invalid PNG for {name}')
        image.seek(-8, 2)
        if image.read(4) != b'IEND':
            raise ValueError(f'incomplete PNG for {name}')


def archive(saved, spec, report, images, out):
    folder = saved.parent
    members = {'result.circ': saved, 'report.json': folder / 'report.json',
               'manifest.json': folder / 'manifest.json'}
    # Replaying a modified source must not depend on an external path or merge twice.
    if spec['design']['kind'] == 'source':
        spec = dict(spec, design={'kind':'source', 'file':'result.circ'})
    write_json(members['manifest.json'], spec)
    if 'steps' in spec:
        members['rows.json'] = folder / 'rows.json'
        write_json(members['rows.json'], spec['steps'])
    if 'coverageGoals' in report:
        members['coverage.json'] = folder / 'coverage.json'
        write_json(members['coverage.json'], report['coverageGoals'])
    report['images'] = {name: 'images/' + png.name for name, png in images.items()}
    members.update({report['images'][name]: png for name, png in images.items()})
    write_json(members['report.json'], report)
    bundle = folder / 'bundle.zip'
    with ZipFile(bundle, 'x', compression=ZIP_DEFLATED) as target:
        for name, path in members.items():
            target.write(path, name)
    with ZipFile(bundle) as target:
        if target.namelist() != list(members) or target.testzip() is not None:
            raise ValueError('archive member or CRC verification failed')
    publish([(bundle, out, '.zip')])
    return dict(report, output=str(out), members=list(members))


def deliver(args, spec, report, saved):
    files = []
    names = []
    main = args.circuit or report['main']
    if args.command == 'export':
        if args.images != 'none':
            names = report['circuits'] if args.images == 'all' else [main]
    elif args.command == 'render':
        names = report['circuits'] if args.all else [main]
    elif args.png:
        names = [main]
    images = dict(image_paths(saved.parent, report, names))
    for name, png in images.items():
        render(saved, name, png)
    if args.command == 'export':
        return archive(saved, spec, report, images, args.out)
    if args.command == 'render' and args.all:
        report['images'] = {name:str(args.out / png.name) for name, png in images.items()}
        files.extend((png, args.out / png.name, '.png') for png in images.values())
    elif images:
        dest = args.png or args.out
        report.update(png=str(dest), rendered=main)
        files.append((images[main], dest, '.png'))
    if args.command in ('compose', 'patch', 'layout'):
        report['output'] = str(args.out)
        files.append((saved, args.out, '.circ'))
    publish(files)
    return report
