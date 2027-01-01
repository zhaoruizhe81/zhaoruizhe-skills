"""Immutable request. Option groups are flat at the CLI/manifest boundary."""
from dataclasses import dataclass
from pathlib import Path

from scripts.plugins.discovery import active
from scripts.plugins.options import option_groups


# Publish generated classes by name for pickle and the legacy core.options exports.
_groups = option_groups(active(), __name__)
globals().update({group.__name__: group for group in _groups})


# Direct bases define CLI section order. Dataclasses collect fields in reverse MRO.
@dataclass(frozen=True, kw_only=True)
class Request(*_groups):
    index: int | None = None
    base: Path = Path('.')
    origins: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_values(cls, values, *, origins=None, index=None, base=Path('.')):
        options = {key: tuple(value) if isinstance(value, list) else value for key, value in values.items()}
        sources = origins if origins is not None else dict.fromkeys(values, 'cli')
        return cls(index=index, base=base, origins=tuple(sorted(sources.items())), **options)

    def origin(self, name):
        return dict(self.origins).get(name)

    def supplied(self):
        return {key: getattr(self, key) for key, _ in self.origins}
