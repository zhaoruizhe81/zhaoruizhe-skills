from scripts.apps.creative_scene import chat, register_creative, studio


NAME = '文心一言'
SCENES = {
    'chat': chat(model='对话'),
    'agent': chat(model='对话', agent=True),
    'image': studio(image='文心一格'),
}


def register(registry):
    register_creative(registry, 'wenxin', NAME, SCENES)
