"""Decode manifests and convert JSON fields using the CLI option definitions."""
import json
import math
import re
from dataclasses import fields as option_fields
from pathlib import Path

from ..apps.catalog import DATABASE_VIEWS, VIEW_OPTIONS, XSHELL_OPTIONS, app_name
from ..content.project import project_entries
from . import limits, presentation
from .request import Request


def _group(name):
    return frozenset(f.name for f in option_fields(Request) if f.metadata.get('exclusive') == name)


SOURCES = _group('source')
EDITOR = _group('editor')
STYLES = _group('colors')
GROUPS = (SOURCES, _group('output'), STYLES, _group('right'), EDITOR)
DATABASE = set(DATABASE_VIEWS.values())
FLAGS = _group('mode')
MODES = FLAGS | {'lexer', 'mode'}
APP_PRESENTATION = {'locale', 'ui_version', 'region', 'annotations'}
GUI_PRESENTATION = APP_PRESENTATION | {'ui_scale'}
_V2_ONLY = (VIEW_OPTIONS - set(XSHELL_OPTIONS)) | {'view', 'ui_os'} | GUI_PRESENTATION
_LEGACY_SCALARS = {'text', 'font', 'lexer', 'preset', 'theme'}
_BOUNDS = {'job_id': (0, None), 'stage_id': (0, None), 'query_id': (0, None),
           'line_gap': (0, None), 'max_columns': (2, None), 'width': (240, 8192),
           'rows': (1, 512), 'split': (20, 80), 'execution_count': (0, None)}


def read_manifest(path: Path):
    return json.loads(limits.read_bytes(path).decode('utf-8-sig'))


def unpack(data):
    if not isinstance(data, dict) or data.keys() - {'version', 'defaults', 'items'}:
        raise ValueError('expected a JSON object with defaults and items')
    if 'version' in data and (type(data['version']) is not int or data['version'] != 2):
        raise ValueError('unsupported manifest version (expected 2 or no version)')
    defaults, items = data.get('defaults', {}), data.get('items')
    if not isinstance(defaults, dict) or not isinstance(items, list) or not items:
        raise ValueError('expected defaults object and nonempty items array')
    return 'version' in data, defaults, items


def is_grid(fields):
    view = fields.get('view')
    if app_name(fields.get('preset')) == 'access':
        return view in (None, 'datasheet') or (view == 'query' and fields.get('panel') in (None, 'result'))
    if app_name(fields.get('preset')) == 'ssms':
        return view in (None, 'query', 'result', 'data')
    return bool(view in ('result', 'structure') or fields.get('grid') or fields.get('structure') or
                (view == 'query' and fields.get('result')) or
                (fields.get('layout') and view != 'messages' and not fields.get('messages')))


def _expand_mode(fields, strict):
    if 'mode' not in fields:
        return None
    mode = fields.pop('mode')
    if strict and mode is None:
        return None
    if mode == 'plain':
        mode = 'plain_text'
    if not isinstance(mode, str) or mode not in FLAGS | {'auto', 'code'}:
        raise ValueError('invalid mode')
    if mode in FLAGS:
        if strict and mode in fields and fields[mode] is not True:
            raise ValueError(f'mode conflicts with {mode}')
        fields[mode] = True
        return mode
    if strict and any(fields.get(key) for key in FLAGS):
        raise ValueError(f'mode {mode} conflicts with an explicit mode flag')
    return None


def _exclusive(fields):
    for group in (*GROUPS, FLAGS):
        active = [k for k, v in fields.items() if k in group and v is not None and v is not False]
        if len(active) > 1:
            raise ValueError(f'{" and ".join(active)} are mutually exclusive')


def _number(key, value, kind, strict):
    allowed = (int, float) if kind is float else (int,)
    if type(value) not in (allowed if strict else (int, float, str)):
        raise ValueError('requires a number' if kind is float else 'requires an integer')
    try:
        number = kind(value if strict else str(value))
    except (ValueError, OverflowError):
        raise ValueError(f'invalid {kind.__name__} value') from None
    if not strict:
        return number
    if kind is float:
        if not math.isfinite(number) or number <= 0:
            raise ValueError('must be positive and finite')
        if key == 'ui_scale' and not 0.5 <= number <= 3:
            raise ValueError('must be in 0.5..3')
    else:
        low, high = _BOUNDS.get(key, (1, None))
        if number < low or (high is not None and number > high):
            raise ValueError(f'must be in {low}..{high}' if high else f'must be at least {low}')
    return number


def _names(key, value, strict):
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
    return value


def _convert(key, value, action, base, strict):
    if strict and value is None:
        return None
    if key == 'annotations':
        return presentation.parse_annotations(value)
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
        return _number(key, value, action.type, strict)
    if key in ('cells', 'breakpoints') and isinstance(value, list):
        if not value or any(type(i) is not int or i < 1 for i in value):
            unit = 'cell' if key == 'cells' else 'line'
            raise ValueError(f'requires positive integer {unit} numbers')
        return ','.join(map(str, value))
    if key == 'project_tree':
        return project_entries(value)
    if key in ('tabs', 'right_tabs', 'box', 'right_box', 'tables', 'variable'):
        return _names(key, value, strict)
    if not strict and key in _LEGACY_SCALARS and type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError('requires a string')
    if action.choices is not None and value not in action.choices:
        raise ValueError(f'expected one of {", ".join(action.choices)}')
    if strict and key == 'select_cell' and not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', value):
        raise ValueError('expects ROW,COL starting at 1')
    return value


def _typed(fields, actions, base, *, strict):
    converted = {}
    for key, value in fields.items():
        if key not in actions or (not strict and key in _V2_ONLY):
            raise ValueError(f'invalid option {key}')
        try:
            converted[key] = _convert(key, value, actions[key], base, strict)
        except (ValueError, RuntimeError) as exc:
            raise ValueError(f'{key} {exc}') from None
    return converted


def legacy_item(defaults, item, actions, base):
    # Legacy jobs discard overridden fields before type checking, even invalid defaults.
    fields = {**defaults, **item}
    for group in (*GROUPS, MODES):
        if group & item.keys():
            for key in group - item.keys():
                fields.pop(key, None)
    explicit = set(item)
    mode = _expand_mode(fields, False)
    if mode and 'mode' in item:
        explicit.add(mode)
    if not is_grid(fields) and 'select_cell' not in item:
        fields.pop('select_cell', None)
    if fields.get('preset') != 'xshell':
        for key in (*XSHELL_OPTIONS, 'frame'):
            if key not in item:
                fields.pop(key, None)
        if 'frame' in item:
            raise ValueError('frame requires preset xshell in an unversioned manifest (use version 2)')
    values = _typed(fields, actions, base, strict=False)
    _exclusive(values)
    return {key: value for key, value in values.items() if value is not False}, explicit


def layer(raw, actions, base, origin):
    """Validate a V2 layer before merging, retaining item nulls as explicit resets."""
    try:
        fields = _typed({k: v for k, v in raw.items() if k != 'mode'}, actions, base, strict=True)
        if 'mode' in raw:
            fields['mode'] = raw['mode']
            _expand_mode(fields, True)
        _exclusive(fields)
        if origin == 'defaults':
            fields = {k: v for k, v in fields.items() if v is not None}
        return fields
    except ValueError as exc:
        raise ValueError(f'{origin}.{exc}') from None
