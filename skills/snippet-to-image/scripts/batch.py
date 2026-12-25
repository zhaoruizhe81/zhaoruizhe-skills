"""Read legacy and version 2 manifests without round-tripping through argv."""
import argparse
import json
import math
import re
from pathlib import Path

from .apps.catalog import (DEFAULT_VIEWS, DATABASE_VIEWS, VIEW_OPTIONS, XSHELL_OPTIONS, app_name,
                           has_view, infer_notebook, lookup)
from .content.project import project_entries


_SOURCES = {'input', 'text', 'sql_file'}
_EDITOR = {'editor_input', 'editor_text'}
_RIGHT = {'right_input', 'right_text', 'clock'}
_STYLES = {'theme', 'preset'}
_GROUPS = (_SOURCES, {'output', 'output_dir'}, _STYLES, _RIGHT, _EDITOR)
_V2_ONLY = (VIEW_OPTIONS - set(XSHELL_OPTIONS)) | {'view', 'ui_os'}
_DATABASE = set(DATABASE_VIEWS.values())
_FLAGS = _DATABASE | {'plain_text', 'ansi', 'mysql_table'}
_MODES = _FLAGS | {'lexer', 'mode'}
_PROMPT = {'shell', 'username', 'hostname', 'cwd'}
_SECOND_PANE = {'right_tabs', 'right_active_tab', 'right_box', 'split'}
_LEGACY_SCALARS = {'text', 'font', 'lexer', 'preset', 'theme'}
_BOUNDS = {'line_gap': (0, None), 'max_columns': (2, None), 'width': (240, 8192),
           'rows': (1, 512), 'split': (20, 80), 'execution_count': (0, None)}


def _expand_mode(fields, strict):
    if 'mode' not in fields:
        return None
    mode = fields.pop('mode')
    if strict and mode is None:
        return None
    if mode == 'plain':
        mode = 'plain_text'
    if not isinstance(mode, str) or mode not in _FLAGS | {'auto', 'code'}:
        raise ValueError('invalid mode')
    if mode in _FLAGS:
        if strict and mode in fields and fields[mode] is not True:
            raise ValueError(f'mode conflicts with {mode}')
        fields[mode] = True
        return mode
    if strict and any(fields.get(key) for key in _FLAGS):
        raise ValueError(f'mode {mode} conflicts with an explicit mode flag')
    return None


def _exclusive(fields):
    for group in (*_GROUPS, _FLAGS):
        active = [key for key in fields if key in group and fields[key] is not None and fields[key] is not False]
        if len(active) > 1:
            raise ValueError(f'{" and ".join(active)} are mutually exclusive')


def _convert(key, value, action, base, strict):
    if strict and value is None:
        return None
    if action.nargs == 0:
        if not isinstance(value, bool):
            raise ValueError('requires a boolean')
        return value
    if action.type is Path:
        paths = value if key == 'result' and isinstance(value, list) else [value]
        if not paths or not all(isinstance(p, str) and p for p in paths):
            raise ValueError('requires a nonempty path or result path list')
        paths = [base / Path(p).expanduser() for p in paths]
        return paths if key == 'result' else paths[0]
    if action.type in (float, int):
        allowed = (int, float) if action.type is float else (int,)
        if type(value) not in (allowed if strict else (int, float, str)):
            raise ValueError('requires a number' if action.type is float else 'requires an integer')
        try:
            number = action.type(value if strict else str(value))
        except (ValueError, OverflowError):
            raise ValueError(f'invalid {action.type.__name__} value') from None
        if strict:
            if action.type is float:
                if not math.isfinite(number) or number <= 0:
                    raise ValueError('must be positive and finite')
            else:
                low, high = _BOUNDS.get(key, (1, None))
                if number < low or (high is not None and number > high):
                    raise ValueError(f'must be in {low}..{high}' if high else f'must be at least {low}')
        return number
    if key in ('cells', 'breakpoints') and isinstance(value, list):
        if not value or any(type(i) is not int or i < 1 for i in value):
            raise ValueError('requires positive integer cell numbers' if key == 'cells' else 'requires positive integer line numbers')
        return ','.join(map(str, value))
    if key == 'project_tree':
        return project_entries(value)
    if key in ('tabs', 'right_tabs', 'box', 'right_box', 'tables', 'variable'):
        if isinstance(value, str):
            parts = [value]
        elif isinstance(value, list) and value and all(isinstance(s, str) and s for s in value):
            parts = value
        else:
            raise ValueError('requires a string or a nonempty list of nonempty strings')
        if key == 'variable':
            return parts
        if key in ('box', 'right_box'):
            if strict and any(not s.strip() for s in parts):
                raise ValueError('requires nonempty box selectors')
            return parts
        value = ','.join(parts)
        if strict and any(not s.strip() or not s.strip().isprintable() for s in value.split(',')):
            raise ValueError('requires nonempty printable names')
    if not strict and key in _LEGACY_SCALARS and type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError('requires a string')
    if action.choices is not None and value not in action.choices:
        raise ValueError(f'expected one of {", ".join(action.choices)}')
    if strict and key == 'select_cell' and not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', value):
        raise ValueError('expects ROW,COL starting at 1')
    return value


