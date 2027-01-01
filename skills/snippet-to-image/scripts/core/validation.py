"""Resolve both entry points with the same per-view rules. Only V2 can prune defaults."""
from ..apps import catalog
from .presentation import document_target
from .manifest import DATABASE, EDITOR, EXPLICIT_CLEAR, GUI_PRESENTATION, MODES, SOURCES, TAB_NAMES, is_grid


_PROMPT = {'shell', 'username', 'hostname', 'cwd'}


def _units(fields):
    if is_grid(fields) or fields.get('mysql_table'):
        return ('line+cell' if fields.get('layout') else 'cell', 'record')
    return ('line', 'line')


class Validation:
    """Discard inapplicable defaults while reporting explicit conflicts with their origin."""

    def __init__(self, values, item=None, *, app=False):
        self.values = values
        self.merging = item is not None
        self.app = app or not self.merging
        self.item = item if self.merging else values
        self.preset, self.view, self.spec = catalog.resolve(values)
        self.query = self.spec.query if self.spec else None
        self.layout = values.get('layout')
        self.paired = bool(self.spec and self.spec.log_frame and EDITOR.intersection(values))

    def field(self, key):
        label = 'app' if key == 'preset' and self.app else key
        if not self.merging:
            return ('--plugin.' if key in ('app', 'json') else '--') + label.replace('_', '-')
        return f'{"item" if key in self.item else "defaults"}.{label}'

    def exclude(self, keys, reason):
        for key in list(self.values):
            if key not in keys:
                continue
            if key not in self.item:
                self.values.pop(key)
            elif self.values[key] is not False:
                raise ValueError(f'{self.field(key)} {reason}')

    def _check_sql(self):
        values, field = self.values, self.field
        results = values.get('result', ())
        if (self.layout and not results) or (results and not self.layout and not self.query):
            key = 'layout' if self.layout else 'result'
            raise ValueError(f'{field(key)} requires both layout and result')
        saved = self.query and self.query.from_catalog and values.get('catalog_file')
        if (self.layout or results) and not SOURCES.intersection(values) and not saved:
            raise ValueError(f'{field("result")} requires a SQL source. Supply input, text or sql_file or set layout:null')
        if 'sql_file' not in values:
            if 'output_dir' in values:
                raise ValueError(f'{field("output_dir")} requires sql_file. Specify output instead')
            if len(results) > 1 and not (self.query and self.query.multiple):
                raise ValueError(f'{field("result")} requires sql_file for multiple paths')
        elif not (self.layout or self.view in (None, 'editor') or (self.query and self.query.splitter)):
            raise ValueError(f'{field("sql_file")} requires an editor or query-result. Replace or clear sql_file')
        if self.layout and not (self.spec and (self.spec.panel_flag or self.query)):
            raise ValueError(f'{field("layout")} conflicts with {field("view")}. Set layout:null to cancel the pair')

    def _view_spec(self):
        preset, view = self.preset, self.view
        if not view:
            return None
        theme = self.values.get('theme')
        if not self.spec:
            style = self.field('preset' if preset else 'theme') if preset or theme else 'generic style'
            key = 'view' if 'view' in self.values else catalog.DATABASE_VIEWS.get(view, 'view')
            raise ValueError(f'{self.field(key)} {view} conflicts with {style}. Specify a compatible app')
        return self.spec

    def _view_options(self, spec):
        values = self.values
        options = set(spec.options) if spec else set()
        if spec and 'ui_os' not in self.item and values.get('ui_os') not in spec.platforms:
            values.pop('ui_os', None)
        # Never silently discard a real transcript or source just because the view changed.
        for key, reason in EXPLICIT_CLEAR.items():
            if key in values and key not in options:
                reset = f', set {key}:null to remove it' if self.merging else ''
                raise ValueError(f'{self.field(key)} {reason}{reset}')
        if 'frame' in values and values['frame'] not in (spec.frames if spec else ('none',)):
            self.exclude({'frame'}, 'is unsupported by this view')
        self.exclude(catalog.VIEW_OPTIONS - options, 'is not supported by this view')
        if spec and spec.template:
            blocked = {'max_columns', 'split_lines'}
            if 'mysql_table' not in spec.modes:
                blocked.add('mysql_table')
            if not spec.line_numbers:
                blocked.add('line_numbers')
            self.exclude(blocked, 'is unsupported by this GUI')
        else:
            self.exclude(GUI_PRESENTATION - {'region', 'annotations'}, 'requires a GUI view')
            if 'region' in values and not document_target(values['region']):
                self.exclude({'region'}, 'requires a GUI target or a document region')
            if any(not document_target(mark.target) for mark in values.get('annotations', ())):
                self.exclude({'annotations'}, 'requires a GUI target or a document region')
        if spec:
            version = catalog.REGISTRY.versions.get(self.preset)
            if version and values.get('ui_version', version) != version:
                self.exclude({'ui_version'}, f'conflicts with {self.preset}')
            for keys, reason in spec.restrictions(values):
                self.exclude(keys, reason)
            # Prefer a view's precise explanation over a generic mode conflict.
            incompatible = {k for k in MODES if not spec.accepts_mode(k, self.layout, self.paired)}
            self.exclude(incompatible, f'conflicts with {self.field("view")} {spec.view}')

    def _tabs(self, spec):
        values = self.values
        for active, tabs in TAB_NAMES.items():
            if spec and spec.external_tabs and tabs not in values:
                continue
            if active in values and values[active] > len(values.get(tabs, '').split(',')):
                if tabs in self.item and active not in self.item:
                    values.pop(active)
                else:
                    raise ValueError(f'{self.field(active)} exceeds the number of {tabs}')

    def _format(self, spec):
        values = self.values
        sql = 'sql_file' in values and not (self.query and self.query.literal)
        if (self.layout and not self.query) or sql:
            self.exclude({'plain_text', 'ansi', 'mysql_table'}, 'conflicts with SQL input')
            if not self.layout:
                self.exclude(DATABASE, 'requires layout with sql_file')
        grid = spec and spec.has_grid(values)
        formatted = (spec and spec.panel_flag) or values.get('mysql_table')
        if formatted or sql:
            self.exclude({'decode_escapes', 'command'}, 'conflicts with formatted data or SQL input')
        if spec and not spec.prompt:
            self.exclude({'command'}, 'requires a system terminal')
        if 'command' not in values:
            self.exclude(_PROMPT, 'requires command')
        if not grid:
            self.exclude({'select_cell'}, 'requires a result grid')
        if not self.paired and (values.get('ansi') or values.get('plain_text') or
                                (formatted and not self.layout and not self.query)):
            self.exclude({'lexer'}, 'requires code or a query-result layout')

    def resolve(self, defaults=None):
        self._check_sql()
        spec = self._view_spec()
        self._view_options(spec)
        self._tabs(spec)
        self._format(spec)
        if defaults is not None:
            for key, before, after in zip(('max_columns', 'split_lines'), _units(defaults), _units(self.values)):
                if key not in self.item and before != after:
                    self.values.pop(key, None)
        return self.preset, spec
