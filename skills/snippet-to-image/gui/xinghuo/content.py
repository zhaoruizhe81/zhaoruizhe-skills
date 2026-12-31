from pathlib import Path

from scripts.content.scene import fields as _fields, strings as _strings


def knowledge(raw, base, app, view):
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
