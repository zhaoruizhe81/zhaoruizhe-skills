"""Offline Chinese creation workspaces. A scene never makes a service request."""
import json
import re
from dataclasses import dataclass
from functools import partial
from typing import Callable

from scripts.content.source import prepare_text
from scripts.content.scene import fields as _fields, local_image, strings as _strings
from scripts.apps.workflow import workflow
from scripts.apps.registry import WORKBENCH, Template, ViewSpec


@dataclass(frozen=True)
class Scene:
    load: Callable
    text_field: str
    assets: tuple[str, ...] = ()


def register_creative(registry, app, name, scenes):
    default = next(iter(scenes))
    template = Template(name, app, 'render' + app.capitalize(), partial(configuration, scenes=scenes),
                        lambda req: (1440, 16 if (req.view or default) == 'chat' else 14), min_width=480)
    for view, scene in scenes.items():
        registry.add(ViewSpec(app, view, template, WORKBENCH, ('width',), allow_empty=True,
                              rules=_rules, assets=scene.assets))
    registry.application(app, default=default)


def _rules(view, values):
    yield ('sql_file', 'ansi', 'os', 'lexer', 'plain_text'), 'conflicts with a text or JSON scene'
    path = values.get('input')
    if path and path.suffix.lower() == '.json':
        yield ('decode_escapes',), 'conflicts with structured JSON'


def images(names, base, label):
    _strings(names, label)
    return [local_image(name, base, label) for name in names]


def messages(items, base, rich, citations=False):
    for i, raw in enumerate(items, 1):
        label = f'messages[{i}]'
        extra = dict(thinking='', files=[], images=[]) if rich else {}
        if citations:
            extra['sources'] = []
        item = _fields(raw, label, role='', text='', **extra)
        if item['role'] not in ('user', 'assistant'):
            raise ValueError(f'{label}.role must be user or assistant')
        if not (item['text'].strip() or item.get('images') or item.get('files')):
            raise ValueError(f'{label} needs text or attachments')
        for j, source in enumerate(item.get('sources', []), 1):
            key = f'{label}.sources[{j}]'
            if item['role'] != 'assistant':
                raise ValueError(f'{key} requires an assistant message')
            source = _fields(source, key, title='', site='', url='', snippet='')
            if not source['title'].strip():
                raise ValueError(f'{key}.title is required')
            item['sources'][j-1] = source
        if rich:
            from scripts.content.notebook_rich import markdown_nodes

            _strings(item['files'], label + '.files')
            item['images'] = images(item['images'], base, label + '.images')
            item['nodes'] = markdown_nodes(item['text']) if item['role'] == 'assistant' else []
        yield item


def chat(*, agent=False, citations=False, **options):
    load = partial(_chat, citations=citations, options=options)
    if agent:
        return Scene(load, 'opening', ('avatar', 'images', 'messages.images'))
    return Scene(load, 'messages', ('images', 'messages.images'))


def _chat(raw, base, app, view, *, citations, options):
    if view == 'agent':
        options = dict(options, name='智能体', avatar='', description='', opening='', knowledge=[])
    data = _fields(raw, app, title='', prompt='', messages=[], history=[],
                   suggestions=[], images=[], **options)
    if data.get('appearance', 'dark') not in ('light', 'dark'):
        raise ValueError(f'{app}.appearance must be dark or light')
    for key in ('history', 'suggestions'):
        _strings(data[key], key)
    if view == 'agent':
        _strings(data['knowledge'], 'knowledge')
        if data['avatar']:
            data['avatar'] = images([data['avatar']], base, 'avatar')[0]
    data['messages'] = list(messages(data['messages'], base, True, citations=citations))
    data['images'] = images(data['images'], base, 'images')
    return data


def workflow_scene():
    return Scene(lambda raw, base, app, view: workflow(raw, app), 'title')


def studio(*, mode=False, **models):
    return Scene(partial(_studio, models=models, mode=mode), 'prompt',
                 ('images', 'records.images', 'records.references'))


def _ratio(value, label):
    if not re.fullmatch(r'[1-9]\d{0,3}:[1-9]\d{0,3}', value):
        raise ValueError(f'{label}.ratio must be width:height, e.g. 16:9')


def _media_defaults(models, kind, mode):
    video = kind == 'video'
    defaults = dict(model=models[kind], ratio='16:9' if video else '1:1',
                    resolution='720P' if video else '2K', duration='5s' if video else '')
    if mode:
        defaults['mode'] = ''
    return defaults


def _media_mode(data, kind, key):
    if 'mode' in data and not data['mode']:
        data['mode'] = ('图' if data[key] else '文') + ('生视频' if kind == 'video' else '生图')


def _studio(raw, base, app, view, *, models, mode):
    defaults = _media_defaults(models, view, mode)
    data = _fields(raw, app, **defaults, title='', prompt='', reference='全能参考',
                   count=1 if view == 'video' else 2, images=[], records=[])
    if data['count'] < 1:
        raise ValueError('count must be positive')
    _ratio(data['ratio'], app)
    data['images'] = images(data['images'], base, 'images')
    records = []
    for i, entry in enumerate(data['records'], 1):
        label = f'records[{i}]'
        kind = entry.get('kind', view) if isinstance(entry, dict) else view
        if not isinstance(kind, str) or kind not in models:
            raise ValueError(f'{label}.kind must be {" or ".join(models)}')
        params = {key: data[key] for key in defaults if key != 'mode'} if kind == view else _media_defaults(models, kind, mode)
        if 'mode' in defaults:
            params['mode'] = ''
        row = _fields(entry, label, **params, kind=kind, prompt='', images=[], references=[], time='', status='')
        if not (row['images'] or row['status'] or row['prompt'].strip()):
            raise ValueError(f'{label} needs images, status or prompt')
        if kind == 'video' and len(row['images']) > 1:
            raise ValueError(f'{label}: use one cover per video record')
        _ratio(row['ratio'], label)
        _media_mode(row, kind, 'references')
        for key in ('images', 'references'):
            row[key] = images(row[key], base, label + '.' + key)
        records.append(row)
    data['records'] = records
    _media_mode(data, view, 'images')
    return data


def configuration(plan, clock=None, *, scenes):
    req, view = plan.request, plan.spec.view
    scene = scenes[view]
    base = req.input.expanduser().parent if req.input else req.base
    if req.input and req.input.suffix.lower() == '.json':
        if req.decode_escapes:
            raise ValueError('--decode-escapes conflicts with structured JSON')
        raw = json.loads(plan.raw)
    else:
        text = prepare_text(plan.raw, decode=req.decode_escapes)
        if scene.text_field == 'messages':
            raw = {'messages': [{'role': 'user', 'text': text}]} if text.strip() else {}
        elif scene.text_field == 'title':
            raw = {'title': text.strip()} if text.strip() else {}
        else:
            raw = {scene.text_field: text}
    try:
        data = scene.load(raw, base, plan.spec.app, view)
    except ImportError as exc:
        raise ValueError(f'{plan.spec.template.name} needs requirements.txt: {exc}') from None
    return dict(data, view=view, frame=plan.frame, width=plan.width, font=req.font,
                fontSize=plan.font_size, lineGap=plan.line_gap)
