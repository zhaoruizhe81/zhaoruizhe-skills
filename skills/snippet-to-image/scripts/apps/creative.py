"""Offline Chinese creation workspaces. A scene never makes a service request."""
import json
import re
from pathlib import Path

from ..content.source import prepare_text
from ..content.scene import fields as _fields, local_image, strings as _strings
from .workflow import workflow
from .registry import WORKBENCH, Template, ViewSpec


NAMES = {'doubao': '豆包', 'jimeng': '即梦', 'haimian': '海绵音乐',
         'deepseek': 'DeepSeek', 'kimi': 'Kimi', 'coze': '扣子',
         'qwen': '通义千问', 'yuanbao': '腾讯元宝', 'wenxin': '文心一言', 'xinghuo': '讯飞星火',
         'bailian': '阿里云百炼', 'wanxiang': '通义万相', 'kling': '可灵 AI'}
VIEWS = {'doubao': ('chat',), 'jimeng': ('image', 'video'), 'haimian': ('custom', 'agent'),
         'deepseek': ('chat',), 'kimi': ('chat',), 'coze': ('chat', 'agent', 'workflow'),
         'qwen': ('chat',), 'yuanbao': ('chat',), 'wenxin': ('chat', 'agent', 'image'),
         'xinghuo': ('chat', 'agent', 'knowledge'), 'bailian': ('workflow',),
         'wanxiang': ('image', 'video'), 'kling': ('video', 'image')}
VIEW_NAMES = frozenset(view for views in VIEWS.values() for view in views)


def _rules(view, values):
    yield ('sql_file', 'ansi', 'os', 'lexer', 'plain_text'), 'conflicts with a text or JSON scene'
    path = values.get('input')
    if path and path.suffix.lower() == '.json':
        yield ('decode_escapes',), 'conflicts with structured JSON'


def _assets(app, view):
    if app == 'haimian':
        return ('songs.cover',)
    if view in ('image', 'video'):
        return ('images', 'records.images', 'records.references')
    if view == 'agent':
        return ('avatar', 'messages.images') if app == 'coze' else ('avatar', 'images', 'messages.images')
    return ('images', 'messages.images') if view == 'chat' else ()


def register(registry):
    for app, views in VIEWS.items():
        template = Template(NAMES[app], app, 'render' + app.capitalize(), configuration,
                            lambda req: (1440, 16 if (req.view or VIEWS[req.preset][0]) == 'chat' else 14),
                            min_width=480)
        for view in views:
            registry.add(ViewSpec(app, view, template, WORKBENCH, ('width',), allow_empty=True, rules=_rules,
                                  assets=_assets(app, view)))
        registry.application(app, default=views[0])


_MODELS = {'jimeng': {'image': 'Seedream 5.0 Pro', 'video': '即梦 Seedance 2.0 mini'},
           'wenxin': {'image': '文心一格'},
           'wanxiang': {'image': '万相 2.1', 'video': '万相 3.0'},
           'kling': {'image': '可灵 Image 4.0', 'video': '可灵 3.0'}}


def _images(names, base, label):
    _strings(names, label)
    return [local_image(name, base, label) for name in names]


def _messages(items, base, rich, citations=False):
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
            from ..content.notebook_rich import markdown_nodes

            _strings(item['files'], label + '.files')
            item['images'] = _images(item['images'], base, label + '.images')
            item['nodes'] = markdown_nodes(item['text']) if item['role'] == 'assistant' else []
        yield item


def _chat(raw, base, app, view):
    options = {'doubao': dict(model='快速'), 'kimi': dict(model='快速', appearance='dark'),
               'deepseek': dict(model='', appearance='dark', deep_think=False, search=True),
               'coze': dict(model='Auto', name='扣子'),
               'qwen': dict(model='', appearance='light', deep_think=False),
               'yuanbao': dict(model='', appearance='dark', deep_think=False, search=True),
               'wenxin': dict(model='对话'), 'xinghuo': dict(model='发现')}
    if view == 'agent':
        options[app].update(name='智能体', avatar='', description='', opening='', knowledge=[])
    data = _fields(raw, app, title='', prompt='', messages=[], history=[],
                   suggestions=[], images=[], **options[app])
    if data.get('appearance', 'dark') not in ('light', 'dark'):
        raise ValueError(f'{app}.appearance must be dark or light')
    for key in ('history', 'suggestions'):
        _strings(data[key], key)
    if view == 'agent':
        _strings(data['knowledge'], 'knowledge')
        if data['avatar']:
            data['avatar'] = _images([data['avatar']], base, 'avatar')[0]
    data['messages'] = list(_messages(data['messages'], base, True, citations=app == 'yuanbao'))
    data['images'] = _images(data['images'], base, 'images')
    return data


def _agent(raw, base):
    data = _fields(raw, 'coze.agent', title='未命名智能体', persona='', model='豆包', avatar='',
                   plugins=[], workflows=[], knowledge=[], suggestions=[], opening='', messages=[], prompt='')
    for key in ('plugins', 'workflows', 'knowledge', 'suggestions'):
        _strings(data[key], key)
    if data['avatar']:
        data['avatar'] = _images([data['avatar']], base, 'avatar')[0]
    data['messages'] = list(_messages(data['messages'], base, True))
    return data


