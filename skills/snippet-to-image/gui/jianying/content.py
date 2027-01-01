"""Normalise a static editing session. Only explicit scene image fields open files."""
import json
import re
from math import gcd
from pathlib import Path

from scripts.content.scene import local_image
from scripts.content.source import prepare_text
from scripts.core.limits import MAX_INPUT_BYTES

from .draft import from_draft
from .subtitles import cues


PANELS = ('media', 'audio', 'text', 'stickers', 'effects', 'transitions', 'filters', 'adjust')
KINDS = {'video': '视频', 'audio': '音频', 'text': '文本', 'effect': '特效'}
SECONDS = 86400
ITEMS = 4096


def _string(value, key):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError(f'剪映 {key} 应为不超过 4096 字符的字符串')
    return value.strip()


def _number(value, key, maximum=SECONDS, minimum=0):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(f'剪映 {key} 应在 {minimum} 到 {maximum} 之间')
    return value


def _flag(data, key, default=False):
    value = data.get(key, default)
    if type(value) is not bool:
        raise ValueError(f'剪映 {key} 应为布尔值')
    return value


def _ratio(value):
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,4}:[1-9][0-9]{0,4}', value):
        raise ValueError('剪映 ratio 应为宽高比，如 16:9')
    return value


def _rows(data, key, limit=ITEMS):
    rows = data.get(key, [])
    if not isinstance(rows, list) or len(rows) > limit or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f'剪映 {key} 应为对象数组，最多 {limit} 项')
    return rows


def _identifier(row, default, index):
    key = _string(row.get('id', default), 'id')
    if not key or key in index:
        raise ValueError(f'剪映 id 为空或重复：{key!r}')
    return key


def _images(base):
    cache = {}
    budget = MAX_INPUT_BYTES

    def image(row, field):
        nonlocal budget
        key = field.rsplit('.', 1)[-1]
        name = row.get(key, '')
        if not isinstance(name, Path):
            name = _string(name, key)
        if not name:
            return ''
        if base is None:
            raise ValueError('剪映图片路径只能在本地 .json 场景文件中指定')
        url = local_image(name, base, f'剪映 {field}', field=field, cache=cache)
        budget -= len(url)
        if budget < 0:
            raise ValueError('剪映图片数据总量过大，请用缩略图并通过 media ID 复用')
        return url

    return image


def _read(plan, path, image):
    req = plan.request
    if path is None and req.text is None:
        folder = Path(__file__).parent
        return json.loads((folder / 'demo.json').read_text(encoding='utf-8')), folder / 'stills'
    if image:
        return dict(project=path.stem, media=[dict(id='still', name=path.name, kind='image', image=path)],
                    tracks=[dict(kind='video', clips=[dict(media='still', start=0, duration=5)])]), path.parent
    raw = plan.raw.lstrip('\ufeff')
    suffix = path.suffix.lower() if path else ''
    if suffix == '.json' or raw.lstrip().startswith('{'):
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            raise ValueError('剪映需要有效的场景 JSON 或明文 draft_content.json') from exc
        if not isinstance(data, dict):
            raise ValueError('剪映场景必须为 JSON 对象')
        if 'materials' in data or 'canvas_config' in data or (path and path.name == 'draft_content.json'):
            return from_draft(data), None
        return data, path.parent if suffix == '.json' else None
    lines = cues(prepare_text(raw, decode=req.decode_escapes), srt=suffix == '.srt')
    return dict(project=path.stem if path else '字幕草稿', captions=lines), None


def _media(data, image):
    items = {}
    for i, row in enumerate(_rows(data, 'media'), 1):
        key = _identifier(row, f'media{i}', items)
        kind = _string(row.get('kind', 'video'), 'media.kind')
        if kind not in ('video', 'audio', 'image'):
            raise ValueError('剪映 media.kind 应为 video、audio 或 image')
        items[key] = dict(id=key, kind=kind, name=_string(row.get('name', key), 'media.name'),
                          duration=_number(row.get('duration', 0), 'media.duration'), image=image(row, 'media.image'))
    return items


def _still_ratio(path):
    # The shared loader has checked the image. Use its display orientation as Chromium does.
    from PIL import Image

    with Image.open(path, formats=('PNG', 'JPEG')) as source:
        w, h = source.size
        if source.getexif().get(274) in (5, 6, 7, 8):
            w, h = h, w
    divisor = gcd(w, h)
    return f'{w // divisor}:{h // divisor}'