def _typed(fields, actions, base, strict):
    converted = {}
    for key, value in fields.items():
        if key not in actions or (not strict and key in _V2_ONLY):
            raise ValueError(f'invalid option {key}')
        try:
            converted[key] = _convert(key, value, actions[key], base, strict)
        except (ValueError, RuntimeError) as exc:
            raise ValueError(f'{key} {exc}') from None
    return converted


def _legacy(defaults, item, actions, base):
    # Old manifests discarded some fields before checking types, including GUI
    # settings on non-Xshell jobs. Keep this ordering specific to this format.
    fields = {**defaults, **item}
    for group in (*_GROUPS, _MODES):
        if group & item.keys():
            for key in group - item.keys():
                fields.pop(key, None)
    explicit = set(item)
    mode = _expand_mode(fields, False)
    if mode and 'mode' in item:
        explicit.add(mode)
    if not _grid(fields) and 'select_cell' not in item:
        fields.pop('select_cell', None)
    if fields.get('preset') != 'xshell':
        for key in (*XSHELL_OPTIONS, 'frame'):
            if key not in item:
                fields.pop(key, None)
        if 'frame' in item:
            raise ValueError('frame requires preset xshell in an unversioned manifest (use version 2)')
    values = _typed(fields, actions, base, False)
    _exclusive(values)
    return {key: value for key, value in values.items() if value is not False}, explicit


def _layer(raw, actions, base, origin):
    try:
        fields = _typed({k: v for k, v in raw.items() if k != 'mode'}, actions, base, True)
        if 'mode' in raw:
            fields['mode'] = raw['mode']
            _expand_mode(fields, True)
        _exclusive(fields)
        if origin == 'defaults':
            fields = {k: v for k, v in fields.items() if v is not None}
        return fields
    except ValueError as exc:
        raise ValueError(f'{origin}.{exc}') from None


def _grid(fields):
    view = fields.get('view')
    return bool(view in ('result', 'structure') or fields.get('grid') or fields.get('structure') or
                (view == 'query' and fields.get('result')) or
                (fields.get('layout') and view != 'messages' and not fields.get('messages')))


def _units(fields):
    if _grid(fields) or fields.get('mysql_table'):
        return ('line+cell' if fields.get('layout') else 'cell', 'record')
    return ('line', 'line')


def _mode_fits(key, view, layout, paired_editor=False):
    if view == 'notebook':
        return key == 'lexer'
    if view == 'project':
        return False
    if key in _DATABASE:
        return DATABASE_VIEWS.get(view) == key
    if key == 'lexer':
        return view in ('editor', 'query') or paired_editor or (layout and view in DATABASE_VIEWS)
    if key == 'mysql_table':
        return view == 'terminal'
    return view not in DATABASE_VIEWS and not (view in ('editor', 'query') and key == 'ansi')


