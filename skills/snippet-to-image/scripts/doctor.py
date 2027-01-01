#!/usr/bin/env python3
"""Inspect a local installation. Only --gui launches an offline browser."""
import argparse
import importlib.metadata
import json
import platform
import shutil
import sys
import warnings
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from scripts import __version__


def capabilities(preset=None):
    from scripts.apps.catalog import ALL_SPECS, DEFAULT_VIEWS, REGISTRY, app_name
    from scripts.apps.surfaces import SURFACES
    from scripts.core.presentation import DOCUMENT_TARGETS
    from scripts.plugins.discovery import active
    from scripts.presets import PRESETS

    names = sorted(set(PRESETS) | set(DEFAULT_VIEWS))
    if preset and preset not in names:
        raise ValueError(f'未知预设 {preset}，可选 {", ".join(names)}')
    if preset:
        names = [preset]
    apps = {app_name(name) for name in names}
    views = []
    for spec in ALL_SPECS:
        if preset and spec.app not in apps:
            continue
        row = dict(app=spec.app, view=spec.view, engine=spec.engine, frames=spec.frames,
                   platforms=spec.platforms, options=spec.options, default_frame=spec.default_frame(False),
                   assets=spec.assets, modes=spec.modes, allow_empty=spec.allow_empty, prompt=spec.prompt,
                   grid='conditional' if callable(spec.grid) else spec.grid)
        if spec.panel_flag:
            row['panel_flag'] = spec.panel_flag
        if spec.alternate_inputs:
            row['alternate_inputs'] = spec.alternate_inputs
        if spec.query:
            row['query'] = dict(multiple_results=spec.query.multiple, sql_file=bool(spec.query.splitter),
                                from_catalog=spec.query.from_catalog, literal=spec.query.literal)
        if spec.log_frame:
            row['with_editor'] = spec.default_frame(True)
        if spec.template:
            row['template'] = spec.template.folder
            row['min_width'] = spec.template.min_width
            row['line_numbers'] = spec.line_numbers
        else:
            row['document'] = True
        views.append(row)
    templates = {row['template'] for row in views if 'template' in row}
    surfaces = {key: dict(ui_version=s.version, locales=s.locales, targets=list(s.targets))
                for key, s in SURFACES.items() if key in templates}
    for key, values in surfaces.items():
        if SURFACES[key].alternatives:
            values['ui_versions'] = SURFACES[key].versions
            if preset in REGISTRY.versions:
                values['ui_version'] = REGISTRY.versions[preset]
                values['ui_versions'] = (values['ui_version'],)
    presets = {name: dict(app=app_name(name), default_view=DEFAULT_VIEWS.get(name, 'auto')) for name in names}
    for name in presets.keys() & REGISTRY.versions.keys():
        presets[name]['ui_version'] = REGISTRY.versions[name]
    plugins = {p.id: dict(name=p.data['name'], version=p.version, api_version=p.data['api_version'],
                          builtin=p.builtin, requires=p.data.get('requires', {}), components=p.data.get('components', []))
               for p in active() if p.id in apps}
    return dict(plugins=plugins, presets=presets, views=views, templates=surfaces,
                document_targets=[*DOCUMENT_TARGETS, 'line-N'] if any('document' in v for v in views) else [],
                suffixes={k: v for k, v in REGISTRY.suffixes.items() if v in apps},
                implicit_views={k: v for k, v in REGISTRY.implicit.items() if v in apps})


def _fonts():
    from scripts.fonts import FontSet

    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='Missing glyph.*')
        return {char: FontSet(char, None, 16).for_char(char).getname()[0] for char in ('M', '中', '│')}