def _timeline(data, media, image):
    tracks, captions, clips = [], [], {}
    rows = list(_rows(data, 'tracks', 128))
    if lines := _rows(data, 'captions'):
        rows.insert(0, dict(kind='text', name='字幕', clips=lines))
    if len(rows) > 128:
        raise ValueError('剪映轨道总数超过 128')
    end = 0
    for index, row in enumerate(rows):
        image_field = 'captions.image' if lines and index == 0 else 'tracks.clips.image'
        kind = _string(row.get('kind', 'video'), 'tracks.kind')
        if kind not in KINDS:
            raise ValueError('剪映轨道类型应为 video、audio、text 或 effect')
        track = dict(kind=kind, name=_string(row.get('name', KINDS[kind]), 'track.name'),
                     locked=_flag(row, 'locked'), muted=_flag(row, 'muted'), clips=[])
        for entry in _rows(row, 'clips', ITEMS - len(clips)):
            prefix = 'caption' if kind == 'text' else 'clip'
            number = len(clips) + 1 if kind == 'text' else len(clips) - len(captions) + 1
            key = _identifier(entry, f'{prefix}{number}', clips)
            ref = _string(entry.get('media', ''), 'clip.media')
            if ref and ref not in media:
                raise ValueError(f'剪映片段 {key} 引用了未知素材 {ref}')
            source = media.get(ref, {})
            text = _string(entry.get('text', ''), 'clip.text')
            label = text or source.get('name') or KINDS[kind]
            start = _number(entry.get('start', 0), 'clip.start')
            length = _number(entry.get('duration', source.get('duration') or 3), 'clip.duration', SECONDS, 0.000001)
            end = max(end, round(start + length, 6))
            clip = dict(id=key, name=_string(entry.get('name', label), 'clip.name'), start=start, duration=length,
                        text=text, media=ref, image=image(entry, image_field),
                        volume=_number(entry.get('volume', 100), 'volume', 200),
                        scale=_number(entry.get('scale', 100), 'scale', 1000),
                        opacity=_number(entry.get('opacity', 100), 'opacity', 100))
            clips[key] = clip
            track['clips'].append(clip)
            if kind == 'text' and text:
                captions.append(dict(id=key, start=start, duration=length, text=text))
        tracks.append(track)
    duration = _number(data.get('duration', end), 'duration')
    if duration < end:
        raise ValueError('剪映 duration 小于片段结束时间')
    captions.sort(key=lambda item: item['start'])
    return tracks, captions, clips, duration


def _export(data, project, fps):
    out = data.get('export', {})
    if not isinstance(out, dict):
        raise ValueError('剪映 export 应为对象')
    fields = dict(name=project, path='', resolution='1080P', bitrate='推荐', codec='H.264', format='mp4', size='')
    result = {key: _string(out.get(key, value), f'export.{key}') for key, value in fields.items()}
    return dict(result, fps=_number(out.get('fps', fps), 'export.fps', 240, 1), audio=_flag(out, 'audio', True))


def _drafts(data, image):
    return [dict(name=_string(row.get('name', '未命名草稿'), 'draft.name'), image=image(row, 'drafts.image'),
                 duration=_number(row.get('duration', 0), 'draft.duration'), ratio=_ratio(row.get('ratio', '16:9')),
                 size=_string(row.get('size', ''), 'draft.size'), updated=_string(row.get('updated', ''), 'draft.updated'))
            for row in _rows(data, 'drafts', 256)]


def load_scene(plan, *, image=False):
    req = plan.request
    path = req.input.expanduser() if req.input else None
    data, base = _read(plan, path, image)
    project = _string(req.project or data.get('project', '未命名草稿'), 'project')
    panel = _string(req.panel or data.get('panel', 'media'), 'panel')
    if panel not in PANELS:
        raise ValueError(f'剪映 --panel 可选 {", ".join(PANELS)}')
    fps = _number(data.get('fps', 30), 'fps', 240, 1)
    picture = _images(base)
    media = _media(data, picture)
    ratio = _still_ratio(path) if image else _ratio(data.get('ratio', '16:9'))
    tracks, captions, clips, duration = _timeline(data, media, picture)
    selected = _string(req.node or data.get('selected', ''), 'selected')
    if selected and selected not in clips:
        raise ValueError(f'剪映 --node 找不到片段 {selected}')
    position = req.playhead
    if position is None:
        start = clips[selected]['start'] if selected else 0
        position = start if req.node else data.get('position', start)
    position = _number(position, '--playhead', duration)

    def active(items):
        return next((item for item in items if item['start'] <= position < round(item['start'] + item['duration'], 6)), {})

    video = active(clip for track in tracks if track['kind'] == 'video' for clip in track['clips'])
    cue = active(captions)
    if not selected:
        selected = ((cue if plan.spec.view == 'captions' else video) or cue or active(clips.values())).get('id', '')
    preview = picture(data, 'preview') or video.get('image') or media.get(video.get('media'), {}).get('image', '')
    subtitle = _string(data.get('subtitle', cue.get('text', '')), 'subtitle')
    drafts = _drafts(data, picture) if plan.spec.view == 'home' else []
    if plan.spec.view == 'home' and 'drafts' not in data and (project != '未命名草稿' or clips):
        drafts.append(dict(name=project, image=preview, duration=duration, ratio=ratio, size='', updated=''))
    return dict(project=project, panel=panel, fps=fps, ratio=ratio, position=position, duration=duration,
                selected=selected, media=list(media.values()), tracks=tracks, captions=captions, subtitle=subtitle,
                preview=preview, drafts=drafts, export=_export(data, project, fps))
