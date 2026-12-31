from scripts.apps.creative_scene import Scene, chat, register_creative
from .content import knowledge


NAME = '讯飞星火'
SCENES = {
    'chat': chat(model='发现'),
    'agent': chat(model='发现', agent=True),
    'knowledge': Scene(knowledge, 'title'),
}


def register(registry):
    register_creative(registry, 'xinghuo', NAME, SCENES)