def _inherit(defaults, item, mode_given):
    inherited = defaults.copy()

    def drop(keys):
        for key in keys:
            inherited.pop(key, None)

    # A null clears just its own key. Disabling a clock must never discard a
    # real right-hand transcript, even if the target application also changes.
    active = {k for k, v in item.items() if v is not None and v is not False}
    for group in _GROUPS:
        if group & active:
            drop(group)
    drop(item)
    separate = (item.get('view', inherited.get('view')) in ('run', 'debug')
                and bool(_EDITOR & (inherited.keys() | active)))
    if mode_given or any(item.get(key) is not None for key in _FLAGS):
        drop(_FLAGS if separate else _MODES)
    if 'lexer' in active and not separate:
        drop(_MODES)
    if 'layout' in item and item['layout'] is None:
        inherited.pop('result', None)
        if defaults.get('layout'):
            drop(_DATABASE)
            if inherited.get('view') in DATABASE_VIEWS:
                inherited.pop('view')
    if 'result' in inherited and active & _SOURCES:
        raise ValueError('defaults.result belongs to the previous SQL source. Specify item.result again or set layout:null')
    if 'result' in item and item['result'] != defaults.get('result'):
        drop(('active_result', 'select_cell'))
    if 'active_result' in item and (item['active_result'] or 1) != defaults.get('active_result', 1):
        drop(('select_cell',))
    if active & _SOURCES:
        drop(('cell_output', 'execution_count'))
    if 'cells' in item and item['cells'] != defaults.get('cells'):
        drop(('active_cell',))
    target_view = item.get('view', inherited.get('view')) or DEFAULT_VIEWS.get(item.get('preset', inherited.get('preset')))
    if active & _EDITOR or (active & _SOURCES and target_view == 'editor'):
        drop(('current_line', 'breakpoints', 'variable'))
    if any(key in item and item[key] != defaults.get(key) for key in ('current_line', 'project', 'active_tab', 'tabs')):
        drop(('variable',))
    if 'project' in item and item['project'] != defaults.get('project'):
        drop(('project_tree',))
    old_app = app_name(defaults.get('preset'))
    if not old_app and (defaults.get('view') in (*DATABASE_VIEWS, 'query') or _grid(defaults) or defaults.get('messages')):
        old_app = 'navicat'
    if (active & _STYLES or 'preset' in item) and old_app != app_name(item.get('preset')):
        if old_app:
            drop(('tabs', 'active_tab'))
        if old_app or not has_view(item.get('preset'), inherited.get('view')):
            inherited.pop('view', None)
    view = inherited.get('view')
    layout = item.get('layout', inherited.get('layout'))
    if view and (any(not _mode_fits(key, view, layout, separate) for key in active & _MODES)
                 or ('layout' in active and view not in (*DATABASE_VIEWS, 'query'))
                 or ('sql_file' in active and not layout and view not in ('editor', 'query'))):
        inherited.pop('view')
    # Check the final view, including changes implied by switching software or mode.
    project_view = item.get('view', inherited.get('view')) == 'project'
    if project_view != (defaults.get('view') == 'project'):
        drop(_SOURCES)
    if project_view:
        drop(_EDITOR)
        if 'project_tree' in active:
            drop(_SOURCES)
        if active & _SOURCES:
            drop(('project_tree',))
    return {k: v for k, v in {**inherited, **item}.items() if v is not None}


