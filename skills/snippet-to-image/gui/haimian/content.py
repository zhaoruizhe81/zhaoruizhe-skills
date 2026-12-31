from scripts.apps.creative_scene import images as _images, messages as _messages
from scripts.content.scene import fields as _fields, strings as _strings


def music(raw, base, app, view):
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
