"""V2 overrides only remove stale defaults. Explicit item fields win at the end."""
from ..apps import catalog
from ..capabilities import database, ide
from ..capabilities.fields import PORTABLE
from ..plugins.namespaces import fields_for, private_names
from . import manifest


def _drop(fields, keys):
    for key in keys:
        fields.pop(key, None)


def drop_alternatives(inherited, active, groups):
    for group in groups:
        if group & active:
            _drop(inherited, group)


def isolate(inherited, old_app, new_app, *, blocked=None):
    """Keep incompatible inputs with their original owner during preflight recovery."""
    if not old_app or old_app == new_app:
        return
    protected = manifest.options_for(old_app).EXPLICIT_CLEAR
    for key, reason in protected.items():
        if key not in inherited or key not in private_names(old_app):
            continue
        # Identical built-in subsets may share a transcript. Two unrelated
        # declarations with the same spelling must never exchange input data.
        if key not in private_names(new_app) or fields_for(old_app)[key] is not fields_for(new_app)[key]:
            if blocked is None:
                raise ValueError(f'defaults.{key} {reason}, set {key}:null to remove it')
            blocked[key] = inherited.pop(key)
    _drop(inherited, inherited.keys() - PORTABLE - protected.keys())
    _drop(inherited, manifest.APP_PRESENTATION)


def _switch_view(inherited, item, active, paired, options):
    layout = item.get('layout', inherited.get('layout'))
    selected = {**inherited, **item}
    preset, _, spec = catalog.resolve(selected)
    displaced = None
    if inherited.get('view') and spec and (
            any(not spec.retains_view(key, layout, paired) for key in active & options.MODES)
            or not database.retains_view(spec, active, layout)):
        # After explicit source replacements, before the fallback view can discard a file.
        if selected.get('input') is not None:
            displaced = selected['input'], spec
        inherited.pop('view')
        preset, _, spec = catalog.resolve({**inherited, **item})
    return catalog.app_name(preset), spec, displaced


def inherit(defaults, item, *, mode_given, app=False):
    # False and null replace just the named key. Only active alternatives reset a group.
    active = {k for k, v in item.items() if v is not None and v is not False}
    inherited = {k: v for k, v in defaults.items() if k not in item}
    preset, _, previous = catalog.resolve(defaults)
    old_app = catalog.app_name(preset)
    target = catalog.app_name(item.get('preset', preset))
    options = manifest.options_for(target)
    if (active & options.STYLES or 'preset' in item) and old_app != catalog.app_name(item.get('preset')):
        if old_app:
            if app:
                inherited.pop('frame', None)
            _drop(inherited, database.PANEL_MODES)
        if old_app or not catalog.has_view(item.get('preset'), inherited.get('view')):
            inherited.pop('view', None)
    if item.get('preset') in catalog.REGISTRY.versions:
        inherited.pop('ui_version', None)

    # A different owner's exclusive groups must never erase a protected input.
    if item.get('preset'):
        isolate(inherited, old_app, target)
    drop_alternatives(inherited, active, options.GROUPS)
    paired = False
    if options.EDITOR & (inherited.keys() | active):
        spec = catalog.resolve({**inherited, **item})[2]
        paired = ide.paired(spec, inherited.keys() | active, options)
    if mode_given or active & options.FLAGS or ('lexer' in active and not paired):
        _drop(inherited, options.FLAGS if paired else options.MODES)
    database.inherit(inherited, defaults, item, active, options.SOURCES, catalog.DATABASE_VIEWS)
    resolved, spec, displaced = _switch_view(inherited, item, active, paired, options)
    if not item.get('preset'):
        # An implicit owner may change only after replacing a source or mode.
        isolate(inherited, old_app, resolved)
    # An unknown explicit view will fail validation. It cannot switch away
    # from a source or let a plugin discard it before batch preflight sees it.
    invalid_view = spec is None and item.get('view') is not None
    if not invalid_view and previous != spec and any(s and s.isolated_source for s in (previous, spec)):
        _drop(inherited, options.SOURCES)
    if old_app and old_app != resolved:
        # Hooks compare against defaults too. Do not expose a foreign meaning of an overridden key.
        visible = (PORTABLE - manifest.APP_PRESENTATION) | inherited.keys()
        defaults = {key: value for key, value in defaults.items() if key in visible}
    if not invalid_view:
        catalog.adjust_inherited(inherited, defaults, item)
    inherited.update((k, v) for k, v in item.items() if v is not None)
    if app:
        catalog.application_defaults(inherited)
    return inherited, displaced