def _resolve(values, item, defaults):
    def field(key):
        return f'{"item" if key in item else "defaults"}.{key}'

    def exclude(keys, reason):
        for key in list(values):
            if key not in keys:
                continue
            if key in item:
                if values[key] is not False:
                    raise ValueError(f'item.{key} {reason}')
            else:
                values.pop(key)

    preset, view, layout = values.get('preset'), values.get('view'), values.get('layout')
    preset = preset or infer_notebook(values.get('input'), view, values.get('theme'),
                                      any(values.get(k) for k in ('ansi', 'plain_text', 'lexer')))
    view = view or DEFAULT_VIEWS.get(preset)
    query = view == 'query'
    paired = bool(_EDITOR & values.keys()) and view in ('run', 'debug')
    if (layout and not values.get('result')) or (values.get('result') and not layout and not query):
        key = 'layout' if layout else 'result'
        raise ValueError(f'{field(key)} requires both layout and result')
    if (layout or values.get('result')) and not _SOURCES.intersection(values):
        raise ValueError(f'{field("result")} requires a SQL source. Supply input, text or sql_file or set layout:null')
    if 'output_dir' in values and 'sql_file' not in values:
        raise ValueError(f'{field("output_dir")} requires sql_file. Specify output instead')
    if not query and 'sql_file' not in values and len(values.get('result', ())) > 1:
        raise ValueError(f'{field("result")} requires sql_file for multiple paths')
    if 'sql_file' in values and not layout and (preset == 'xshell' or view not in (None, 'editor', 'query')):
        raise ValueError(f'{field("sql_file")} requires an editor or query-result. Replace or clear sql_file')
    if layout and view is not None and not query and view not in DATABASE_VIEWS:
        raise ValueError(f'{field("layout")} conflicts with {field("view")}. Set layout:null to cancel the pair')
    if values.get('theme') or app_name(preset) not in (None, 'navicat'):
        style = field('preset' if preset else 'theme')
        if layout:
            raise ValueError(f'{field("layout")} and result conflict with {style}. Set layout:null or select Navicat')
        exclude(_DATABASE, f'conflicts with {style}. Select preset navicat')
    if (query or view in DATABASE_VIEWS) and not preset and not values.get('theme'):
        preset = 'navicat'
    if view and not has_view(preset, view):
        style = field('preset' if preset else 'theme') if preset or values.get('theme') else 'generic style'
        raise ValueError(f'{field("view")} {view} conflicts with {style}. Specify a compatible item.preset')
    if view:
        exclude({k for k in _MODES if not _mode_fits(k, view, layout, paired)}, f'conflicts with {field("view")} {view}')

    spec = lookup(preset, view, values.get('frame')) if view else None
    if spec and 'ui_os' not in item and values.get('ui_os') not in spec.platforms:
        values.pop('ui_os', None)
    if spec and spec.app == 'python-idle':
        exclude({'mysql_table'}, 'requires a plain text terminal')
    if preset != 'xshell':
        for key in ('right_input', 'right_text'):
            if key in values:
                raise ValueError(f'{field(key)} requires preset xshell, set {key}:null to remove the transcript')
    if 'frame' in values and values['frame'] not in (spec.frames if spec else ('none',)):
        exclude({'frame'}, 'is unsupported by this view')
    for key in _EDITOR & values.keys():
        if not spec or key not in spec.options:
            raise ValueError(f'{field(key)} requires IDEA Run or Debug or Eclipse Run or Debug, set {key}:null to remove the source')
    exclude(VIEW_OPTIONS - set(spec.options if spec else ()), 'is unsupported by this view')
    if spec and spec.template:
        exclude({'max_columns', 'split_lines', 'line_numbers', 'mysql_table'}, 'is unsupported by this GUI')
        if preset == 'xshell':
            exclude({'plain_text', 'lexer'}, 'is unsupported by Xshell')
        elif view == 'terminal':
            exclude({'ansi', 'decode_escapes', 'os', 'lexer'}, 'is unsupported for raw session text')
        else:
            exclude({'os'}, 'is unsupported here. Use ui_os for Windows appearance')
            if view == 'project':
                exclude({'decode_escapes'}, 'conflicts with project paths')
            elif view == 'notebook' and values.get('input') and values['input'].suffix.lower() == '.ipynb':
                exclude({'decode_escapes', 'execution_count', 'cell_output'}, 'requires a source snippet, not .ipynb')
            elif values.get('frame', spec.default_frame(paired)) != 'workspace':
                exclude({'project_tree', 'variable'}, 'requires frame workspace')
            if view in ('run', 'debug') and not paired:
                exclude({'current_line', 'breakpoints', 'tabs', 'active_tab', 'project', 'project_tree'},
                        'requires editor_input or editor_text')
    if not (values.get('clock') or 'right_text' in values or 'right_input' in values):
        exclude(_SECOND_PANE, 'requires right_input, right_text or clock')
        if values.get('focus') == 'right':
            exclude({'focus'}, 'right requires a second pane')
    for tabs, active in (('tabs', 'active_tab'), ('right_tabs', 'right_active_tab')):
        if active in values and values[active] > len(values.get(tabs, '').split(',')):
            if tabs in item and active not in item:
                values.pop(active)
            else:
                raise ValueError(f'{field(active)} exceeds the number of {tabs}')

    if (layout and not query) or 'sql_file' in values:
        exclude({'plain_text', 'ansi', 'mysql_table'}, 'conflicts with SQL input')
        if not layout:
            exclude(_DATABASE, 'requires layout with sql_file')
    formatted = (_grid(values) or view == 'messages' or values.get('messages') or values.get('mysql_table'))
    if ((formatted or layout) and not query) or 'sql_file' in values:
        exclude({'decode_escapes', 'command'}, 'conflicts with formatted data or SQL input')
    if spec and not spec.prompt:
        exclude({'command'}, 'requires a system terminal')
    if 'command' not in values:
        exclude(_PROMPT, 'requires command')
    if not _grid(values):
        exclude({'select_cell'}, 'requires a result grid')
    if not paired and (values.get('ansi') or values.get('plain_text') or (formatted and not layout and not query)):
        exclude({'lexer'}, 'requires code or a query-result layout')
    for key, before, after in zip(('max_columns', 'split_lines'), _units(defaults), _units(values)):
        if key not in item and before != after:
            values.pop(key, None)


def batch_items(manifest: Path, parser: argparse.ArgumentParser):
    """Yield one-based item numbers, typed options and their manifest origins."""
    manifest = manifest.expanduser()
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.keys() - {'version', 'defaults', 'items'}:
        raise ValueError('expected a JSON object with defaults and items')
    strict = 'version' in data
    if strict and (type(data['version']) is not int or data['version'] != 2):
        raise ValueError('unsupported manifest version (expected 2 or no version)')
    defaults, items = data.get('defaults', {}), data.get('items')
    if not isinstance(defaults, dict) or not isinstance(items, list) or not items:
        raise ValueError('expected defaults object and nonempty items array')
    actions = {a.dest: a for a in parser._actions if a.dest not in ('help', 'batch', 'u')}
    for index, raw in enumerate(items, 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError('must be an object')
            if strict:
                if index == 1:
                    defaults = _layer(defaults, actions, manifest.parent, 'defaults')
                item = _layer(raw, actions, manifest.parent, 'item')
                values = _inherit(defaults, item, 'mode' in raw)
                _resolve(values, item, defaults)
                explicit = item.keys()
            else:
                values, explicit = _legacy(defaults, raw, actions, manifest.parent)
        except ValueError as exc:
            raise ValueError(f'item {index}: {exc}') from None
        origins = {k: 'item' if k in explicit else 'defaults' for k in values}
        yield index, {k: v.copy() if isinstance(v, list) else v for k, v in values.items()}, origins
