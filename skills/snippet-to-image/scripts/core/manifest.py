"""Decode manifests and convert JSON fields using the CLI option definitions."""
import json
import math
from pathlib import Path

from ..apps import catalog
from ..apps.catalog import is_grid
from ..capabilities.fields import GENERAL
from ..plugins.lifecycle import scoped
from ..plugins.namespaces import fields_for, private_names, qualify
from . import limits, presentation


APP_PRESENTATION = {'locale', 'ui_version', 'region', 'annotations'}
GUI_PRESENTATION = APP_PRESENTATION | {'ui_scale'}
_LEGACY_SCALARS = {'text', 'font', 'lexer', 'preset', 'theme'}


class _Options:
    def __init__(self, app):
        self.metadata = {key: f.metadata for key, f in fields_for(app).items()}

        def group(tag):
            return frozenset(k for k, m in self.metadata.items() if m['exclusive'] == tag)

        self.SOURCES = group('source')
        self.EDITOR = group('editor')
        self.STYLES = group('colors')
        self.GROUPS = (self.SOURCES, group('output'), self.STYLES, group('right'), self.EDITOR)
        self.DATABASE = set(catalog.DATABASE_VIEWS.values())
        self.FLAGS = group('mode')
        self.MODES = self.FLAGS | {'lexer', 'mode'}
        self.EXPLICIT_CLEAR = {k: m['clear_explicitly'] for k, m in self.metadata.items() if 'clear_explicitly' in m}
        self.TAB_NAMES = {k: m['tab_names'] for k, m in self.metadata.items() if 'tab_names' in m}
        self.v2_only = (self.metadata.keys() - GENERAL - catalog.LEGACY_OPTIONS) | {'view', 'ui_os'} | GUI_PRESENTATION


@scoped
def options_for(app=None):
    return _Options(app)


def __getattr__(name):
    if name.isupper() and name in vars(options_for()):
        return getattr(options_for(), name)
    raise AttributeError(name)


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


def _expand_mode(fields, strict, flags):
    if 'mode' not in fields:
        return None
    mode = fields.pop('mode')
    if strict and mode is None:
        return None
    if mode == 'plain':
        mode = 'plain_text'
    if not isinstance(mode, str) or mode not in flags | {'auto', 'code'}:
        raise ValueError('invalid mode')
    if mode in flags:
        if strict and mode in fields and fields[mode] is not True:
            raise ValueError(f'mode conflicts with {mode}')
        fields[mode] = True
        return mode
    if strict and any(fields.get(key) for key in flags):
        raise ValueError(f'mode {mode} conflicts with an explicit mode flag')
    return None


def _exclusive(fields, options):
    for group in (*options.GROUPS, options.FLAGS):
        active = [k for k, v in fields.items() if k in group and v is not None and v is not False]
        if len(active) > 1:
            raise ValueError(f'{" and ".join(active)} are mutually exclusive')


def _number(meta, value, kind, strict):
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
        if 'bounds' not in meta and number <= 0:
            raise ValueError('must be positive and finite')
    if 'bounds' in meta:
        low, high = meta['bounds']
        if number < low or (high is not None and number > high):
            raise ValueError(f'must be in {low}..{high}' if high else f'outside range, must be at least {low}')
    return number


def _convert(key, value, action, meta, base, strict):
    if strict and value is None:
        return None
    if action.type is presentation.parse_annotations:
        return action.type(value)
    if action.nargs == 0:
        if not isinstance(value, bool):
            raise ValueError('requires a boolean')
        return value
    if action.type is Path:
        repeated = meta['arg'].get('action') == 'append'
        paths = value if repeated and isinstance(value, list) else [value]
        if not paths:
            raise ValueError('requires a nonempty path or result path list')
        for index, path in enumerate(paths, 1):
            if not limits.valid_path_string(path):
                label = f'path {index} ' if repeated else ''
                raise ValueError(f'{label}requires a nonempty path without NUL or surrogate characters')
        paths = [base / Path(p).expanduser() for p in paths]
        return paths if repeated else paths[0]
    if action.type in (float, int):
        return _number(meta, value, action.type, strict)
    if parse := meta.get('parse'):
        return parse(value, strict)
    if not strict and key in _LEGACY_SCALARS and type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError('requires a string')
    if action.choices is not None and value not in action.choices:
        raise ValueError(f'expected one of {", ".join(action.choices)}')
    return value


