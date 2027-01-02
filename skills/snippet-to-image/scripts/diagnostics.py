"""Read registered capabilities and inspect the local rendering environment."""
import importlib.metadata
import platform
import shutil
import sys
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
        if spec.trim_assets:
            row['trim_assets'] = spec.trim_assets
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
                          provider=p.data.get('provider', 'configure'), builtin=p.builtin,
                          requires=p.data.get('requires', {}), components=p.data.get('components', []),
                          resources=p.data.get('resources', []), component_versions=p.data.get('component_versions', {}))
               for p in active() if p.id in apps}
    return dict(plugins=plugins, presets=presets, views=views, templates=surfaces,
                document_targets=[*DOCUMENT_TARGETS, 'line-N'] if any('document' in v for v in views) else [],
                suffixes={k: v for k, v in REGISTRY.suffixes.items() if v in apps},
                implicit_views={k: v for k, v in REGISTRY.implicit.items() if v in apps})


def _fonts():
    from scripts.fonts import FontSet, check_fontconfig

    check_fontconfig()
    return {char: FontSet(char, None, 16, strict_glyphs=True).for_char(char).getname()[0]
            for char in ('M', '中', '│')}


def _configuration_issue(issue):
    return issue['stage'] == 'discovery' or (issue['stage'] == 'state' and issue['id'] == '@state')


def plugin_health(failed=()):
    from scripts.plugins.discovery import report

    snapshot = report()
    issues = [issue.as_dict() for issue in snapshot.issues if not issue.disabled]
    issues.extend(failed)
    # A rejected external directory can share the ID of a working built-in.
    failed_paths = {issue['path'] for issue in issues}
    grouped = {}
    for issue in issues:
        if component := issue.get('component'):
            key = component, issue['error']
            grouped.setdefault(key, dict(component=component, error=issue['error'], hint=issue['hint'],
                                         affected=[]))['affected'].append(issue['id'])
    return dict(healthy=sorted(p.id for p in snapshot.active if str(p.path) not in failed_paths),
                quarantined=sorted(i['id'] for i in issues if not _configuration_issue(i)),
                disabled=sorted(snapshot.disabled), issues=issues, component_issues=list(grouped.values()))


def _document_size(gui, **data):
    from scripts.core.plan import make_plans
    from scripts.core.request import Request
    from scripts.engines.browser import RenderPage
    from scripts.engines.document import layout_pages

    req = Request(output=Path('unused.png'), **data)
    number, block = next(layout_pages(next(make_plans(req))))
    with gui.render(RenderPage(number, None, block, req)) as image:
        if min(image.size) <= 1:
            raise ValueError('文档渲染结果为空')
        return image.size


def _window_page(plugin):
    from scripts.apps.catalog import app_name
    from scripts.core.plan import make_plans
    from scripts.engines.browser import RenderPage
    from scripts.plugins.runtime import sample_request

    # Resolving a sample can already invoke its target's hooks.
    sample = plugin.data.get('sample', {})
    if app_name(sample.get('preset', sample.get('app', plugin.id))) != plugin.id:
        raise ValueError('试绘样例须选择本插件的窗口')
    req = sample_request(plugin)
    plan = next(make_plans(req))
    template = plan.spec.template
    if not template or plan.spec.app != plugin.id:
        raise ValueError('试绘样例须选择本插件的窗口')
    return RenderPage(None, template, template.configure(plan, clock=datetime.now), req)


def _gui():
    from scripts.apps.surfaces import SURFACES
    from scripts.engines.browser import Browser
    from scripts.plugins.discovery import Issue, active

    report = dict(templates=len(SURFACES))
    with Browser() as gui:
        report['text'] = _document_size(gui, text='中文 OK', theme='light')
        report['chromium'] = gui.browser.version
        for plugin in active():
            if not plugin.builtin:
                continue
            try:
                if 'grid' not in report and plugin.data.get('layout_view'):
                    report['grid'] = _document_size(gui, text='id,name\n1,中文', grid=True, preset=plugin.id)
                if 'plugin' not in report and any(not v.get('document') for v in plugin.data['views']):
                    with gui.render(_window_page(plugin)) as image:
                        image.load()
                        report.update(test_image=image.size, plugin=plugin.id)
                if 'grid' in report and 'plugin' in report:
                    break
            except (Exception, SystemExit) as exc:
                issue = Issue(id=plugin.id, path=plugin.path, builtin=True, stage='gui', disabled=False,
                              error=str(exc) or type(exc).__name__, hint=f'运行 snip plugin test {plugin.id} 检查试绘样例')
                report.setdefault('issues', []).append(issue.as_dict())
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
            from scripts.fonts import fresh_font_cache
            result['options'] = len(make_parser().option_specs)
            with fresh_font_cache():
                result['fonts'] = _fonts()
                if gui:
                    result['gui'] = _gui()
        except (ImportError, OSError, RuntimeError, ValueError, UserWarning) as exc:
            errors.append(str(exc).splitlines()[0])
    if errors:
        result['install'] = 'python3 -m pip install -r requirements.txt'
        result['browser_install'] = 'python3 -m playwright install chromium'
    result['plugins'] = plugin_health(result.get('gui', {}).pop('issues', ()))
    for item in result['plugins']['component_issues']:
        names = item['affected']
        errors.append(f"共享组件故障  {item['error']}\n  影响 {len(names)} 个插件  {'、'.join(names)}\n"
                      f"  建议  {item['hint']}")
    for issue in result['plugins']['issues']:
        if 'component' in issue:
            continue
        source = '内置' if issue['builtin'] else '外接'
        title = '插件配置异常' if _configuration_issue(issue) else f'已隔离{source}插件'
        errors.append(f"{title} {issue['id']}  阶段 {issue['stage']}  路径 {issue['path']}\n"
                      f"  错误  {issue['error']}\n  建议  {issue['hint']}")
    return result
