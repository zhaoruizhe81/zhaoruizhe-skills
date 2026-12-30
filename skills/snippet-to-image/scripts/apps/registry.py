"""Explicit registrations. No discovery from the filesystem or user input."""
from dataclasses import dataclass
from typing import Callable


WORKBENCH = ('workspace', 'session', 'none')
TABS = ('width', 'tabs', 'active_tab')


@dataclass(frozen=True)
class Template:
    name: str
    folder: str
    function: str
    configure: Callable
    defaults: Callable
    selector: str = '#workspace'
    min_width: int = 240
    paginate: Callable | None = None


@dataclass(frozen=True)
class ViewSpec:
    app: str | None
    view: str
    template: Template | None = None
    frames: tuple[str, ...] = ('none',)
    options: tuple[str, ...] = ()
    prompt: bool = False
    allow_empty: bool = False
    external_tabs: bool = False
    log_frame: str | None = None
    rules: Callable | None = None
    validate: Callable | None = None
    binary: Callable | None = None

    @property
    def engine(self):
        return 'browser' if self.template else 'pillow'

    @property
    def platforms(self):
        return ('windows',) if self.template else ('windows', 'linux', 'macos')

    def default_frame(self, has_editor):
        return self.frames[0] if has_editor or not self.log_frame else self.log_frame

    def restrictions(self, values):
        """Same reason for a CLI error, explicit V2 conflict, or pruning a default."""
        if self.rules:
            if 'frame' not in values:
                paired = any(values.get(k) is not None for k in ('editor_input', 'editor_text'))
                values = dict(values, frame=self.default_frame(paired))
            yield from self.rules(self.view, values)


class Registry:
    def __init__(self):
        self.views = {}
        self.framed = {}
        self.defaults = {}
        self.aliases = {}
        self.inheritance = {}

    def add(self, spec, *, framed=False):
        key = (spec.app, spec.view)
        index = self.framed if framed else self.views
        if key in index or not spec.frames:
            raise ValueError(f'duplicate or invalid view: {key}')
        if framed and (key not in self.views or set(self.views[key].frames) & set(spec.frames)):
            raise ValueError(f'framed alternative requires distinct frames: {key}')
        index[key] = spec

    def application(self, app, *, default=None, aliases=(), inherit=None):
        if default is not None:
            if (app, default) not in self.views:
                raise ValueError(f'unregistered default: {app} {default}')
            self.defaults[app] = default
        for alias in aliases:
            if alias in self.aliases:
                raise ValueError(f'duplicate preset alias: {alias}')
            self.aliases[alias] = app
            if default is not None:
                self.defaults[alias] = default
        if inherit:
            self.inheritance[app] = inherit
