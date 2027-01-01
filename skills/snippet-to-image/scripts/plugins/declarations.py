"""Compile the public parts of Python registrations into portable plugin metadata."""
import re
from dataclasses import fields

from scripts.apps.registry import Registry
from .discovery import load_module

GENERATED = ('views', 'aliases', 'versions', 'default', 'implicit', 'suffixes', 'inherit',
             'surfaces', 'document', 'components', 'compat_group')


def view_data(spec, *, framed=False):
    result = {'view': spec.view}
    if framed:
        result['framed'] = True
    template = spec.template
    if template:
        result['template'] = dict(name=template.name, folder=template.folder, function=template.function,
                                  min_width=template.min_width)
        if template.paginate:
            result['template']['paginate'] = True
    else:
        result['document'] = True
    for field in fields(spec):
        key = field.name
        value = getattr(spec, key)
        if key in ('app', 'view', 'template') or value == field.default:
            continue
        if key == 'query':
            result[key] = {f.name: True for f in fields(value) if getattr(value, f.name)}
        elif callable(value):
            result[key] = 'hook'
        else:
            result[key] = list(value) if isinstance(value, tuple) else value
    return result


def registration(registry, name):
    if registry.applications != {name} or any(key != name for key, _ in registry.views):
        raise ValueError(f'{name}: entry must register only its own application')
    views = [view_data(spec) for spec in registry.views.values()]
    views.extend(view_data(spec, framed=True) for spec in registry.framed.values())
    data = dict(views=views, default=registry.defaults.get(name),
                aliases=[a for a in registry.aliases if a not in registry.versions],
                versions=registry.versions, implicit=list(registry.implicit), suffixes=list(registry.suffixes),
                inherit=bool(registry.inheritance))
    return {k: v for k, v in data.items() if v}


def describe(plugin, registry, surfaces, document):
    data = registration(registry, plugin.id)
    data['surfaces'] = {folder: dict(versions=list(spec.versions), locales=list(spec.locales), targets=spec.targets)
                        for folder, spec in surfaces.items()}
    components = set()
    for folder in surfaces:
        html = plugin.path.joinpath(*folder.split('/')[1:], 'index.html').read_text(encoding='utf-8')
        components.update(re.findall(r'''(?:src|href)=["'](?:\.\./)+((?:components|vendor)/[^"']+)["']''', html))
    data['components'] = sorted(components)
    if document:
        data['document'] = dict(order=plugin.data['document']['order'],
                                views_order=plugin.data['document'].get('views_order'),
                                presets=list(document.PRESETS), diagnostics=hasattr(document, 'diagnostic'),
                                system_fonts=hasattr(document, 'system_fonts'))
    return data


def compile_entry(plugin):
    """Read the typed registration once, preserving the plugin's own view order."""
    registry = Registry()
    document = load_module(plugin, 'document') if 'document' in plugin.data else None
    if document and hasattr(document, 'register'):
        document.register(registry)
    entry = load_module(plugin, plugin.data['entry'][:-3])
    entry.register(registry)
    surfaces = load_module(plugin, 'surface').SURFACES
    data = describe(plugin, registry, surfaces, document)
    # Keep the two historical aggregate imports usable without loading all providers.
    if hasattr(entry, 'SCENES'):
        data['compat_group'] = 'creative'
    elif hasattr(entry, 'register_cluster'):
        data['compat_group'] = 'bigdata'
    return registry, data
