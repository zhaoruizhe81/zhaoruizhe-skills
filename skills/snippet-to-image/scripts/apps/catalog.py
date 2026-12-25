"""Supported application views. Importing the catalog never starts a renderer."""
from dataclasses import dataclass
from typing import Callable

from . import eclipse, idea, jupyter, navicat, xshell
from .navicat import DATABASE_VIEWS


XSHELL_OPTIONS = ('right_input', 'right_text', 'clock', 'tabs', 'right_tabs', 'active_tab',
                  'right_active_tab', 'focus', 'split', 'width', 'rows', 'box', 'right_box')
ALIASES = {'navicat-dark': 'navicat', 'vscode-light': 'vscode', 'vscode-dark': 'vscode'}
DEFAULT_VIEWS = {'xshell': 'terminal', 'eclipse': 'editor', 'jupyter': 'notebook'}


def app_name(preset):
    return ALIASES.get(preset, preset)


def infer_notebook(path, view, theme, literal):
    if view == 'notebook' or (not view and not theme and not literal and path and path.suffix.lower() == '.ipynb'):
        return 'jupyter'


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

    @property
    def engine(self):
        return 'browser' if self.template else 'pillow'

    @property
    def platforms(self):
        return ('windows',) if self.template else ('windows', 'linux', 'macos')

    def default_frame(self, has_editor):
        if self.app == 'eclipse' and self.view in ('run', 'debug') and not has_editor:
            return 'session'
        return self.frames[0]


_CONTENT = {
    None: ('editor', 'terminal'), 'vscode': ('editor', 'terminal'), 'idea': ('editor', 'terminal'),
    'pycharm': ('editor', 'terminal', 'run'), 'devcpp': ('run',), 'keil': ('build',),
    'python-idle': ('editor', 'terminal'), 'cmd': ('terminal',), 'powershell': ('terminal',),
    'ubuntu': ('terminal',), 'mysql': ('terminal',), 'navicat': ('editor', *DATABASE_VIEWS),
}
VIEWS = {(app, view): ViewSpec(app, view, prompt=view == 'terminal' and app not in ('mysql', 'python-idle'))
         for app, views in _CONTENT.items() for view in views}
VIEWS['xshell', 'terminal'] = ViewSpec(
    'xshell', 'terminal', Template('Xshell', 'xshell', 'renderXshell', xshell.configuration,
                                   lambda req: (1440, 20) if xshell.dual(req) else (1024, 16)),
    ('session', 'none'), XSHELL_OPTIONS, prompt=True)
VIEWS['navicat', 'terminal'] = ViewSpec(
    'navicat', 'terminal', Template('Navicat', 'navicat', 'renderNavicat', navicat.console, lambda req: (600, 13)),
    ('none', 'session'), ('width',))

_EDITOR = ('width', 'tabs', 'active_tab')
_QUERY = Template('Navicat Query', 'navicat/query', 'renderNavicatQuery', navicat.query,
                  lambda req: (1160, 14), min_width=640)
_IDEA = Template('IntelliJ IDEA', 'idea', 'renderIdea', idea.configuration,
                 lambda req: (1080, 14), min_width=480)
_DB_OPTIONS = (*_EDITOR, 'connection', 'database', 'tables')
_JAVA_OPTIONS = (*_EDITOR, 'project', 'project_tree', 'current_line', 'breakpoints')
_RUN_OPTIONS = (*_JAVA_OPTIONS, 'editor_input', 'editor_text', 'run_name')
_ECLIPSE = Template('Eclipse', 'eclipse', 'renderEclipse', eclipse.configuration,
                    lambda req: (1920, 16), min_width=480)
_WORKBENCH = ('workspace', 'session', 'none')
VIEWS['jupyter', 'notebook'] = ViewSpec(
    'jupyter', 'notebook', Template('Jupyter Notebook', 'jupyter', 'renderJupyter', jupyter.configuration,
                                  lambda req: (1120, 14), min_width=360, paginate=jupyter.pages),
    _WORKBENCH, ('width', 'cells', 'active_cell', 'split_cells', 'notebook_name', 'execution_count', 'cell_output'))
VIEWS['eclipse', 'project'] = ViewSpec(
    'eclipse', 'project', Template('Eclipse Package Explorer', 'eclipse', 'renderEclipse', eclipse.configuration,
                                   lambda req: (480, 16)), ('session', 'none'), ('width', 'project', 'project_tree'))
VIEWS['eclipse', 'editor'] = ViewSpec('eclipse', 'editor', _ECLIPSE, _WORKBENCH, _JAVA_OPTIONS)
VIEWS['eclipse', 'run'] = ViewSpec('eclipse', 'run', _ECLIPSE, _WORKBENCH, _RUN_OPTIONS)
VIEWS['eclipse', 'debug'] = ViewSpec('eclipse', 'debug', _ECLIPSE, _WORKBENCH, (*_RUN_OPTIONS, 'variable'))
VIEWS['idea', 'project'] = ViewSpec(
    'idea', 'project', Template('IntelliJ IDEA Project', 'idea', 'renderIdea', idea.configuration,
                                lambda req: (472, 13)), options=('width', 'project', 'project_tree'))
VIEWS['navicat', 'query'] = ViewSpec('navicat', 'query', _QUERY, ('workspace', 'session', 'none'),
                                     (*_DB_OPTIONS, 'active_result'))
for _view in ('run', 'debug'):
    VIEWS['idea', _view] = ViewSpec('idea', _view, _IDEA, ('session', 'workspace', 'none'), _RUN_OPTIONS)

# The unframed editor already has a pixel-compatible Pillow implementation.
_FRAMED_EDITORS = {
    'idea': ViewSpec('idea', 'editor', _IDEA, ('session', 'workspace'), _JAVA_OPTIONS),
    'navicat': ViewSpec('navicat', 'editor', _QUERY, ('session', 'workspace'), _DB_OPTIONS),
}
VIEW_OPTIONS = frozenset(key for spec in (*VIEWS.values(), *_FRAMED_EDITORS.values()) for key in spec.options)
VIEW_NAMES = tuple(dict.fromkeys(view for _, view in VIEWS))


def has_view(preset, view):
    return (app_name(preset), view) in VIEWS


def lookup(preset, view, frame=None):
    app = app_name(preset)
    if view == 'editor' and app in _FRAMED_EDITORS and frame in _FRAMED_EDITORS[app].frames:
        return _FRAMED_EDITORS[app]
    if (app, view) not in VIEWS:
        allowed = ', '.join(name for software, name in VIEWS if software == app)
        raise ValueError(f'{preset or "generic"} does not support --view {view} (available: {allowed})')
    return VIEWS[app, view]
