"""Read registered capabilities and inspect the local rendering environment."""
import importlib.metadata
import platform
import shutil
import sys
import warnings
from datetime import datetime
from pathlib import Path


def capabilities(preset=None):
    from scripts.apps.catalog import ALL_SPECS, DEFAULT_VIEWS, REGISTRY, app_name
    from scripts.apps.surfaces import SURFACES
    from scripts.arguments import app_frame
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
        framed = REGISTRY.framed.get((spec.app, spec.view)) is spec
        frame = app_frame(spec.frames) if framed else spec.default_frame(False)
        row = dict(app=spec.app, view=spec.view, engine=spec.engine, frames=spec.frames, framed=framed,
                   platforms=spec.platforms, options=spec.options, default_frame=frame,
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
            row['with_editor'] = frame if framed else spec.default_frame(True)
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
            result['options'] = len(make_parser().option_specs)
            result['fonts'] = _fonts()
            if gui:
                result['gui'] = _gui()
        except (ImportError, OSError, RuntimeError, ValueError, UserWarning) as exc:
            errors.append(str(exc).splitlines()[0])
    if errors:
        result['install'] = 'python3 -m pip install -r requirements.txt'
        result['browser_install'] = 'python3 -m playwright install chromium'
    return result
