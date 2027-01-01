"""Export built-in declarations at build time and compose JSON options at startup."""
import math
import re
from collections import Counter
from dataclasses import fields, is_dataclass, make_dataclass
from importlib import import_module
from keyword import iskeyword
from pathlib import Path

from scripts.apps.database_options import DatabaseOptions
from scripts.apps.java_options import JavaOptions
from scripts.apps.network_options import NetworkOptions
from scripts.capabilities import SHARED_FIELDS
from scripts.core.options import (InputOptions, StyleOptions, TerminalOptions, WindowOptions,
                                  names, option, positions, selectors, strings)


# Section order is independent of both plugin discovery and view registration order.
_COMMON = ((10, InputOptions), (20, StyleOptions), (30, WindowOptions), (40, TerminalOptions),
           (60, DatabaseOptions), (70, JavaOptions), (110, NetworkOptions))
# Only these shared settings can be made conditional on a window view. An accidental
# claim on e.g. `text` or `output` would reject the option in every other application.
SHARED_VIEW_OPTIONS = frozenset(f.name for group in (DatabaseOptions, JavaOptions, NetworkOptions)
                                for f in fields(group)) - {'layout', 'result', 'select_cell'}
_TYPES = {'str': str | None, 'int': int | None, 'float': float | None, 'path': Path | None,
          'bool': bool, 'strings': tuple[str, ...]}
_PARSERS = {parser.__name__: parser for parser in (names, positions, selectors, strings)}


def _export_field(entry):
    meta = entry.metadata
    kind = next((key for key, annotation in _TYPES.items() if entry.type == annotation), None)
    if kind is None or entry.default != {'bool': False, 'strings': ()}.get(kind):
        raise ValueError(f'unsupported type or default for {entry.name}')
    result = {'name': entry.name, 'type': kind}
    for key in ('help', 'metavar', 'choices'):
        if value := meta['arg'].get(key):
            result[key] = list(value) if key == 'choices' else value
    for key in ('exclusive', 'aliases', 'bounds', 'tab_names', 'clear_explicitly'):
        if value := meta.get(key):
            result[key] = list(value) if isinstance(value, tuple) else value
    if parser := meta.get('parse'):
        if parser not in _PARSERS.values():
            raise ValueError(f'unsupported parser for {entry.name}')
        result['parse'] = parser.__name__
    return result


def _builtin_groups():
    # Build only. A group may also publish a field subset for other built-in views.
    from .discovery import GUI_ROOT, ID

    for path in sorted(GUI_ROOT.glob('*/options.py')):
        folder = path.parent.name
        if not ID.fullmatch(folder):
            continue
        module = import_module(f'gui.{folder}.options')
        for group in vars(module).values():
            if isinstance(group, type) and is_dataclass(group) and hasattr(group, 'cli_heading'):
                yield folder, group


def export_groups(folder: str) -> list[dict]:
    """Compile one built-in manifest. Discovery and Request never call this exporter."""
    result = []
    for source, group in _builtin_groups():
        subset = None
        if folder != source:
            subset = SHARED_FIELDS.get((source, folder, group.__name__))
            if subset is None:
                continue
            if not subset or set(subset) - {f.name for f in fields(group)}:
                raise ValueError(f'{source}: invalid options shared with {folder}')
        entries = [_export_field(f) for f in fields(group) if subset is None or f.name in subset]
        data = dict(name=group.__name__, heading=group.cli_heading,
                    order=getattr(group, 'cli_order', 1000), fields=entries)
        if subset is not None:
            data['shared'] = True
        result.append(data)
    return result


_FIELD_KEYS = {'name', 'type', 'help', 'metavar', 'aliases', 'choices', 'bounds', 'parse',
               'exclusive', 'clear_explicitly', 'tab_names'}
_RESERVED = ('help', 'batch', 'mode', 'base', 'index', 'origins', 'from_values', 'origin', 'supplied',
             'cli_heading', 'cli_group', 'cli_plugin', 'cli_owners')


