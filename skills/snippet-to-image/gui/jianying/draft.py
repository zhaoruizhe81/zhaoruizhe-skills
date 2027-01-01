"""Convert the display fields of an in-memory, plain draft_content.json."""
import json
from math import gcd


_LABELS = {'video': '视频', 'audio': '音频', 'text': '文本', 'effect': '特效'}
_MAX_US = 86_400_000_000
_MAX_ITEMS = 4096


def _object(value, key):
    if not isinstance(value, dict):
        raise ValueError(f'draft {key} must be an object')
    return value


def _rows(values, key, limit=_MAX_ITEMS):
    if not isinstance(values, list) or len(values) > limit:
        raise ValueError(f'draft {key} must be an array with at most {limit} items')
    for i, row in enumerate(values):
        yield _object(row, f'{key}[{i}]')


def _number(value, key, maximum, minimum=0):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(f'draft {key} must be between {minimum} and {maximum}')
    return value


def _string(value, key, limit=512):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f'draft {key} must be a string of at most {limit} characters')
    return value


def _identifier(value):
    if type(value) is int and 0 <= value < 10**64:
        return str(value)
    return _string(value, 'id', 128).strip()


def _unique(key, used, prefix):
    if '/' in key or '\\' in key:
        key = ''
    n = len(used)
    while not key or key in used:
        n += 1
        key = f'{prefix}-{n}'
    used.add(key)
    return key


def _ratio(canvas):
    width, height = canvas.get('width', 0), canvas.get('height', 0)
    for key, value in (('width', width), ('height', height)):
        if type(value) is not int or not 0 <= value <= 65536:
            raise ValueError(f'draft canvas_config.{key} must be an integer from 0 to 65536')
    ratio = _string(canvas.get('ratio', ''), 'canvas_config.ratio', 32)
    if ':' in ratio:
        parts = ratio.split(':')
        if len(parts) != 2 or not all(v.isdecimal() and 1 <= int(v) <= 65536 for v in parts):
            raise ValueError('draft canvas_config.ratio requires positive width:height')
        return ratio
    if width and height:
        factor = gcd(width, height)
        return f'{width // factor}:{height // factor}'
    return '16:9'


def _name(row):
    # Paths from either desktop OS are labels only, including paths in material_name.
    value = (row.get('material_name') or row.get('name') or row.get('display_name')
             or row.get('effect_name') or row.get('path') or '')
    value = _string(value, 'material name or path', 8192).strip().replace('\\', '/')
    if '://' in value:
        value = value.split('://', 1)[1].partition('/')[2].split('?', 1)[0].split('#', 1)[0]
    return _string(value.rsplit('/', 1)[-1], 'material name')


def _caption(value):
    if isinstance(value, str) and value.lstrip().startswith('{'):
        try:
            value = json.loads(_string(value, 'texts.content', 1_048_576))
        except (json.JSONDecodeError, RecursionError):
            raise ValueError('draft texts.content contains invalid JSON') from None
    if isinstance(value, dict):
        value = value.get('text', '')
    return _string(value, 'texts.content.text', 4096)


def _materials(raw, used):
    media, index = [], {}
    for kind, label in _LABELS.items():
        key = kind + 's'
        for row in _rows(raw.get(key, []), 'materials.' + key):
            source = _identifier(row.get('id', ''))
            if source and source in index:
                raise ValueError(f'draft materials.{key} has a duplicate id')
            item = dict(name=_name(row) or label)
            if kind in ('video', 'audio'):
                media_type = row.get('type')
                image = kind == 'video' and (media_type in ('photo', 'image') or (
                    not media_type and item['name'].lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))))
                item.update(id=_unique(source, used, 'media'), kind='image' if image else kind)
                duration = _number(row.get('duration', 0), 'material.duration', _MAX_US)
                if duration:
                    item['duration'] = duration / 1_000_000
                media.append(item)
            elif kind == 'text':
                item['text'] = _caption(row.get('content', row.get('text', '')))
            if source:
                index[source] = item
    return media, index


def _clip(segment, kind, materials, used):
    span = _object(segment.get('target_timerange'), 'target_timerange')
    start = _number(span.get('start', 0), 'target_timerange.start', _MAX_US - 1)
    duration = _number(span.get('duration'), 'target_timerange.duration', _MAX_US - start, 1)
    item = materials.get(_identifier(segment.get('material_id', '')), {})
    text = item.get('text', '')
    name = _name(segment) or text[:64] or item.get('name') or _LABELS[kind]
    clip = dict(id=_unique(_identifier(segment.get('id', '')), used, 'clip'), name=name,
                start=start / 1_000_000, duration=duration / 1_000_000)
    if 'id' in item:
        clip['media'] = item['id']
    if text:
        clip['text'] = text
    if 'volume' in segment:
        clip['volume'] = min(200, round(_number(segment['volume'], 'volume', 100) * 100, 4))
    transform = segment.get('clip')
    if transform is not None:
        _object(transform, 'clip')
        if 'alpha' in transform:
            clip['opacity'] = round(_number(transform['alpha'], 'clip.alpha', 1) * 100, 4)
        if 'scale' in transform:
            scale = _object(transform['scale'], 'clip.scale')
            clip['scale'] = round(_number(scale.get('x', 1), 'clip.scale.x', 10) * 100, 4)
    return clip, start + duration


def from_draft(data: dict) -> dict:
    """Keep timeline order and resolve media by source ID without following any references."""
    _object(data, 'draft_content')
    used = set()
    media, materials = _materials(_object(data.get('materials', {}), 'materials'), used)
    scene = dict(media=media, tracks=[], fps=_number(data.get('fps', 30), 'fps', 240, 1),
                 ratio=_ratio(_object(data.get('canvas_config', {}), 'canvas_config')))
    name = _string(data.get('name', ''), 'name').strip()
    if name:
        scene['project'] = name
    end = _number(data.get('duration', 0), 'duration', _MAX_US)
    remaining = _MAX_ITEMS
    for row in _rows(data.get('tracks', []), 'tracks', 128):
        kind = _string(row.get('type', 'video'), 'track.type')
        if kind not in _LABELS:
            kind = 'text' if kind in ('subtitle', 'text_template') else 'effect'
        track = dict(kind=kind, name=_string(row.get('name', ''), 'track.name').strip() or _LABELS[kind], clips=[])
        for flag in ('muted', 'locked'):
            if type(row.get(flag, False)) is not bool:
                raise ValueError(f'draft track.{flag} must be a boolean')
            track[flag] = row.get(flag, False)
        for segment in _rows(row.get('segments', []), 'segments', remaining):
            clip, stop = _clip(segment, kind, materials, used)
            track['clips'].append(clip)
            end = max(end, stop)
            remaining -= 1
        scene['tracks'].append(track)
    if end:
        scene['duration'] = end / 1_000_000
    return scene
