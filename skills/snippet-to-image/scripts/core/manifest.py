"""Decode manifests and convert JSON fields using the CLI option definitions."""
import json
import math
from dataclasses import fields as option_fields
from pathlib import Path

from ..apps.catalog import DATABASE_VIEWS, VIEW_OPTIONS, LEGACY_FRAME, LEGACY_OPTIONS, canonical_style, is_grid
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
_V2_ONLY = (VIEW_OPTIONS - LEGACY_OPTIONS) | {'view', 'ui_os'} | GUI_PRESENTATION
_LEGACY_SCALARS = {'text', 'font', 'lexer', 'preset', 'theme'}
_OPTIONS = {f.name: f.metadata for f in option_fields(Request) if 'arg' in f.metadata}
EXPLICIT_CLEAR = {k: m['clear_explicitly'] for k, m in _OPTIONS.items() if 'clear_explicitly' in m}
TAB_NAMES = {k: m['tab_names'] for k, m in _OPTIONS.items() if 'tab_names' in m}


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
        if not math.isfinite(number):
            raise ValueError('must be finite')
        if 'bounds' not in _OPTIONS[key] and number <= 0:
            raise ValueError('must be positive and finite')
    if 'bounds' in _OPTIONS[key]:
        low, high = _OPTIONS[key]['bounds']
        if number < low or (high is not None and number > high):
            raise ValueError(f'must be in {low}..{high}' if high else f'outside range, must be at least {low}')
    return number


def _convert(key, value, action, base, strict):
    if strict and value is None:
        return None
    if action.type is presentation.parse_annotations:
        return action.type(value)
    if action.nargs == 0:
        if not isinstance(value, bool):
            raise ValueError('requires a boolean')
        return value
    if action.type is Path:
        repeated = _OPTIONS[key]['arg'].get('action') == 'append'
        paths = value if repeated and isinstance(value, list) else [value]
        if not paths or not all(isinstance(p, str) and p for p in paths):
            raise ValueError('requires a nonempty path or result path list')
        paths = [base / Path(p).expanduser() for p in paths]
        return paths if repeated else paths[0]
    if action.type in (float, int):
        return _number(key, value, action.type, strict)
    if parse := _OPTIONS[key].get('parse'):
        return parse(value, strict)
    if not strict and key in _LEGACY_SCALARS and type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError('requires a string')
    if action.choices is not None and value not in action.choices:
        raise ValueError(f'expected one of {", ".join(action.choices)}')
    return value


def _typed(fields, actions, base, *, strict, cli=False):
    converted = {}
    for key, value in fields.items():
        if key not in actions or (not strict and key in _V2_ONLY):
            raise ValueError(f'invalid option {key}')
        try:
            action = actions[key]
            # argparse already resolved these non-scalar arguments.
            if cli and action.type in (Path, presentation.parse_annotations):
                converted[key] = value
            else:
                converted[key] = _convert(key, value, action, base, strict)
        except (ValueError, RuntimeError) as exc:
            label = '--' + key.replace('_', '-') if cli else key
            raise ValueError(f'{label} {exc}') from None
    return converted


def cli_values(values, actions):
    return _typed(values, actions, Path('.'), strict=True, cli=True)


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
    if fields.get('preset') not in LEGACY_FRAME:
        for key in (*LEGACY_OPTIONS, 'frame'):
            if key not in item:
                fields.pop(key, None)
        if 'frame' in item:
            allowed = ', '.join(sorted(LEGACY_FRAME)) or 'with legacy frame support'
            raise ValueError(f'frame requires preset {allowed} in an unversioned manifest (use version 2)')
    values = _typed(fields, actions, base, strict=False)
    if not is_grid(values) and 'select_cell' not in item:
        values.pop('select_cell', None)
    _exclusive(values)
    return {key: value for key, value in values.items() if value is not False}, explicit


def layer(raw, actions, base, origin, *, legacy_app=False):
    """Validate a V2 layer before merging, retaining item nulls as explicit resets."""
    try:
        fields = {k: v for k, v in raw.items() if k != 'mode'}
        # V7 permitted an external plugin field named app alongside the software selector.
        if 'app' in fields and not legacy_app:
            if 'preset' in fields:
                raise ValueError('app conflicts with preset')
            name = fields.pop('app')
            if name is not None and not isinstance(name, str):
                raise ValueError('app requires a string')
            fields['preset'] = canonical_style(name, actions['preset'].choices) if name is not None else None
        for name in ('app', 'json'):
            key = 'plugin.' + name
            if key in fields and name in actions:
                if name in fields:
                    raise ValueError(f'{key} conflicts with {name}')
                fields[name] = fields.pop(key)
        fields = _typed(fields, actions, base, strict=True)
        if 'mode' in raw:
            fields['mode'] = raw['mode']
            _expand_mode(fields, True)
        _exclusive(fields)
        if origin == 'defaults':
            fields = {k: v for k, v in fields.items() if v is not None}
        return fields
    except ValueError as exc:
        raise ValueError(f'{origin}.{exc}') from None
