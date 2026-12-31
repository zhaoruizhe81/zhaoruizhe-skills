from scripts.apps.creative_scene import images as _images, messages as _messages
from scripts.content.scene import fields as _fields, strings as _strings


def agent(raw, base, app, view):
    data = _fields(raw, 'coze.agent', title='未命名智能体', persona='', model='豆包', avatar='',
                   plugins=[], workflows=[], knowledge=[], suggestions=[], opening='', messages=[], prompt='')
    for key in ('plugins', 'workflows', 'knowledge', 'suggestions'):
        _strings(data[key], key)
    if data['avatar']:
        data['avatar'] = _images([data['avatar']], base, 'avatar')[0]
    data['messages'] = list(_messages(data['messages'], base, True))
    return data