def _typed(fields, actions, base, *, strict, cli=False, app=None):
    options = options_for(app)
    if hasattr(actions, 'for_app'):
        actions = actions.for_app(app)
    converted = {}
    for key, value in fields.items():
        if key not in actions or (not strict and key in options.v2_only):
            raise ValueError(f'invalid option {key}')
        if key not in options.metadata:
            raise ValueError(f'{key} 有歧义，请指定 app 或使用插件 ID 限定字段')
        try:
            action = actions[key]
            # argparse already resolved these non-scalar arguments.
            if cli and action.type in (Path, presentation.parse_annotations):
                converted[key] = value
            else:
                converted[key] = _convert(key, value, action, options.metadata[key], base, strict)
        except (ValueError, RuntimeError) as exc:
            label = '--' + key.replace('_', '-') if cli else key
            raise ValueError(f'{label} {exc}') from None
    return converted


def cli_values(values, actions):
    return _typed(values, actions, Path('.'), strict=True, cli=True, app=catalog.app_name(values.get('preset')))


def legacy_item(defaults, item, actions, base):
    # Legacy jobs discard overridden fields before type checking, even invalid defaults.
    options = options_for()
    fields = {**defaults, **item}
    for group in (*options.GROUPS, options.MODES):
        if group & item.keys():
            for key in group - item.keys():
                fields.pop(key, None)
    explicit = set(item)
    mode = _expand_mode(fields, False, options.FLAGS)
    if mode and 'mode' in item:
        explicit.add(mode)
    preset = fields.get('preset')
    if not isinstance(preset, str) or preset not in catalog.LEGACY_FRAME:
        for key in (*catalog.LEGACY_OPTIONS, 'frame'):
            if key not in item:
                fields.pop(key, None)
        if 'frame' in item:
            allowed = ', '.join(sorted(catalog.LEGACY_FRAME)) or 'with legacy frame support'
            raise ValueError(f'frame requires preset {allowed} in an unversioned manifest (use version 2)')
    values = _typed(fields, actions, base, strict=False)
    if not is_grid(values) and 'select_cell' not in item:
        values.pop('select_cell', None)
    _exclusive(values, options)
    return {key: value for key, value in values.items() if value is not False}, explicit


def _normalize(raw, actions, inherited, legacy_app):
    fields = {k: v for k, v in raw.items() if k != 'mode'}
    choices = actions['preset'].choices
    preset = fields.get('preset', inherited)
    app = catalog.app_name(preset) if isinstance(preset, str) else None
    if 'app' in fields:
        # V7 plugins may have their own `app` value next to `preset`. With an
        # inherited preset, a recognized software name still switches applications.
        name = fields['app']
        switching = name is None or isinstance(name, str) and (name in choices or bool(catalog.metadata(name)))
        private = 'app' in private_names(app) and ('preset' in fields or legacy_app and not switching)
        if not private:
            if 'preset' in fields:
                raise ValueError('app conflicts with preset')
            if name is not None and not isinstance(name, str):
                raise ValueError('app requires a string')
            fields.pop('app')
            fields['preset'] = catalog.canonical_style(name, choices) if name is not None else None
            app = catalog.app_name(fields['preset'])

    # Resolve the owner before interpreting legacy plugin.app / plugin.json,
    # regardless of the order of keys in the JSON object.
    qualified = {}
    for key in fields:
        if not isinstance(key, str):
            raise ValueError(f'invalid option {key}')
        if '.' not in key:
            continue
        namespace, _, name = key.partition('.')
        qualified[key] = name
        if key in ('plugin.app', 'plugin.json'):
            continue
        if name not in private_names(namespace):
            raise ValueError(f'invalid option {key}')
        if not app and 'preset' in fields:
            raise ValueError(f'{key} conflicts with preset')
        app = qualify(app, namespace, key)
    if app and 'preset' not in fields and not inherited:
        fields['preset'] = catalog.canonical_style(app, choices)
    for key, name in qualified.items():
        if name not in actions or (app and name not in private_names(app)):
            raise ValueError(f'invalid option {key}')
        if name in fields:
            raise ValueError(f'{key} conflicts with {name}')
        fields[name] = fields.pop(key)
    return fields, app


def layer(raw, actions, base, origin, *, legacy_app=False, inherited=None):
    """Validate a V2 layer before merging, retaining item nulls as explicit resets."""
    try:
        fields, app = _normalize(raw, actions, inherited, legacy_app)
        options = options_for(app)
        fields = _typed(fields, actions, base, strict=True, app=app)
        if 'mode' in raw:
            fields['mode'] = raw['mode']
            _expand_mode(fields, True, options.FLAGS)
        _exclusive(fields, options)
        if origin == 'defaults':
            fields = {k: v for k, v in fields.items() if v is not None}
        return fields
    except ValueError as exc:
        raise ValueError(f'{origin}.{exc}') from None
