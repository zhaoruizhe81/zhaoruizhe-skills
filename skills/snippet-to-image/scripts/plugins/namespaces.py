"""Index private fields without merging unrelated providers' declarations."""
from dataclasses import fields

from .lifecycle import scoped


@scoped
def sections():
    from ..core.request import request_type
    return {group: group.cli_heading for group in request_type().__bases__}


def owners(group, key):
    # A shared built-in group can publish a different subset to each consumer.
    return tuple(app for app, keys in getattr(group, 'cli_owners', {}).items() if key in keys)


@scoped
def _index():
    unique, local, repeated = {}, {}, set()
    for group in sections():
        for entry in fields(group):
            if entry.name in unique:
                repeated.add(entry.name)
            unique[entry.name] = entry
            for owner in owners(group, entry.name):
                local.setdefault(owner, {})[entry.name] = entry
    for key in repeated:
        del unique[key]
    return unique, local


@scoped
def private_names(app):
    return frozenset(_index()[1].get(app, ()))


@scoped
def fields_for(app=None):
    """Keep legacy unique spellings. Resolve overloaded fields only for their owner."""
    unique, local = _index()
    return {**unique, **local.get(app, {})}


def qualify(app, namespace, spelling):
    if app and app != namespace:
        raise ValueError(f'{spelling} 属于插件 {namespace}，当前软件是 {app}')
    return namespace


def qualified_flag(app, key):
    return f'--{app}.' + key.replace('_', '-')
