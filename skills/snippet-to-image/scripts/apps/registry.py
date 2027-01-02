"""Provider contract shared by registration, manifest indexing and rendering."""
from dataclasses import dataclass
from typing import Callable


WORKBENCH = ('workspace', 'session', 'none')
TABS = ('width', 'tabs', 'active_tab')
CODE = ('lexer', 'plain_text')
LOG = ('ansi', 'plain_text')


@dataclass(frozen=True)
class QueryInput:
    """Saved results and statement boundaries accepted by a query view."""
    splitter: Callable | None = None
    multiple: bool = False
    from_catalog: bool = False
    literal: bool = False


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
    platforms: tuple[str, ...] = ('windows',)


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
    assets: tuple[str, ...] = ()
    modes: tuple[str, ...] = ()
    query: QueryInput | None = None
    grid: bool | Callable = False
    panel_flag: str | None = None
    line_numbers: bool = False
    isolated_source: bool = False
    alternate_inputs: tuple[str, ...] = ()
    trim_assets: tuple[str, ...] = ()

    def has_grid(self, values):
        return self.grid(values) if callable(self.grid) else self.grid

    def accepts_mode(self, key, layout, paired):
        if key == 'lexer' and (paired or (layout and self.panel_flag)):
            return True
        return key == self.panel_flag or key in self.modes

    def retains_view(self, key, layout, paired):
        # A transcript flag still targets a terminal. Its own rules may reject it.
        return (self.view == 'terminal' and key in (*LOG, 'mysql_table')) or self.accepts_mode(key, layout, paired)

    @property
    def engine(self):
        return 'browser'

    @property
    def platforms(self):
        return self.template.platforms if self.template else ('windows', 'linux', 'macos')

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
        self.versions = {}
        self.suffixes = {}
        self.implicit = {}
        self.applications = set()

    def add(self, spec, *, framed=False):
        key = (spec.app, spec.view)
        index = self.framed if framed else self.views
        if key in index or not spec.frames or spec.app in self.aliases:
            raise ValueError(f'duplicate or invalid view: {key}')
        if framed and (key not in self.views or set(self.views[key].frames) & set(spec.frames)):
            raise ValueError(f'framed alternative requires distinct frames: {key}')
        index[key] = spec

    def application(self, app, *, default=None, aliases=(), inherit=None, versions=None,
                    suffixes=(), implicit=()):
        if app in self.applications or app in self.aliases or not any(a == app for a, _ in self.views):
            raise ValueError(f'duplicate or unknown application: {app}')
        versions = versions or {}
        for alias in (*aliases, *versions):
            if alias in self.aliases or any(a == alias for a, _ in self.views) or alias in self.applications:
                raise ValueError(f'duplicate preset alias: {alias}')
        if len(set(aliases) | versions.keys()) != len(aliases) + len(versions):
            raise ValueError(f'duplicate preset alias for {app}')
        if len(set(suffixes)) != len(suffixes) or len(set(implicit)) != len(implicit):
            raise ValueError(f'duplicate input inference for {app}')
        for suffix in suffixes:
            if suffix in self.suffixes or not suffix.startswith('.') or suffix != suffix.lower() or not default:
                raise ValueError(f'duplicate or invalid input suffix: {suffix}')
        for view in implicit:
            if view in self.implicit or (app, view) not in self.views:
                raise ValueError(f'duplicate or unknown implicit view: {view}')
        if default is not None:
            if (app, default) not in self.views:
                raise ValueError(f'unregistered default: {app} {default}')
            self.defaults[app] = default
        self.applications.add(app)
        self.versions.update(versions)
        self.suffixes.update(dict.fromkeys(suffixes, app))
        self.implicit.update(dict.fromkeys(implicit, app))
        for alias in (*aliases, *versions):
            self.aliases[alias] = app
            if default is not None:
                self.defaults[alias] = default
        if inherit:
            self.inheritance[app] = inherit