def _ratio(value, label):
    if not re.fullmatch(r'[1-9]\d{0,3}:[1-9]\d{0,3}', value):
        raise ValueError(f'{label}.ratio must be width:height, e.g. 16:9')


def _knowledge(raw):
    data = _fields(raw, 'xinghuo.knowledge', title='我的知识库', description='', documents=[], collections=[])
    _strings(data['collections'], 'collections')
    for index, doc in enumerate(data['documents']):
        key = f'documents[{index+1}]'
        doc = _fields(doc, key, name='', size='', type='', status='', time='')
        if not doc['name'].strip():
            raise ValueError(f'{key}.name is required')
        doc['type'] = doc['type'] or Path(doc['name']).suffix[1:].upper()
        data['documents'][index] = doc
    return data


def _media_defaults(app, kind):
    video = kind == 'video'
    defaults = dict(model=_MODELS[app][kind], ratio='16:9' if video else '1:1',
                    resolution='720P' if video else '2K', duration='5s' if video else '')
    if app in ('wanxiang', 'kling'):
        defaults['mode'] = ''
    return defaults


def _media_mode(data, kind, key):
    if 'mode' in data and not data['mode']:
        data['mode'] = ('图' if data[key] else '文') + ('生视频' if kind == 'video' else '生图')


def _studio(raw, base, view, app):
    defaults = _media_defaults(app, view)
    data = _fields(raw, app, **defaults, title='', prompt='', reference='全能参考',
                   count=1 if view == 'video' else 2, images=[], records=[])
    if data['count'] < 1:
        raise ValueError('count must be positive')
    _ratio(data['ratio'], app)
    data['images'] = _images(data['images'], base, 'images')
    records = []
    for i, entry in enumerate(data['records'], 1):
        label = f'records[{i}]'
        kind = entry.get('kind', view) if isinstance(entry, dict) else view
        if not isinstance(kind, str) or kind not in _MODELS[app]:
            raise ValueError(f'{label}.kind must be {" or ".join(_MODELS[app])}')
        params = {key: data[key] for key in defaults if key != 'mode'} if kind == view else _media_defaults(app, kind)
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
            row[key] = _images(row[key], base, label + '.' + key)
        records.append(row)
    data['records'] = records
    _media_mode(data, view, 'images')
    return data


def _music(raw, base, view):
    data = _fields(raw, 'haimian', title='', lyrics='', style='', prompt='', model='SeedMusic 1.0',
                   voice='', instrumental=False, tags=['国风', '电子', '民谣', '嘻哈', '爵士', '流行', '摇滚', 'R&B', '舞曲'],
                   songs=[], active=0, messages=[], suggestions=[])
    for key in ('tags', 'suggestions'):
        _strings(data[key], key)
    if view == 'custom' and (data['messages'] or data['suggestions'] or data['prompt']):
        raise ValueError('prompt, messages and suggestions require --view agent. Use lyrics for custom')
    if view == 'agent' and any(key in raw for key in ('lyrics', 'style', 'voice', 'tags', 'title')):
        raise ValueError('song form settings require --view custom')
    data['messages'] = list(_messages(data['messages'], base, False))
    if not 0 <= data['active'] <= len(data['songs']):
        raise ValueError('active must be 0 or a 1-based song index')
    songs = []
    for i, entry in enumerate(data['songs'], 1):
        label = f'songs[{i}]'
        song = _fields(entry, label, title='', duration='', cover='', model=data['model'], liked=False)
        if not song['title'].strip():
            raise ValueError(f'{label}.title is required')
        if song['cover']:
            song['cover'] = _images([song['cover']], base, label + '.cover')[0]
        songs.append(song)
    data['songs'] = songs
    return data


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    base = req.input.expanduser().parent if req.input else req.base
    if req.input and req.input.suffix.lower() == '.json':
        if req.decode_escapes:
            raise ValueError('--decode-escapes conflicts with structured JSON')
        raw = json.loads(plan.raw)
    else:
        text = prepare_text(plan.raw, decode=req.decode_escapes)
        if view == 'chat':
            raw = {'messages': [{'role': 'user', 'text': text}]} if text.strip() else {}
        elif view in ('workflow', 'knowledge'):
            raw = {'title': text.strip()} if text.strip() else {}
        elif plan.preset == 'coze':
            raw = {'persona': text}
        elif view == 'agent' and plan.preset in ('wenxin', 'xinghuo'):
            raw = {'opening': text}
        else:
            raw = {'lyrics' if view == 'custom' else 'prompt': text}
    try:
        if view == 'chat' or (view == 'agent' and plan.preset in ('wenxin', 'xinghuo')):
            data = _chat(raw, base, plan.preset, view)
        elif view == 'knowledge':
            data = _knowledge(raw)
        elif view == 'workflow':
            data = workflow(raw, plan.preset)
        elif plan.preset == 'coze':
            data = _agent(raw, base)
        elif view in ('image', 'video'):
            data = _studio(raw, base, view, plan.preset)
        else:
            data = _music(raw, base, view)
    except ImportError as exc:
        raise ValueError(f'{plan.spec.template.name} needs requirements-gui.txt: {exc}') from None
    return dict(data, view=view, frame=plan.frame, width=plan.width, font=req.font,
                fontSize=plan.font_size, lineGap=plan.line_gap)
