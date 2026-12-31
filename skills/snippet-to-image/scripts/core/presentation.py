"""Typed, semantic targets. No CSS selectors or markup come from the request."""
from dataclasses import dataclass
import json
import math
import re


@dataclass(frozen=True)
class Annotation:
    target: str
    type: str = 'box'
    color: str = '#e60012'
    label: str = ''


def parse_annotations(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f'expected a JSON array ({exc.msg})') from None
    if not isinstance(value, list) or len(value) > 64:
        raise ValueError('expected an array of at most 64 annotations')
    parsed = []
    for i, item in enumerate(value, 1):
        if (not isinstance(item, dict) or 'target' not in item or
                item.keys() - {'target', 'type', 'color', 'label'} or
                any(not isinstance(v, str) for v in item.values())):
            raise ValueError(f'annotation {i} needs target and optional type, color and label strings')
        mark = Annotation(**item)
        if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}', mark.target) or mark.type not in ('box', 'arrow'):
            raise ValueError(f'annotation {i} needs a named target and type box or arrow')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', mark.color):
            raise ValueError(f'annotation {i} color must be #RRGGBB')
        if len(mark.label) > 80 or not mark.label.isprintable():
            raise ValueError(f'annotation {i} label must be at most 80 printable characters')
        parsed.append(mark)
    return tuple(parsed)


DOCUMENT_TARGETS = ('workspace', 'text', 'query', 'grid', 'messages')


def document_target(name):
    return name in DOCUMENT_TARGETS or bool(re.fullmatch(r'line-[1-9][0-9]{0,8}', name))


def validate_presentation(req, spec):
    if not math.isfinite(req.ui_scale) or not 0.5 <= req.ui_scale <= 3:
        raise ValueError('--ui-scale must be in 0.5..3')
    if not spec.template:
        if req.ui_scale != 1 or req.locale is not None or req.ui_version is not None:
            raise ValueError('--ui-scale, --ui-version and --locale require a GUI view')
        for key in [req.region, *(mark.target for mark in req.annotations)]:
            if key is not None and not document_target(key):
                raise ValueError(f'unknown document target {key!r}')
        return
    if req.locale is None and req.ui_version is None and req.region is None and not req.annotations:
        return
    from ..apps.surfaces import SURFACES
    surface = SURFACES[spec.template.folder]
    if req.locale is not None and req.locale not in surface.locales:
        raise ValueError(f'{spec.template.name} supports --locale {", ".join(surface.locales)}')
    if req.ui_version is not None and req.ui_version not in surface.versions:
        raise ValueError(f'{spec.template.name} supports --ui-version {", ".join(surface.versions)}')
    for key in ([req.region] if req.region is not None else []) + [mark.target for mark in req.annotations]:
        if key not in surface.targets:
            raise ValueError(f'unknown {spec.template.name} target {key!r}. Choose from {", ".join(surface.targets)}')