def _field(data):
    if not isinstance(data, dict) or data.keys() - _FIELD_KEYS:
        raise ValueError(f'invalid option field {data!r}')
    attrs = data.copy()
    name = attrs.pop('name', None)
    if not isinstance(name, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', name) or iskeyword(name):
        raise ValueError(f'invalid option name {name!r}')
    kind = attrs.pop('type', 'str')
    if not isinstance(kind, str) or kind not in _TYPES:
        raise ValueError(f'{name}: invalid type {kind!r}')
    for key in ('help', 'metavar', 'exclusive', 'clear_explicitly', 'tab_names'):
        if key in attrs and (not isinstance(attrs[key], str) or not attrs[key].isprintable() or
                             (key != 'help' and not attrs[key].strip())):
            raise ValueError(f'{name}: invalid {key}')
    if 'help' in attrs:
        attrs['help'] = attrs['help'].replace('%', '%%')
    if 'exclusive' in attrs and attrs['exclusive'] not in ('source', 'output', 'colors', 'right', 'editor', 'mode'):
        raise ValueError(f'{name}: unknown exclusive group')
    if 'tab_names' in attrs and kind != 'int':
        raise ValueError(f'{name}: tab_names requires an integer')
    for key in ('choices', 'aliases'):
        if key not in attrs:
            continue
        values = attrs[key]
        if (not isinstance(values, list) or not values or
                not all(isinstance(v, str) and v and v.isprintable() for v in values) or len(set(values)) != len(values)):
            raise ValueError(f'{name}: invalid {key}')
        attrs[key] = tuple(values)
    if any(not re.fullmatch(r'[a-z][a-z0-9-]*', alias) for alias in attrs.get('aliases', ())):
        raise ValueError(f'{name}: invalid CLI alias')
    if 'choices' in attrs and (kind != 'str' or 'parse' in attrs):
        raise ValueError(f'{name}: choices require a string without a parser')
    if 'bounds' in attrs:
        bounds = attrs['bounds']
        if kind not in ('int', 'float') or not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError(f'{name}: invalid bounds')
        low, high = bounds
        numbers = (low,) if high is None else (low, high)
        if not all(type(n) is int or (kind == 'float' and type(n) is float and math.isfinite(n)) for n in numbers) or (
                high is not None and high < low):
            raise ValueError(f'{name}: invalid bounds')
        attrs['bounds'] = tuple(bounds)
    if kind == 'bool':
        if 'metavar' in attrs:
            raise ValueError(f'{name}: boolean flag has no metavar')
        attrs['default'] = False
    elif kind == 'strings':
        attrs['default'] = ()
        attrs.setdefault('parse', 'strings')
    elif kind != 'str':
        attrs['type'] = {'int': int, 'float': float, 'path': Path}[kind]
    if 'parse' in attrs:
        parser = attrs['parse']
        if parser not in {'str': ('positions', 'names'), 'strings': ('strings', 'selectors')}.get(kind, ()):
            raise ValueError(f'{name}: invalid parse function {parser!r} for {kind}')
        attrs['parse'] = _PARSERS[parser]
    return name, _TYPES[kind], option(**attrs)


def _declarations(plugins):
    groups = {}
    shared = []
    seen = set()
    for plugin in plugins:
        declarations = plugin.data.get('option_groups', [])
        if not isinstance(declarations, list):
            raise ValueError(f'{plugin.id}: option_groups must be a list')
        for data in declarations:
            if not isinstance(data, dict) or data.keys() - {'name', 'heading', 'order', 'fields', 'shared'}:
                raise ValueError(f'{plugin.id}: invalid option group {data!r}')
            name = data.get('name')
            if (not isinstance(name, str) or not re.fullmatch(r'[A-Z][A-Za-z0-9_]*', name) or
                    iskeyword(name) or name in ('Request', 'Path')):
                raise ValueError(f'{plugin.id}: invalid option group name {name!r}')
            heading = data.get('heading', name)
            if (type(data.get('order', 1000)) is not int or not isinstance(heading, str) or not heading.strip() or
                    not heading.isprintable() or not isinstance(data.get('fields'), list) or not data['fields']):
                raise ValueError(f'{plugin.id}: invalid option group {name}')
            if (plugin.id, name) in seen or any(cls.__name__ == name for _, cls in _COMMON):
                raise ValueError(f'{plugin.id}: duplicate option group {name}')
            seen.add((plugin.id, name))
            if 'shared' in data:
                if not plugin.builtin or data['shared'] is not True:
                    raise ValueError(f'{plugin.id}: shared is reserved for built-in option groups')
                shared.append((plugin, data))
            elif name in groups:
                raise ValueError(f'{plugin.id}: duplicate option group {name} from {groups[name][0].id}')
            else:
                groups[name] = plugin, data

    # A shared subset can stand alone or be satisfied by an identical built-in declaration.
    for plugin, data in shared:
        owner, full = groups.setdefault(data['name'], (plugin, data))
        if (not owner.builtin or any(data.get(key) != full.get(key) for key in ('heading', 'order')) or
                any(entry not in full['fields'] for entry in data['fields'])):
            raise ValueError(f"{plugin.id}: conflicting shared option group {data['name']} with {owner.id}")
    return groups


def _checked(plugins):
    reserved = {name.replace('_', '-'): 'reserved' for name in _RESERVED}
    for _, group in _COMMON:
        for field in fields(group):
            for flag in (field.name.replace('_', '-'), *field.metadata.get('aliases', ())):
                reserved[flag] = group.__name__
    # Built-ins share declarations and reserve their spellings. Each external provider
    # starts with the same host vocabulary, independent of other installed providers.
    scopes = {None: []}
    for plugin in plugins:
        scopes.setdefault(None if plugin.builtin else plugin.id, []).append(plugin)
    result = []
    builtins = _declarations(scopes.pop(None))
    result.extend(_check_fields(builtins, reserved))
    for providers in scopes.values():
        groups = _declarations(providers)
        if conflicts := groups.keys() & builtins.keys():
            raise ValueError(f'{providers[0].id}: duplicate option group {min(conflicts)}')
        result.extend(_check_fields(groups, reserved.copy()))
    return result


def _check_fields(groups, flags):
    for name, (plugin, data) in groups.items():
        try:
            entries = [_field(raw) for raw in data['fields']]
            for key, _, entry in entries:
                aliases = entry.metadata.get('aliases', ())
                if reserved := {'app', 'json'}.intersection(aliases):
                    raise ValueError(f'duplicate option --{min(reserved)} ({key}) conflicts with reserved flag')
                for flag in (key.replace('_', '-'), *aliases):
                    if flag in flags:
                        raise ValueError(f'duplicate option --{flag} ({key}) conflicts with {flags[flag]}')
                    flags[flag] = plugin.id
                tabs = entry.metadata.get('tab_names')
                if tabs and not any(k == tabs and t == (str | None) for k, t, _ in entries):
                    raise ValueError(f'{key}: invalid tab_names {tabs}')
        except ValueError as exc:
            raise ValueError(f'{plugin.id}: option group {name}: {exc}') from None
        yield plugin.id, data.get('order', 1000), name, data.get('heading', name), entries


def validate_groups(plugins):
    """Check one proposed enabled set without importing Request or consulting discovery."""
    _checked(plugins)


def option_names(plugins) -> frozenset[str]:
    """Canonical CLI/manifest fields for a proposed enabled set, without building Request."""
    names = {f.name for _, group in _COMMON for f in fields(group)}
    for _, _, _, _, entries in _checked(plugins):
        names.update(key for key, _, _ in entries)
    return frozenset(names)


def option_groups(plugins, module):
    """Return ordered Request bases. The caller publishes generated classes for pickle."""
    plugins = tuple(plugins)
    checked = _checked(plugins)
    counts = Counter(name for _, _, name, _, _ in checked)
    owners = {}
    for plugin in plugins:
        for data in plugin.data.get('option_groups', ()):
            owners.setdefault(data['name'], {})[plugin.id] = frozenset(f['name'] for f in data['fields'])
    groups = list(_COMMON)
    for owner, order, name, heading, entries in checked:
        public = owners[name]
        class_name = name
        if counts[name] > 1:
            # A leading underscore is outside the grammar for declared group names.
            class_name = f'_Group_{owner.encode().hex()}_{name}'
            public = {owner: public[owner]}
        attrs = dict(cli_heading=heading, cli_group=name, cli_plugin=owner, cli_owners=public)
        group = make_dataclass(class_name, entries, frozen=True, kw_only=True, namespace=attrs)
        group.__module__ = module
        groups.append((order, group))
    return tuple(group for _, group in sorted(groups, key=lambda item: item[0]))