def _gui():
    from scripts.apps.surfaces import SURFACES
    from scripts.core.plan import make_plans
    from scripts.core.request import Request
    from scripts.engines.browser import Browser, RenderPage
    from scripts.engines.document import layout_pages
    from scripts.plugins.discovery import active
    from scripts.plugins.runtime import sample_request

    report = dict(templates=len(SURFACES))
    with Browser() as gui:
        if active():
            req = sample_request(active()[0])
            plan = next(make_plans(req))
            template = plan.spec.template
            with gui.render(RenderPage(None, template, template.configure(plan, clock=datetime.now), req)) as image:
                image.load()
                report.update(test_image=image.size, plugin=plan.spec.app)
        samples = [('text', dict(text='中文 OK'))]
        if any(p.data.get('layout_view') for p in active()):
            samples.append(('grid', dict(text='id,name\n1,中文', grid=True)))
        for name, data in samples:
            req = Request(output=Path('unused.png'), **data)
            number, block = next(layout_pages(next(make_plans(req))))
            with gui.render(RenderPage(number, None, block, req)) as image:
                if min(image.size) <= 1:
                    raise ValueError(f'{name} 渲染结果为空')
                report[name] = image.size
        report['chromium'] = gui.browser.version
        return report


def inspect(gui=False):
    errors = []
    result = dict(python=platform.python_version(), platform=platform.system(), packages={}, errors=errors)
    if sys.version_info < (3, 10):
        errors.append('需要 Python 3.10 或更高版本')
    packages = ['Pillow', 'Pygments', 'rich', 'fonttools', 'wcwidth', 'playwright', 'markdown-it-py']
    for package in packages:
        try:
            result['packages'][package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            errors.append(f'缺少 {package}')
    for command in ('fc-match', 'fc-list'):
        if not shutil.which(command):
            errors.append(f'缺少 {command}，请安装 Fontconfig')
    if not errors:
        try:
            from scripts.cli import make_parser
            result['options'] = len(make_parser().option_specs) + 1
            result['fonts'] = _fonts()
            if gui:
                result['gui'] = _gui()
        except (ImportError, OSError, RuntimeError, ValueError, UserWarning) as exc:
            errors.append(str(exc).splitlines()[0])
    if errors:
        result['install'] = 'python3 -m pip install -r requirements.txt'
        result['browser_install'] = 'python3 -m playwright install chromium'
    return result


def main(argv=None, *, prog=None, parser_class=argparse.ArgumentParser):
    parser = parser_class(prog=prog, description=__doc__, allow_abbrev=False)
    parser.add_argument('--version', action='version', version=__version__)
    parser.add_argument('--gui', action='store_true', help='Check Chromium, templates and an offline screenshot')
    parser.add_argument('--json', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true', help='List available presets and views')
    mode.add_argument('--preset', help='Describe one preset and its named capture targets')
    args = parser.parse_args(argv)
    result = dict(version=__version__, **inspect(args.gui))
    if (args.list or args.preset) and not result['errors']:
        try:
            result.update(capabilities(args.preset))
        except ValueError as exc:
            result['errors'].append(str(exc))
    result['ok'] = not result['errors']
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"snippet-to-image {__version__}  Python {result['python']}  {result['platform']}")
        for name in ('packages', 'fonts', 'gui'):
            if name in result:
                print('  '.join(f'{key}={value}' for key, value in result[name].items()))
        for name, info in result.get('presets', {}).items():
            views = [f"{v['view']}({','.join(v['frames'])})" for v in result['views'] if v['app'] == info['app']]
            print(f"{name}  默认 {info['default_view']}  {' '.join(views)}")
        if args.preset:
            if result.get('document_targets'):
                print('文档区域  ' + ', '.join(result['document_targets']))
            for key, surface in result.get('templates', {}).items():
                versions = surface.get('ui_versions', [surface['ui_version']])
                print(f"{key}  {' / '.join(versions)}  {', '.join(surface['locales'])}")
                print('可选区域  ' + ', '.join(surface['targets']))
        for error in result['errors']:
            print(error, file=sys.stderr)
        for key in ('install', 'browser_install'):
            if key in result:
                print(result[key], file=sys.stderr)
    return int(not result['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
