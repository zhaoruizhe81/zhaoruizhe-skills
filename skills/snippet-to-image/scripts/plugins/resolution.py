"""Resolve healthy providers from declarations only, before Request or the GUI is loaded."""
from graphlib import CycleError, TopologicalSorter
from heapq import heappop, heappush

from .discovery import Issue, version_tuple
from .assets import ComponentError
from .schema import validate_declarations, validate_one


def _dependency(plugin, accepted):
    for name, minimum in plugin.data.get('requires', {}).items():
        target = accepted.get(name)
        if not target or version_tuple(target.version) < version_tuple(minimum):
            found = f'当前版本 {target.version}' if target else '未安装、已禁用或已隔离'
            return f'{plugin.id} requires {name} >= {minimum} ({found})'


def _reject(plugin, issues, stage, error):
    hint = {'dependency': '请检查依赖链，修复版本或取消循环引用后重试',
            'conflict': '请核对插件 ID、别名、视图路由和参数名，消除重复声明',
            'declaration': '请检查 plugin.json 和插件文件，或重新安装插件'}[stage]
    issues.append(Issue(plugin.id, plugin.path, plugin.builtin, stage, str(error), hint))


def resolve(plugins, issues):
    # Common case: no dependencies and no conflicts. Validate all options in one pass.
    if not any(p.data.get('requires') for p in plugins):
        try:
            validate_declarations(plugins)
            return tuple(plugins)
        except ValueError:
            pass

    pending = {p.id: p for p in plugins}
    graph = TopologicalSorter()
    for plugin in plugins:
        graph.add(plugin.id, *(dep for dep in plugin.data.get('requires', {}) if dep in pending))
    try:
        graph.prepare()
    except CycleError:
        # get_ready() still supplies every independent branch. Diagnose the rest below.
        pass

    accepted, claimed, ready = {}, {}, []
    while graph.is_active():
        for name in graph.get_ready():
            heappush(ready, (not pending[name].builtin, name))
        _, name = heappop(ready)
        plugin = pending.pop(name)
        if error := _dependency(plugin, accepted):
            _reject(plugin, issues, 'dependency', error)
        else:
            # A rejected provider must not reserve its names or contribute option groups.
            trial = claimed.copy()
            try:
                validate_one(plugin, accepted.values(), trial)
            except ComponentError as exc:
                issues.append(Issue(name, plugin.path, plugin.builtin, 'component', str(exc),
                                    '核对共享文件与 gui/components/manifest.json 中的接口版本和依赖',
                                    component=exc.component))
            except ValueError as exc:
                conflict = 'duplicate' in str(exc) or 'conflict' in str(exc)
                _reject(plugin, issues, 'conflict' if conflict else 'declaration', exc)
            else:
                accepted[name] = plugin
                claimed = trial
        graph.done(name)

    for plugin in pending.values():
        blocked = ', '.join(dep for dep in plugin.data['requires'] if dep in pending)
        _reject(plugin, issues, 'dependency', f'cyclic plugin dependency involving {plugin.id} → {blocked}')
    # Preserve the original UI/CLI order, independently of admission priority.
    return tuple(p for p in plugins if p.id in accepted)
