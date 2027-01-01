"""Check explicit values against one resolved view. Only V2 can prune defaults."""
from ..apps import catalog
from ..capabilities import database, ide, terminal
from ..capabilities.fields import GENERAL
from . import manifest
from .presentation import document_target


class Validation:
    """Discard inapplicable defaults while reporting explicit conflicts with their origin."""

    def __init__(self, values, item=None, *, app=False):
        self.values = values
        self.merging = item is not None
        self.app = app or not self.merging
        self.item = item if self.merging else values
        self.preset, self.view, self.spec = catalog.resolve(values)
        self.options = manifest.options_for(catalog.app_name(self.preset))
        self.paired = ide.paired(self.spec, values, self.options)

    def field(self, key):
        label = 'app' if key == 'preset' and self.app else key
        if not self.merging:
            return ('--plugin.' if key in ('app', 'json') else '--') + label.replace('_', '-')
        return f'{"item" if key in self.item else "defaults"}.{label}'

    def exclude(self, keys, reason, *, explicit_false=False):
        for key in list(self.values):
            if key not in keys:
                continue
            if key not in self.item:
                self.values.pop(key)
            elif explicit_false or self.values[key] is not False:
                raise ValueError(f'{self.field(key)} {reason}')

    def _view_options(self):
        values, spec = self.values, self.spec
        if self.view and not spec:
            style = self.field('preset') if self.preset else self.field('theme') if values.get('theme') else 'generic style'
            key = 'view' if 'view' in values else catalog.DATABASE_VIEWS.get(self.view, 'view')
            raise ValueError(f'{self.field(key)} {self.view} conflicts with {style}. Specify a compatible app')
        options = set(spec.options) if spec else set()
        if spec and 'ui_os' not in self.item and values.get('ui_os') not in spec.platforms:
            values.pop('ui_os', None)
        for key, reason in self.options.EXPLICIT_CLEAR.items():
            if key in values and key not in options:
                reset = f', set {key}:null to remove it' if self.merging else ''
                raise ValueError(f'{self.field(key)} {reason}{reset}')
        if 'frame' in values and values['frame'] not in (spec.frames if spec else ('none',)):
            self.exclude({'frame'}, 'is unsupported by this view')
        # An absent provider cannot turn its former view-only fields into global options.
        self.exclude(values.keys() - GENERAL - options, 'is not supported by this view', explicit_false=True)
        if spec and spec.template:
            blocked = {'max_columns', 'split_lines'}
            blocked.update(database.TABLE_MODES.difference(spec.modes))
            if not spec.line_numbers:
                blocked.add('line_numbers')
            self.exclude(blocked, 'is unsupported by this GUI')
        else:
            self.exclude(manifest.GUI_PRESENTATION - {'region', 'annotations'}, 'requires a GUI view')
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
            incompatible = {k for k in self.options.MODES if not spec.accepts_mode(k, values.get('layout'), self.paired)}
            self.exclude(incompatible, f'conflicts with {self.field("view")} {spec.view}')

    def _tabs(self):
        values = self.values
        for active, tabs in self.options.TAB_NAMES.items():
            if self.spec and self.spec.external_tabs and tabs not in values:
                continue
            if active in values and values[active] > len(values.get(tabs, '').split(',')):
                if tabs in self.item and active not in self.item:
                    values.pop(active)
                else:
                    raise ValueError(f'{self.field(active)} exceeds the number of {tabs}')

    def resolve(self, defaults=None):
        database.check_pairing(self)
        self._view_options()
        self._tabs()
        database.check_format(self)
        terminal.check_prompt(self)
        database.check_result(self)
        ide.check_lexer(self)
        if defaults is not None:
            previous = database.units(defaults, catalog.is_grid)
            current = database.units(self.values, catalog.is_grid)
            for key, before, after in zip(('max_columns', 'split_lines'), previous, current):
                if key not in self.item and before != after:
                    self.values.pop(key, None)
        return self.preset, self.spec
