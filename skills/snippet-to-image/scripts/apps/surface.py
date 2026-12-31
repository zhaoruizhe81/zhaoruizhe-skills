"""Static GUI metadata keyed by template folder. Locales describe interface labels only.

Targets cover all views of a template. The current view, frame and content determine
which of them are visible. A missing target must never fall back to a user selector.
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Surface:
    version: str
    locales: tuple[str, ...]
    _targets: tuple[tuple[str, str], ...]
    alternatives: tuple[str, ...] = ()

    @property
    def versions(self):
        return (self.version, *self.alternatives)

    @property
    def targets(self) -> dict[str, str]:
        """Give callers a plain dictionary without exposing mutable registry state."""
        return dict(self._targets)


def surface(regions: dict[str, str], *, version='default', locales=('zh-CN',), alternatives=()) -> Surface:
    targets = {'workspace': '#workspace'}
    targets.update((name, f'#workspace {css}') for name, css in regions.items())
    return Surface(version, locales, tuple(targets.items()), alternatives)


JAVA_TARGETS = {
    'editor': '.editor', 'source': '.source', 'current-line': '.source-line.current',
    'active-tab': '.editor-tab.active', 'console': '.console', 'tool-window': '.tool-window',
}
CHAT_TARGETS = {
    'sidebar': '.sidebar', 'main': '.main', 'topbar': '.topbar', 'thread': '.thread',
    'composer': '.composer', 'draft': '.composer .draft', 'tools': '.composer .tools',
}
STUDIO_TARGETS = {
    'sidebar': '.sidebar', 'composer': '.composer', 'controls': '.controls',
    'generate-button': '.submit', 'first-record': '.record:first-of-type',
    'first-gallery': '.record:first-of-type .gallery',
}
