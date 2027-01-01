"""Immutable request. Option groups are flat at the CLI/manifest boundary."""
from dataclasses import dataclass, fields
from pathlib import Path

from scripts.plugins.discovery import active
from scripts.plugins.lifecycle import scoped
from scripts.plugins.options import option_groups


@scoped
def request_type():
    groups = option_groups(active(), __name__)
    # The dataclass MRO has one default per name. Select the owner's default
    # when two independent providers use different types for a short name.
    defaults = {}
    for group in groups:
        for owner, names in getattr(group, 'cli_owners', {}).items():
            defaults.setdefault(owner, {}).update((f.name, f.default) for f in fields(group) if f.name in names)

    @dataclass(frozen=True, kw_only=True)
    class Request(*groups):
        index: int | None = None
        base: Path = Path('.')
        origins: tuple[tuple[str, str], ...] = ()

        @classmethod
        def from_values(cls, values, *, origins=None, index=None, base=Path('.')):
            from ..apps.catalog import app_name
            options = defaults.get(app_name(values.get('preset')), {}).copy()
            options.update((key, tuple(value) if isinstance(value, list) else value) for key, value in values.items())
            sources = origins if origins is not None else dict.fromkeys(values, 'cli')
            return cls(index=index, base=base, origins=tuple(sorted(sources.items())), **options)

        def origin(self, name):
            return dict(self.origins).get(name)

        def supplied(self):
            return {key: getattr(self, key) for key, _ in self.origins}

    Request.__qualname__ = 'Request'
    return Request


def __getattr__(name):
    if not name.startswith('__'):
        request = request_type()
        if name == 'Request':
            return request
        for group in request.__bases__:
            if group.__name__ == name:
                return group
    raise AttributeError(name)
