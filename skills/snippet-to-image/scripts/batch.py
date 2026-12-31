"""Validate merged V2 jobs and yield typed legacy or V2 options without argv conversion."""
import argparse
from pathlib import Path

from .apps import catalog
from .core.inheritance import inferred_preset, inherit
from .core.manifest import (DATABASE, EDITOR, GUI_PRESENTATION, MODES, SOURCES, is_grid,
                            layer, legacy_item, read_manifest, unpack)


_PROMPT = {'shell', 'username', 'hostname', 'cwd'}
_SECOND_PANE = {'right_tabs', 'right_active_tab', 'right_box', 'split'}


def _units(fields):
    if is_grid(fields) or fields.get('mysql_table'):
        return ('line+cell' if fields.get('layout') else 'cell', 'record')
    return ('line', 'line')


class _Validation:
    """Discard inapplicable defaults while reporting explicit conflicts with their origin."""

    def __init__(self, values, item):
        self.values = values
        self.item = item
        self.preset = inferred_preset(values)
        self.view = values.get('view') or catalog.DEFAULT_VIEWS.get(self.preset)
        self.query = self.view == 'query'
        self.layout = values.get('layout')
        self.paired = bool(EDITOR & values.keys()) and self.view in ('run', 'debug')

    def field(self, key):
        return f'{"item" if key in self.item else "defaults"}.{key}'

    def exclude(self, keys, reason):
        for key in list(self.values):
            if key not in keys:
                continue
            if key not in self.item:
                self.values.pop(key)
            elif self.values[key] is not False:
                raise ValueError(f'item.{key} {reason}')

    def _check_sql(self):
        values, field = self.values, self.field
        results = values.get('result', ())
        if (self.layout and not results) or (results and not self.layout and not self.query):
            key = 'layout' if self.layout else 'result'
            raise ValueError(f'{field(key)} requires both layout and result')
        saved_access = self.query and catalog.app_name(self.preset) == 'access' and values.get('catalog_file')
        if (self.layout or results) and not SOURCES.intersection(values) and not saved_access:
            raise ValueError(f'{field("result")} requires a SQL source. Supply input, text or sql_file or set layout:null')
        if 'sql_file' not in values:
            if 'output_dir' in values:
                raise ValueError(f'{field("output_dir")} requires sql_file. Specify output instead')
            if not self.query and len(results) > 1:
                raise ValueError(f'{field("result")} requires sql_file for multiple paths')
        elif not self.layout and self.view not in (None, 'editor', 'query'):
            raise ValueError(f'{field("sql_file")} requires an editor or query-result. Replace or clear sql_file')
        if self.layout and self.view is not None and not self.query and self.view not in catalog.DATABASE_VIEWS:
            raise ValueError(f'{field("layout")} conflicts with {field("view")}. Set layout:null to cancel the pair')
        if values.get('theme') or catalog.app_name(self.preset) not in (None, 'navicat'):
            style = field('preset' if self.preset else 'theme')
            if self.layout:
                raise ValueError(f'{field("layout")} and result conflict with {style}. Set layout:null or select Navicat')
            self.exclude(DATABASE, f'conflicts with {style}. Select preset navicat')

    def _view_spec(self):
        preset, view = self.preset, self.view
        if not view:
            return None
        theme = self.values.get('theme')
        if (self.query or view in catalog.DATABASE_VIEWS) and not preset and not theme:
            preset = 'navicat'
        if not catalog.has_view(preset, view):
            style = self.field('preset' if preset else 'theme') if preset or theme else 'generic style'
            raise ValueError(f'{self.field("view")} {view} conflicts with {style}. Specify a compatible item.preset')
        incompatible = {k for k in MODES if not catalog.mode_fits(k, view, self.layout, self.paired)}
        self.exclude(incompatible, f'conflicts with {self.field("view")} {view}')
        return catalog.lookup(preset, view, self.values.get('frame'))

    def _view_options(self, spec):
        values = self.values
        options = set(spec.options) if spec else set()
        if spec and 'ui_os' not in self.item and values.get('ui_os') not in spec.platforms:
            values.pop('ui_os', None)
        # Never silently discard a real transcript or source just because the view changed.
        for key in ('right_input', 'right_text'):
            if key in values and key not in options:
                raise ValueError(f'{self.field(key)} requires preset xshell, set {key}:null to remove the transcript')
        if 'frame' in values and values['frame'] not in (spec.frames if spec else ('none',)):
            self.exclude({'frame'}, 'is unsupported by this view')
        for key in EDITOR.intersection(values) - options:
            raise ValueError(f'{self.field(key)} requires IDEA Run or Debug or Eclipse Run or Debug, '
                             f'set {key}:null to remove the source')
        self.exclude(catalog.VIEW_OPTIONS - options, 'is unsupported by this view')
        if spec and spec.template:
            blocked = {'max_columns', 'split_lines', 'mysql_table'}
            if not catalog.ssms.is_query(spec):
                blocked.add('line_numbers')
            self.exclude(blocked, 'is unsupported by this GUI')
        else:
            self.exclude(GUI_PRESENTATION, 'requires a GUI view')
        if spec:
            for keys, reason in spec.restrictions(values):
                self.exclude(keys, reason)

    def _tabs(self, spec):
        values = self.values
        if not (values.get('clock') or 'right_text' in values or 'right_input' in values):
            self.exclude(_SECOND_PANE, 'requires right_input, right_text or clock')
            if values.get('focus') == 'right':
                self.exclude({'focus'}, 'right requires a second pane')
        for tabs, active in (('tabs', 'active_tab'), ('right_tabs', 'right_active_tab')):
            if spec and spec.external_tabs and tabs not in values:
                continue
            if active in values and values[active] > len(values.get(tabs, '').split(',')):
                if tabs in self.item and active not in self.item:
                    values.pop(active)
                else:
                    raise ValueError(f'{self.field(active)} exceeds the number of {tabs}')

    def _format(self, spec):
        values = self.values
        if (self.layout and not self.query) or 'sql_file' in values:
            self.exclude({'plain_text', 'ansi', 'mysql_table'}, 'conflicts with SQL input')
            if not self.layout:
                self.exclude(DATABASE, 'requires layout with sql_file')
        grid = is_grid(values)
        formatted = grid or self.view == 'messages' or values.get('messages') or values.get('mysql_table')
        if ((formatted or self.layout) and not self.query) or 'sql_file' in values:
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

    def resolve(self, defaults):
        self._check_sql()
        spec = self._view_spec()
        self._view_options(spec)
        self._tabs(spec)
        self._format(spec)
        for key, before, after in zip(('max_columns', 'split_lines'), _units(defaults), _units(self.values)):
            if key not in self.item and before != after:
                self.values.pop(key, None)


def batch_items(manifest: Path, parser: argparse.ArgumentParser, *, data=None):
    """Yield one-based item numbers, typed options and origins; reuse pre-indexed JSON if supplied."""
    manifest = manifest.expanduser()
    strict, defaults, items = unpack(read_manifest(manifest) if data is None else data)
    actions = parser.option_specs
    for index, raw in enumerate(items, 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError('must be an object')
            if strict:
                if index == 1:
                    defaults = layer(defaults, actions, manifest.parent, 'defaults')
                item = layer(raw, actions, manifest.parent, 'item')
                values = inherit(defaults, item, mode_given='mode' in raw)
                _Validation(values, item).resolve(defaults)
                explicit = item.keys()
            else:
                values, explicit = legacy_item(defaults, raw, actions, manifest.parent)
        except ValueError as exc:
            raise ValueError(f'item {index}: {exc}') from None
        origins = {k: 'item' if k in explicit else 'defaults' for k in values}
        yield index, {k: v.copy() if isinstance(v, list) else v for k, v in values.items()}, origins
